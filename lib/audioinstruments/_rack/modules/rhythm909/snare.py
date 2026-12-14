# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Snare drum module for Rhythm909, inspired by the TR-909 snare drum."""

from ...core.signal import (
    add_scaled,
    clear_buffer,
    create_buffer,
    mul,
    scale,
    scaled_into,
)
from ...dsp.biquad import BiquadFilter
from ...dsp.blocks import EdgeDetector
from ...dsp.drums import OneShotEnvelopeCore, SweptOscillatorDrumCore
from ...dsp.noise import NoiseGenerator
from .._drums_graph import GraphDrum, SweptOscGraph, _add_noise_snap, _reset_noise_snap


class Rhythm909Snare(GraphDrum):
    NAME = "Rhythm909Snare"
    DISPLAY_NAME = "Rhythm909 Snare Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("tune", 5.0), ("tone", 5.0), ("snappy", 5.0), ("accent", 5.0))
    GAIN = 1.25
    PRIME = True

    def _alloc_bufs(self, bs):
        self._buf1 = create_buffer(bs)
        self._buf2 = create_buffer(bs)
        self._white = create_buffer(bs)
        self._filtered_noise = create_buffer(bs)
        self._env_buf = create_buffer(bs)

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.edges = EdgeDetector(bs)

        self.tone1 = SweptOscillatorDrumCore(sr, bs)
        self.tone1.frequency = 180.0
        self.tone1.pitch_drop_cents = 1200.0
        self.tone1.sweep_time_sec = 0.025
        self.tone1.decay = 0.18
        self.tone1.click_level = 0.2
        self.tone1.click_tone_hz = 3000.0
        self.tone1.shape = 1.0

        self.tone2 = SweptOscillatorDrumCore(sr, bs)
        self.tone2.frequency = 330.0
        self.tone2.pitch_drop_cents = 800.0
        self.tone2.sweep_time_sec = 0.020
        self.tone2.decay = 0.15
        self.tone2.click_level = 0.15
        self.tone2.click_tone_hz = 3000.0
        self.tone2.shape = 1.0

        self.noise_gen = NoiseGenerator()
        self.noise_filter = BiquadFilter(bs, sr, mode="HP", stages=1, q=1.0)
        self.noise_filter.set(2500.0)
        self.noise_env = OneShotEnvelopeCore(sr, bs)
        self.noise_env.set_times(0.001, 0.18)
        self._alloc_bufs(bs)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.edges = EdgeDetector(block_size)
        self.tone1.set_block_size(block_size)
        self.tone2.set_block_size(block_size)
        self.noise_env.set_block_size(block_size)
        self.noise_filter = BiquadFilter(block_size, self.sample_rate, mode="HP", stages=1, q=1.0)
        self.noise_filter.set(1400.0 + (self.tone / 10.0) * 4600.0)
        self._alloc_bufs(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.tone1.reset()
        self.tone2.reset()
        self.noise_filter.reset()
        self.noise_env.reset()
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
            self.noise_env.trigger(v)

        if (
            not self.tone1.ringing
            and not self.tone2.ringing
            and not self.noise_env.ringing
            and rising < 0
        ):
            clear_buffer(self.audio_out.buffer)
            return

        tune_factor = 2.0 ** ((self.tune - 5.0) / 15.0)
        self.tone1.frequency = 180.0 * tune_factor
        self.tone2.frequency = 330.0 * tune_factor
        self.noise_filter.set(1400.0 + (self.tone / 10.0) * 4600.0)

        g = gate if rising >= 0 else None
        self.tone1.render(g, self._buf1, velocity=v)
        self.tone2.render(g, self._buf2, velocity=v)

        if self.noise_env.ringing:
            self.noise_gen.white(self._white)
            self.noise_filter.process(self._white, self._filtered_noise)
            self.noise_env.render(g, self._env_buf)
            mul(self._filtered_noise, self._env_buf)

        out = self.audio_out.buffer
        scaled_into(out, self._buf1, 1.0)
        add_scaled(out, self._buf2, 0.7, self._white)
        if self.snappy > 0.0 and self.noise_env.ringing:
            add_scaled(out, self._filtered_noise, (self.snappy / 10.0) * 1.8, self._white)
        scale(out, self._gain(v))

    def fragment(self, f):
        import audiograph as ag

        self._fragment = f
        gate = f.input(self.gate_in)
        b1, b2, b_sum = f.buffer(), f.buffer(), f.buffer()
        self._so1 = SweptOscGraph(f, gate, b1, sample_rate=self.sample_rate)
        self._so2 = SweptOscGraph(f, gate, b2, sample_rate=self.sample_rate)
        self._n_sum = f.add(ag.MIX, (b1, b2), b_sum)
        f.set(self._n_sum, 0, 1.0)
        f.set(self._n_sum, 1, 0.7)
        _add_noise_snap(
            self,
            f,
            gate,
            b_sum,
            f.output(self.audio_out),
            2500.0,
            decay_sec=0.18,
        )
        self._bind_graph(f)

    def _graph_prime(self, run):
        self._so1.prime_frequency(self.block_size)
        self._so2.prime_frequency(self.block_size)
        run(self._fragment.bits, (self._so1.n_osc, self._so2.n_osc))
        self._graph_params()

    def _graph_reset(self):
        f = self._fragment
        self._so1.reset(f)
        self._so2.reset(f)
        _reset_noise_snap(self)

    def _graph_params(self):
        v = self._gvel()
        gain = self._gain(v)
        tune_factor = 2.0 ** ((self.tune - 5.0) / 15.0)
        self._so1.apply(
            frequency=180.0 * tune_factor,
            decay_sec=0.18,
            drop_cents=1200.0,
            bend_time_sec=0.025,
            click_level=0.2,
            click_tone_hz=3000.0,
            gain=gain,
            velocity=v,
            accent=0.5,
            amp_step=2.0,
        )
        self._so2.apply(
            frequency=330.0 * tune_factor,
            decay_sec=0.15,
            drop_cents=800.0,
            bend_time_sec=0.020,
            click_level=0.15,
            click_tone_hz=3000.0,
            gain=gain,
            velocity=v,
            accent=0.5,
            amp_step=2.0,
        )
        f, ag = self._fragment, self._ag
        f.set(self._n_filt, ag.BIQUAD_FREQUENCY, 1400.0 + (self.tone / 10.0) * 4600.0)
        f.set(self._n_noise_vca, ag.VCA_GAIN, (self.snappy / 10.0) * 1.8 * gain)
