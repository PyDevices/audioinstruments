# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Snare drum module for Rhythm606, inspired by the TR-606 snare drum."""

from ...dsp.drums import NoiseSnareCore
from .._drums_graph import GraphDrum, _add_dual_bt, _add_noise_snap, _reset_noise_snap


class Rhythm606Snare(GraphDrum):
    NAME = "Rhythm606Snare"
    DISPLAY_NAME = "Rhythm606 Snare Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("accent", 5.0), ("tune", 5.0), ("decay", 5.0))
    GAIN = 1.11
    CORE_CLS = NoiseSnareCore

    def _init_core(self):
        c = self.core
        c.tone1.frequency = 200.0
        c.tone1.decay = 0.12
        c.tone1.click_level = 0.05
        c.tone1.hpf_hz = 60.0
        c.tone2.frequency = 350.0
        c.tone2.decay = 0.10
        c.tone2.click_level = 0.05
        c.tone2.hpf_hz = 60.0
        c.noise_filter.set(2200.0)
        c.noise_env.set_times(0.001, 0.15)
        c.tone_bal = 3.0
        c.snappy = 9.0

    def set_block_size(self, block_size):
        super().set_block_size(block_size)
        self.core.noise_filter.set(2200.0)

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        a = self.accent / 10.0
        o = 1.0 - a
        c = self.core
        tune_ratio = 2.0 ** ((self.tune - 5.0) / 15.0)
        decay_mult = 2.0 ** ((self.decay - 5.0) / 5.0)
        c.tone1.frequency = 200.0 * tune_ratio
        c.tone2.frequency = 350.0 * tune_ratio
        c.tone1.decay = 0.12 * decay_mult
        c.tone2.decay = 0.10 * decay_mult
        c.noise_env.set_times(0.001, 0.15 * decay_mult)
        c.tone_bal = 3.0
        c.snappy = min(10.0, 9.0 * (o + a * (0.3 + 1.1 * (v**1.2))))
        self._render(gate, v, o + a * (v**1.85))

    def fragment(self, f):
        self._fragment = f
        gate = f.input(self.gate_in)
        b_tones = _add_dual_bt(self, f, gate)
        _add_noise_snap(self, f, gate, b_tones, f.output(self.audio_out), 2200.0)
        self._bind_graph(f)

    def _graph_reset(self):
        f = self._fragment
        self._bt1.reset(f)
        self._bt2.reset(f)
        _reset_noise_snap(self)

    def _graph_params(self):
        ag, f = self._ag, self._fragment
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        tune_ratio = 2.0 ** ((self.tune - 5.0) / 15.0)
        decay_mult = 2.0 ** ((self.decay - 5.0) / 5.0)
        snappy = min(10.0, 9.0 * (o + a * (0.3 + 1.1 * (v**1.2))))
        gain = (self.level / 10.0) * (o + a * (v**1.85)) * 1.11
        self._bt1.apply(
            frequency=200.0 * tune_ratio,
            decay_sec=0.12 * decay_mult,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.05,
            click_tone_hz=1000.0,
            gain=1.08 * gain,
            velocity=v,
            amp_step=0.40,
        )
        self._bt2.apply(
            frequency=350.0 * tune_ratio,
            decay_sec=0.10 * decay_mult,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.05,
            click_tone_hz=1000.0,
            gain=0.65 * gain,
            velocity=v,
            amp_step=0.40,
        )
        noise_sec = 0.15 * decay_mult
        f.set(self._n_noise_env, ag.DECAY_DECAY, noise_sec)
        f.set(self._n_noise_env, ag.DECAY_RESTRIKE, noise_sec)
        f.set(self._n_noise_vca, ag.VCA_GAIN, (snappy / 10.0) * 1.6 * gain)
