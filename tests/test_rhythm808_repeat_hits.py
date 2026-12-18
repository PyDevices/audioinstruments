# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Identical bass drum hits sound identical, and ``reset()`` starts a new instrument's pattern.

The compiled Rhythm808's bass drum tone is a sine that kept its phase between
hits, so with the hits an even gap apart every other one started the sine at a
different point and came out about 1.3 dB quieter. The sine now restarts on every
strike.
"""

import audiocore
import audioinstruments
import audioinstruments._rack.adapter as adapter
import numpy as np
import pytest

pytestmark = pytest.mark.skipif(
    not adapter.graph_available(), reason="the compiled form needs audiograph"
)

SAMPLE_RATE = 48000
BLOCK = 256
GAP = 205 * BLOCK
HOLD = 6545
WINDOW = 14400
TOLERANCE_DB = 0.1


def _kick_levels(inst, count):
    """RMS over the 0.3 s after each of ``count`` kicks, each at the same place in its block."""
    start = BLOCK * 100 + 48
    total = start + GAP * count + 20000
    events = {}
    for i in range(count):
        t = start + i * GAP
        events.setdefault(t // BLOCK, []).append(("on", t % BLOCK))
        events.setdefault((t + HOLD) // BLOCK, []).append(("off", (t + HOLD) % BLOCK))

    out = []
    for block in range(total // BLOCK):
        for kind, pos in events.get(block, []):
            if kind == "on":
                inst.note_on(36, 120, sample_position=pos)
            else:
                inst.note_off(36, sample_position=pos)
        out.append(bytes(audiocore.get_buffer(inst.output)[1]))
    pcm = np.frombuffer(b"".join(out), dtype="<i2").astype(np.float32).reshape(-1, 2)
    x = pcm.mean(axis=1) / 32768
    levels = []
    for i in range(count):
        seg = x[start + i * GAP :][:WINDOW]
        seg = seg[int(np.argmax(np.abs(seg) > 0.02)) :][:WINDOW]
        levels.append(float(np.sqrt(np.mean(seg**2))))
    return levels


def _new():
    return audioinstruments.create("rhythm808", SAMPLE_RATE, channel_count=2)


def _db(a, b):
    return 20 * np.log10(a / b)


def test_every_kick_matches_a_new_instruments_first():
    first = _kick_levels(_new(), 1)[0]
    for level in _kick_levels(_new(), 6):
        assert abs(_db(level, first)) < TOLERANCE_DB


def test_an_odd_number_of_kicks_changes_nothing_for_the_next_ones():
    inst = _new()
    first = _kick_levels(_new(), 1)[0]
    _kick_levels(inst, 7)
    for level in _kick_levels(inst, 6):
        assert abs(_db(level, first)) < TOLERANCE_DB


def test_reset_starts_the_pattern_over():
    inst = _new()
    _kick_levels(inst, 7)
    inst.reset()
    assert _kick_levels(inst, 6) == pytest.approx(_kick_levels(_new(), 6), abs=1e-4)
