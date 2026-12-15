# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""The audiodsp bridge runs in lockstep with the rack's blocks."""

import math
from array import array

import audiocore
import audiofilters
import synthio
from audiodev import pump
from audioinstruments._rack.core import ChunkedBridge, NodeBridge, create_buffer, effect_kwargs

N = 64
SR = 48000


def rms(buf):
    return math.sqrt(sum(float(x) * float(x) for x in buf) / len(buf))


def test_passthrough_filter_returns_the_block_just_written():
    bridge = NodeBridge(N, SR).chain(audiofilters.Filter(filter=None, **effect_kwargs(N, SR)))
    src = create_buffer(N)
    dst = create_buffer(N)
    seen = []
    for k in range(4):
        src[:] = 0.1 * (k + 1)
        bridge.process(src, dst)
        seen.append(round(float(dst[0]), 3))
    assert seen == [0.1, 0.2, 0.3, 0.4]


def test_a_node_pull_preserves_a_finished_players_last_bytes():
    bridge = NodeBridge(N, SR).chain(audiofilters.Filter(filter=None, **effect_kwargs(N, SR)))
    pcm = array("h", range(N))
    sample = audiocore.RawSample(pcm, channel_count=1, sample_rate=SR)
    player = pump.owner()
    driver = pump.RingDriver if pump.threaded() else pump.ServiceDriver
    half = bytearray(N)
    assert player.play(sample, sample, driver=driver(2, max_block=2 * N), raises=True)
    try:
        assert player.produce(half) == N
        assert half == bytes(pcm)[:N]
        assert not pump.running()
        bridge._pull()
        assert player.produce(half) == N
        assert half == bytes(pcm)[N:]
    finally:
        player.stop(sample)


def test_biquad_cutoff_moves_per_block():
    bq = synthio.Biquad(synthio.FilterMode.LOW_PASS, 20000.0, Q=0.7)
    bridge = NodeBridge(N, SR).chain(audiofilters.Filter(filter=bq, **effect_kwargs(N, SR)))
    src = create_buffer(N)
    dst = create_buffer(N)
    phase = 0.0
    levels = []
    for cutoff in (20000.0,) * 4 + (150.0,) * 8:
        bq.frequency = cutoff
        for i in range(N):
            src[i] = 0.4 * math.sin(phase)
            phase += 2.0 * math.pi * 2000.0 / SR
        bridge.process(src, dst)
        levels.append(rms(dst))
    assert levels[3] > 0.2  # open: the 2 kHz tone passes
    assert levels[-1] < 0.05  # closed: it is gone
    assert all(math.isfinite(v) for v in levels)


def test_chunked_bridge_trails_by_one_chunk():
    audiotone = __import__("audiotone")
    bridge = ChunkedBridge(N, SR)
    bridge.chain(audiotone.Ladder(sample_rate=SR, channel_count=1, cutoff_hz=8000.0))
    src = create_buffer(N, 0.3)
    dst = create_buffer(N)
    tails = []
    for _ in range(8):
        bridge.process(src, dst)
        tails.append(float(dst[N - 1]))
    steps = ChunkedBridge.FRAMES // N
    assert all(abs(v) < 1e-6 for v in tails[:steps])
    assert all(v > 0.1 for v in tails[steps:])


def test_graph_bridge_clears_a_disconnected_input_across_large_blocks():
    from audioinstruments._rack.core.bridge import GraphBridge

    n = 512
    mix = GraphBridge("MIX", SR, n, inputs=2)
    mix.set(0, 1.0)
    mix.set(1, 1.0)
    src, cv, dst = create_buffer(n, 0.25), create_buffer(n, 0.5), create_buffer(n)
    cv[n // 2 :] = -0.5
    mix.process(src, dst, cv)
    assert list(dst) == [0.75] * 256 + [-0.25] * 256
    mix.process(src, dst)
    assert list(dst) == list(src)


def test_graph_bridge_spring_reset_clears_both_returns():
    from audioinstruments._rack.core.bridge import GraphBridge

    n = 512
    spring = GraphBridge("SPRING", SR, n, stereo=True)
    spring.set(spring.ag.SPRING_MIX, 1.0)
    src, left, right = create_buffer(n, 0.25), create_buffer(n), create_buffer(n)
    for _ in range(12):
        spring.process(src, left, right=right)
    assert rms(left) > 0 and rms(right) > 0
    spring.reset()
    for _ in range(12):
        spring.process(None, left, right=right)
        assert rms(left) == rms(right) == 0
