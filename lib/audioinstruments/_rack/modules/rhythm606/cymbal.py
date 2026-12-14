# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Cymbal module for Rhythm606, inspired by the TR-606 cymbal."""

from ...core.signal import (
    add,
    add_scaled,
    clear_buffer,
    copy_into,
    create_buffer,
    mul,
    scale,
)
from ...dsp.biquad import BiquadFilter
from ...dsp.drums import MetallicBankCore, OneShotEnvelopeCore
from ...dsp.noise import NoiseGenerator
from .._drums_graph import GraphDrum, MetallicBankGraph, _add_noise_snap, _reset_noise_snap


class Rhythm606Cymbal(GraphDrum):
    NAME = "Rhythm606Cymbal"
    DISPLAY_NAME = "Rhythm606 Cymbal"
    HP = 8
    PARAMS = (("level", 7.0), ("accent", 5.0), ("tune", 5.0), ("decay", 5.0))
    GAIN = 1.1

    def _alloc_bufs(self, bs):
        self._low_buf = create_buffer(bs)
        self._high_buf = create_buffer(bs)
        self._env_low_buf = create_buffer(bs)
        self._env_high_buf = create_buffer(bs)
        self._white = create_buffer(bs)
        self._filtered_noise = create_buffer(bs)
        self._env_noise_buf = create_buffer(bs)

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.core = MetallicBankCore(sr, bs)
        self.core.cym_low.set(3600.0)
        self.core.cym_high.set(7500.0)
        self.env_low = OneShotEnvelopeCore(sr, bs)
        self.env_high = OneShotEnvelopeCore(sr, bs)
        self.env_noise = OneShotEnvelopeCore(sr, bs)
        self.env_low.set_times(0.001, 0.68)
        self.env_high.set_times(0.001, 0.80)
        self.env_noise.set_times(0.001, 0.56)
        self.noise_gen = NoiseGenerator()
        self.noise_filter = BiquadFilter(bs, sr, mode="HP", stages=1, q=1.0)
        self.noise_filter.set(6500.0)
        self._alloc_bufs(bs)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.core.set_block_size(block_size)
        self.core.cym_low.set(3600.0)
        self.core.cym_high.set(7500.0)
        self.env_low.set_block_size(block_size)
        self.env_high.set_block_size(block_size)
        self.env_noise.set_block_size(block_size)
        self.noise_filter = BiquadFilter(block_size, self.sample_rate, mode="HP", stages=1, q=1.0)
        self.noise_filter.set(6500.0)
        self._alloc_bufs(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.core.reset()
        self.env_low.reset()
        self.env_high.reset()
        self.env_noise.reset()
        self.noise_filter.reset()

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()

        tune_ratio = 2.0 ** ((self.tune - 5.0) / 15.0)
        self.core.cym_low.set(3600.0 * tune_ratio)
        self.core.cym_high.set(7500.0 * tune_ratio)

        decay_sec = 0.80 * (2.0 ** ((self.decay - 5.0) / 5.0))
        self.env_low.set_times(0.001, decay_sec * 0.85)
        self.env_high.set_times(0.001, decay_sec)
        self.env_noise.set_times(0.001, decay_sec * 0.70)

        rising = -1
        if gate is not None:
            rising, _ = self.env_high.edges.scan(gate)
        if rising >= 0:
            self.env_low.trigger(v)
            self.env_high.trigger(v)
            self.env_noise.trigger(v)

        out = self.audio_out.buffer
        if not self.env_high.ringing and rising < 0:
            clear_buffer(out)
            return

        a = self.accent / 10.0
        o = 1.0 - a
        accent_bright = o + a * v

        g = gate if rising >= 0 else None
        self.core.render_cymbal(self._low_buf, self._high_buf)
        self.env_low.render(g, self._env_low_buf)
        self.env_high.render(g, self._env_high_buf)

        mul(self._low_buf, self._env_low_buf)
        mul(self._high_buf, self._env_high_buf)
        scale(self._low_buf, 1.2 - 0.4 * accent_bright)
        scale(self._high_buf, 0.7 + 0.6 * accent_bright)
        copy_into(out, self._high_buf)
        add(out, self._low_buf)

        if self.env_noise.ringing:
            self.noise_gen.white(self._white)
            self.noise_filter.process(self._white, self._filtered_noise)
            self.env_noise.render(g, self._env_noise_buf)
            mul(self._filtered_noise, self._env_noise_buf)
            add_scaled(out, self._filtered_noise, 0.4 * accent_bright, self._white)

        scale(out, (self.level / 10.0) * (o + a * (v**1.85)) * 1.1)

    def fragment(self, f):
        self._fragment = f
        gate = f.input(self.gate_in)
        b_bank = f.buffer()
        self._bank = MetallicBankGraph(f, gate, b_bank, kind="cymbal")
        _add_noise_snap(
            self,
            f,
            gate,
            b_bank,
            f.output(self.audio_out),
            6500.0,
            noise_first=True,
        )
        self._bind_graph(f)

    def _graph_reset(self):
        self._bank.reset(self._fragment)
        _reset_noise_snap(self)

    def _graph_params(self):
        ag, f = self._ag, self._fragment
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        accent_bright = o + a * v
        tune_ratio = 2.0 ** ((self.tune - 5.0) / 15.0)
        decay_sec = 0.80 * (2.0 ** ((self.decay - 5.0) / 5.0))
        gain = (self.level / 10.0) * (o + a * (v**1.85)) * 1.1
        self._bank.set_tune(1.0, 3600.0 * tune_ratio, 7500.0 * tune_ratio)
        self._bank.apply(
            decay_sec=decay_sec,
            gain_low=(1.2 - 0.4 * accent_bright) * gain,
            gain_high=(0.7 + 0.6 * accent_bright) * gain,
            velocity=v,
            low_ratio=0.85,
        )
        noise_sec = decay_sec * 0.70
        f.set(self._n_noise_env, ag.DECAY_DECAY, noise_sec)
        f.set(self._n_noise_env, ag.DECAY_RESTRIKE, noise_sec)
        f.set(self._n_noise_vca, ag.VCA_GAIN, 0.4 * accent_bright * gain)
