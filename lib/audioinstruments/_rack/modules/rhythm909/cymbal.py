# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Crash and ride cymbal modules for Rhythm909, inspired by the TR-909 cymbals."""

from ...core.signal import (
    add_scaled,
    clear_buffer,
    create_buffer,
    mul,
    scale,
    scaled_into,
)
from ...dsp.biquad import BiquadFilter
from ...dsp.drums import BitDepthRateCore, MetallicBankCore, OneShotEnvelopeCore
from ...dsp.noise import NoiseGenerator
from ...dsp.oscillator import OscillatorCore
from .._drums_graph import CRASH_TIMES, RIDE_TIMES, Cymbal909Graph, GraphDrum, relative_decay


class _Cymbal(GraphDrum):
    HP = 8
    PARAMS = (
        ("level", 7.0),
        ("tune", 5.0),
        ("accent", 5.0),
        ("bits", 6.0, 4.0, 8.0),
        ("crush", True),
    )
    GAIN = 1.25
    GRAPH_CLS = Cymbal909Graph
    GRAPH_ATTR = "_cym"
    GRAPH_SR = True
    KIND = "crash"
    TIMES = CRASH_TIMES
    GAINS = (1.1, 0.45, 0.5, 0.9)

    def _alloc_bufs(self, bs):
        self._low_buf = create_buffer(bs)
        self._high_buf = create_buffer(bs)
        self._third_buf = create_buffer(bs)
        self._env_low_buf = create_buffer(bs)
        self._env_high_buf = create_buffer(bs)
        self._env_third_buf = create_buffer(bs)
        self._mix_buf = create_buffer(bs)
        self._tmp = create_buffer(bs)

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.core = MetallicBankCore(sr, bs)
        self.core.cym_low.set(3400.0)
        self.core.cym_high.set(7100.0)

        low, high, third = self.TIMES
        self.env_low = OneShotEnvelopeCore(sr, bs)
        self.env_high = OneShotEnvelopeCore(sr, bs)
        self.env_third = OneShotEnvelopeCore(sr, bs)
        self.env_low.set_times(0.001, relative_decay(low, high))
        self.env_high.set_times(0.001, high)
        self.env_third.set_times(0.001, relative_decay(third, high))

        if self.KIND == "crash":
            self.noise_gen = NoiseGenerator()
            self.noise_filter = BiquadFilter(bs, sr, mode="HP", stages=1, q=1.0)
            self.noise_filter.set(6000.0)
        else:
            self.bell_osc = OscillatorCore(sr)

        self.crusher = BitDepthRateCore(sr, bs)
        self.crusher.rate = 32000.0
        self.crusher.bits = 6
        self.crusher.crush = True
        self._last_tune = -1.0
        self._alloc_bufs(bs)

    def on_param(self, name, value):
        setattr(self, name, value)
        if name == "bits":
            self.crusher.bits = int(round(value))
        elif name == "crush":
            self.crusher.crush = bool(value)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.core.set_block_size(block_size)
        self.env_low.set_block_size(block_size)
        self.env_high.set_block_size(block_size)
        self.env_third.set_block_size(block_size)
        if self.KIND == "crash":
            self.noise_filter = BiquadFilter(
                block_size, self.sample_rate, mode="HP", stages=1, q=1.0
            )
            self.noise_filter.set(6000.0)
        self.crusher.set_block_size(block_size)
        self._alloc_bufs(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.core.reset()
        self.env_low.reset()
        self.env_high.reset()
        self.env_third.reset()
        if self.KIND == "crash":
            self.noise_filter.reset()
        else:
            self.bell_osc.reset()
        self.crusher.reset()

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()

        if abs(self.tune - self._last_tune) > 1e-4:
            self._last_tune = self.tune
            target_rate = 24000.0 + (self.tune / 10.0) * 16000.0
            self.crusher.set_rate(target_rate)
            tune_ratio = target_rate / 32000.0
            self.core.tune_ratio = tune_ratio
            self.core.cym_low.set(min(self.sample_rate * 0.45, 3400.0 * tune_ratio))
            self.core.cym_high.set(min(self.sample_rate * 0.45, 7100.0 * tune_ratio))
        else:
            tune_ratio = self.core.tune_ratio

        self.env_low.render(gate, self._env_low_buf)
        self.env_high.render(gate, self._env_high_buf)
        self.env_third.render(gate, self._env_third_buf)

        if not self.env_high.ringing:
            self.env_low.stop()
            self.env_third.stop()
            clear_buffer(self.audio_out.buffer)
            return

        a = self.accent / 10.0
        o = 1.0 - a
        g_hi, g_3, b0, b1 = self.GAINS
        high_boost = o + a * (b0 + b1 * v)

        self.core.render_cymbal(self._low_buf, self._high_buf)
        mul(self._low_buf, self._env_low_buf)

        if self.KIND == "crash":
            self.noise_gen.white(self._tmp)
            self.noise_filter.process(self._tmp, self._third_buf)
            mul(self._third_buf, self._env_third_buf)
        elif self.env_third.ringing:
            self.bell_osc.render(
                block_size, base_freq_hz=820.0 * tune_ratio, pulse_width=0.5, pulse=self._third_buf
            )
            mul(self._third_buf, self._env_third_buf)
        else:
            clear_buffer(self._third_buf)

        scaled_into(self._mix_buf, self._low_buf, 0.9)
        add_scaled(self._mix_buf, self._high_buf, g_hi * high_boost, self._tmp)
        add_scaled(self._mix_buf, self._third_buf, g_3 * high_boost, self._tmp)

        out = self.audio_out.buffer
        self.crusher.process(self._mix_buf, out)
        mul(out, self._env_high_buf)
        scale(out, (self.level / 10.0) * (o + a * (v**1.85)) * 1.25)

    def _graph_params(self):
        self._cym.apply(
            tune=self.tune,
            bits=self.bits,
            crush=bool(self.crush),
            accent=self.accent / 10.0,
            velocity=self._velocity,
            level=self.level,
        )


class Rhythm909Crash(_Cymbal):
    NAME = "Rhythm909Crash"
    DISPLAY_NAME = "Rhythm909 Crash Cymbal"
    KIND = "crash"
    GRAPH_KW = (("kind", "crash"),)
    TIMES = CRASH_TIMES
    GAINS = (1.1, 0.45, 0.5, 0.9)


class Rhythm909Ride(_Cymbal):
    NAME = "Rhythm909Ride"
    DISPLAY_NAME = "Rhythm909 Ride Cymbal"
    KIND = "ride"
    GRAPH_KW = (("kind", "ride"),)
    TIMES = RIDE_TIMES
    GAINS = (1.2, 0.5, 0.6, 0.7)
