# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Hi-hat modules for Rhythm909, inspired by the TR-909 closed and open hi-hats."""

from ...core.signal import clear_buffer, create_buffer, mul, scale
from ...dsp.drums import BitDepthRateCore, MetallicBankCore, OneShotEnvelopeCore
from .._drums_graph import CrushGraph, GraphDrum, MetallicBankGraph


class _Hat909(GraphDrum):
    PARAMS = (
        ("level", 7.0),
        ("decay", 5.0),
        ("accent", 5.0),
        ("bits", 6.0, 4.0, 8.0),
        ("crush", True),
    )
    GAIN = 1.98
    DECAY_INIT = 0.070
    DECAY_MIN = 0.040
    DECAY_SPAN = 0.080

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.core = MetallicBankCore(sr, bs)
        self.env = OneShotEnvelopeCore(sr, bs)
        self.env.set_times(0.001, self.DECAY_INIT)
        self.crusher = BitDepthRateCore(sr, bs)
        self.crusher.rate = 32000.0
        self.crusher.bits = 6
        self.crusher.crush = True
        self._hat_buf = create_buffer(bs)
        self._env_buf = create_buffer(bs)

    def on_param(self, name, value):
        setattr(self, name, value)
        if name == "bits":
            self.crusher.bits = int(round(value))
        elif name == "crush":
            self.crusher.crush = bool(value)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.core.set_block_size(block_size)
        self.env.set_block_size(block_size)
        self.crusher.set_block_size(block_size)
        self._hat_buf = create_buffer(block_size)
        self._env_buf = create_buffer(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.core.reset()
        self.env.reset()
        self.crusher.reset()

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        self.env.set_times(0.001, self.DECAY_MIN + (self.decay / 10.0) * self.DECAY_SPAN)
        self.env.render(gate, self._env_buf)
        if not self.env.ringing:
            clear_buffer(self.audio_out.buffer)
            return
        self.core.render_hats(self._hat_buf)
        out = self.audio_out.buffer
        self.crusher.process(self._hat_buf, out)
        mul(out, self._env_buf)
        scale(out, self._gain(v))

    def fragment(self, f):
        import audiograph as ag

        self._fragment = f
        gate = f.input(self.gate_in)
        b_bank, b_crushed = f.buffer(), f.buffer()
        self._bank = MetallicBankGraph(f, gate, b_bank, kind="hats", enveloped=False, shared=False)
        self._crush = CrushGraph(f, b_bank, b_crushed, sample_rate=self.sample_rate)
        self._vca = f.add(ag.VCA, (b_crushed, self._bank.b_env, None), f.output(self.audio_out))
        f.set(self._vca, ag.VCA_SELECT, 0.0)
        f.set(self._vca, ag.VCA_GAIN, 1.0)
        self._bind_graph(f)

    def _graph_reset(self):
        f = self._fragment
        self._bank.reset(f)
        self._crush.reset(f)
        f.reset(self._vca)

    def _graph_params(self):
        self._bank.apply(
            decay_sec=self.DECAY_MIN + (self.decay / 10.0) * self.DECAY_SPAN,
            gain_low=1.0,
            velocity=1.0,
        )
        self._crush.apply(
            bits=self.bits,
            rate=32000.0,
            crush=bool(self.crush),
            gain=self._gain(self._gvel()),
        )


class Rhythm909ClosedHat(_Hat909):
    NAME = "Rhythm909ClosedHat"
    DISPLAY_NAME = "Rhythm909 Closed Hat"


class Rhythm909OpenHat(_Hat909):
    NAME = "Rhythm909OpenHat"
    DISPLAY_NAME = "Rhythm909 Open Hat"
    DECAY_INIT = 0.450
    DECAY_MIN = 0.150
    DECAY_SPAN = 0.850
