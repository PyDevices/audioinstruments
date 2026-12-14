# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Cymbal module for Rhythm808, inspired by the TR-808 cymbal."""

from ...core.signal import add, clear_buffer, copy_into, create_buffer, mul, scale
from ...dsp.drums import MetallicBankCore, OneShotEnvelopeCore
from .._drums_graph import GraphDrum, MetallicBankGraph


class Rhythm808Cymbal(GraphDrum):
    NAME = "Rhythm808Cymbal"
    DISPLAY_NAME = "Rhythm808 Cymbal"
    HP = 8
    PARAMS = (("level", 7.0), ("tone", 5.0), ("decay", 5.0), ("accent", 5.0))
    GAIN = 1.25
    GRAPH_CLS = MetallicBankGraph
    GRAPH_ATTR = "_bank"
    GRAPH_KW = (("kind", "cymbal"),)

    def _alloc_bufs(self, bs):
        self._low_buf = create_buffer(bs)
        self._high_buf = create_buffer(bs)
        self._env_low_buf = create_buffer(bs)
        self._env_high_buf = create_buffer(bs)

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.core = MetallicBankCore(sr, bs)
        self.env_low = OneShotEnvelopeCore(sr, bs)
        self.env_high = OneShotEnvelopeCore(sr, bs)
        self._alloc_bufs(bs)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.core.set_block_size(block_size)
        self.env_low.set_block_size(block_size)
        self.env_high.set_block_size(block_size)
        self._alloc_bufs(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.core.reset()
        self.env_low.reset()
        self.env_high.reset()

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()

        decay_sec = 0.30 * ((3.0 / 0.30) ** (self.decay / 10.0))
        self.env_low.set_times(0.001, decay_sec * 0.9)
        self.env_high.set_times(0.001, decay_sec)

        rising = -1
        if gate is not None:
            rising, _ = self.env_high.edges.scan(gate)
        if rising >= 0:
            self.env_low.trigger(v)
            self.env_high.trigger(v)

        out = self.audio_out.buffer
        if not self.env_high.ringing and rising < 0:
            clear_buffer(out)
            return

        g = gate if rising >= 0 else None
        self.core.render_cymbal(self._low_buf, self._high_buf)
        self.env_low.render(g, self._env_low_buf)
        self.env_high.render(g, self._env_high_buf)

        t = self.tone / 10.0
        a = self.accent / 10.0
        accent_gain = (1.0 - a) + a * (v**1.85)
        lvl = self.level / 10.0
        mul(self._low_buf, self._env_low_buf)
        scale(self._low_buf, (1.2 - 0.5 * t) * lvl * accent_gain * 1.25)
        mul(self._high_buf, self._env_high_buf)
        scale(self._high_buf, (0.5 + 0.7 * t) * lvl * accent_gain * 1.25)
        copy_into(out, self._low_buf)
        add(out, self._high_buf)

    def _graph_params(self):
        v = self._gvel()
        t = self.tone / 10.0
        base = self._gain(v)
        self._bank.apply(
            decay_sec=0.30 * ((3.0 / 0.30) ** (self.decay / 10.0)),
            gain_low=(1.2 - 0.5 * t) * base,
            gain_high=(0.5 + 0.7 * t) * base,
            velocity=v,
        )
