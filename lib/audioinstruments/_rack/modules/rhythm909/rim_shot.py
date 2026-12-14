# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Rim shot module for Rhythm909, inspired by the TR-909 rim shot."""

from ...core.signal import add_scaled, clear_buffer, copy_into, create_buffer, scale
from ...dsp.biquad import BiquadFilter
from ...dsp.blocks import EdgeDetector
from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import GraphDrum, _add_dual_bt


class Rhythm909RimShot(GraphDrum):
    NAME = "Rhythm909RimShot"
    DISPLAY_NAME = "Rhythm909 Rim Shot"
    GAIN = 1.76

    def _alloc_bufs(self, bs):
        self._buf1 = create_buffer(bs)
        self._buf2 = create_buffer(bs)
        self._sum = create_buffer(bs)

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.edges = EdgeDetector(bs)
        self.tone1 = BridgedTDrumCore(sr, bs)
        self.tone1.frequency = 220.0
        self.tone1.decay = 0.022
        self.tone1.pitch_drop_cents = 0.0
        self.tone1.click_level = 0.4
        self.tone1.click_tone_hz = 3500.0

        self.tone2 = BridgedTDrumCore(sr, bs)
        self.tone2.frequency = 1750.0
        self.tone2.decay = 0.018
        self.tone2.pitch_drop_cents = 0.0
        self.tone2.click_level = 0.35
        self.tone2.click_tone_hz = 3500.0

        self.hpf = BiquadFilter(bs, sr, mode="HP", stages=1, q=1.0)
        self.hpf.set(200.0)
        self._alloc_bufs(bs)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.edges = EdgeDetector(block_size)
        self.tone1.set_block_size(block_size)
        self.tone2.set_block_size(block_size)
        self.hpf = BiquadFilter(block_size, self.sample_rate, mode="HP", stages=1, q=1.0)
        self.hpf.set(200.0)
        self._alloc_bufs(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.tone1.reset()
        self.tone2.reset()
        self.hpf.reset()
        self.edges.high = False

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()

        rising = -1
        if gate is not None:
            rising, _ = self.edges.scan(gate)
        if rising >= 0:
            self.tone1.trigger(v)
            self.tone2.trigger(v)

        if not self.tone1.ringing and not self.tone2.ringing and rising < 0:
            clear_buffer(self.audio_out.buffer)
            return

        g = gate if rising >= 0 else None
        self.tone1.render(g, self._buf1, velocity=v)
        self.tone2.render(g, self._buf2, velocity=v)
        copy_into(self._sum, self._buf1)
        add_scaled(self._sum, self._buf2, 0.85, self._buf1)
        out = self.audio_out.buffer
        self.hpf.process(self._sum, out)
        scale(out, self._gain(v))

    def fragment(self, f):
        self._fragment = f
        _add_dual_bt(self, f, f.input(self.gate_in), hp_hz=200.0, g2=0.85)
        self._bind_graph(f)

    def _graph_reset(self):
        f = self._fragment
        self._bt1.reset(f)
        self._bt2.reset(f)
        f.reset(self._n_hp)

    def _graph_params(self):
        v = self._gvel()
        gain = self._gain(v)
        self._bt1.apply(
            frequency=220.0,
            decay_sec=0.022,
            drop_cents=0.0,
            bend_time_sec=0.001,
            click_level=0.4,
            click_tone_hz=3500.0,
            gain=gain,
            velocity=v,
            amp_step=0.40,
        )
        self._bt2.apply(
            frequency=1750.0,
            decay_sec=0.018,
            drop_cents=0.0,
            bend_time_sec=0.001,
            click_level=0.35,
            click_tone_hz=3500.0,
            gain=gain,
            velocity=v,
            amp_step=0.40,
        )
