# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Metal beat voice module for Rhythm78, inspired by the Roland CR-78."""

import math

from ...core.signal import clear_buffer, create_buffer, mul, scale, sub
from ...dsp.biquad import BiquadFilter
from ...dsp.blocks import EdgeDetector, Ramp, exp_segment
from ...dsp.oscillator import OscillatorCore
from .._drums_graph import GraphDrum, MetalBeat78Graph


class Rhythm78MetalBeat(GraphDrum):
    """A square wave under a short envelope, high-passed to a metal tick."""

    NAME = "Rhythm78MetalBeat"
    DISPLAY_NAME = "Rhythm78 Metal Beat"
    GRAPH_CLS = MetalBeat78Graph

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.edges = EdgeDetector(bs)
        self.ramp = Ramp(bs)
        self.osc = OscillatorCore(sr)
        self.filter = BiquadFilter(bs, sr, mode="HP", stages=1, q=MetalBeat78Graph.Q)
        self.filter.set(MetalBeat78Graph.CUTOFF)
        self.ringing = False
        self._amp = 0.0
        self._rise = 0.0
        self._decay = math.exp(-4.60517 / (float(sr) * MetalBeat78Graph.DECAY_SEC))
        self._rise_r = math.exp(-4.60517 / (float(sr) * MetalBeat78Graph.RISE_SEC))
        for name in ("_tone", "_env", "_rise_buf"):
            self.add_scratch(name)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.edges = EdgeDetector(block_size)
        self.ramp = Ramp(block_size)
        self.filter = BiquadFilter(
            block_size, self.sample_rate, mode="HP", stages=1, q=MetalBeat78Graph.Q
        )
        self.filter.set(MetalBeat78Graph.CUTOFF)
        self._tone = create_buffer(block_size)
        self._env = create_buffer(block_size)
        self._rise_buf = create_buffer(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.osc.reset()
        self.filter.reset()
        self.edges.high = False
        self.ringing = False
        self._amp = 0.0
        self._rise = 0.0

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        if gate is not None and self.edges.scan(gate)[0] >= 0:
            self.ringing = True
            self._amp = v
            self._rise = v

        out = self.audio_out.buffer
        if not self.ringing:
            clear_buffer(out)
            return

        self.osc.render(
            self.block_size,
            base_freq_hz=MetalBeat78Graph.FREQ,
            pulse_width=0.5,
            pulse=self._tone,
        )
        self._amp = exp_segment(self._env, self._amp, 0.0, self._decay, self.ramp)
        self._rise = exp_segment(self._rise_buf, self._rise, 0.0, self._rise_r, self.ramp)
        sub(self._env, self._rise_buf)
        mul(self._tone, self._env)
        self.filter.process(self._tone, out)
        scale(out, self._gain(v, MetalBeat78Graph.GAIN))

        if self._amp < 2e-4:
            self._amp = 0.0
            self._rise = 0.0
            self.ringing = False
