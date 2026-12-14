# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Snare drum module for Rhythm808, inspired by the TR-808 snare drum."""

from ...dsp.drums import NoiseSnareCore
from .._drums_graph import GraphDrum, _add_dual_bt, _add_noise_snap, _reset_noise_snap


class Rhythm808Snare(GraphDrum):
    NAME = "Rhythm808Snare"
    DISPLAY_NAME = "Rhythm808 Snare Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("tone", 5.0), ("snappy", 5.0), ("accent", 5.0))
    GAIN = 1.76
    CORE_CLS = NoiseSnareCore

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        a = self.accent / 10.0
        o = 1.0 - a
        self.core.tone_bal = self.tone
        self.core.snappy = min(10.0, self.snappy * (o + a * (0.2 + 1.2 * (v**1.2))))
        self._render(gate, v, o + a * (v**1.85))

    def fragment(self, f):
        self._fragment = f
        gate = f.input(self.gate_in)
        b_tones = _add_dual_bt(self, f, gate)
        _add_noise_snap(
            self,
            f,
            gate,
            b_tones,
            f.output(self.audio_out),
            1800.0,
            decay_sec=0.12,
        )
        self._bind_graph(f)

    def _graph_reset(self):
        f = self._fragment
        self._bt1.reset(f)
        self._bt2.reset(f)
        _reset_noise_snap(self)

    def _graph_params(self):
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        snappy = min(10.0, self.snappy * (o + a * (0.2 + 1.2 * (v**1.2))))
        t = max(0.0, min(1.0, self.tone / 10.0))
        gain = (self.level / 10.0) * (o + a * (v**1.85)) * 1.76
        self._bt1.apply(
            frequency=238.0,
            decay_sec=0.09,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.1,
            click_tone_hz=1000.0,
            gain=(1.2 - 0.4 * t) * gain,
            velocity=v,
            amp_step=0.40,
        )
        self._bt2.apply(
            frequency=476.0,
            decay_sec=0.08,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.1,
            click_tone_hz=1000.0,
            gain=(0.5 + 0.5 * t) * gain,
            velocity=v,
            amp_step=0.40,
        )
        self._fragment.set(self._n_noise_vca, self._ag.VCA_GAIN, (snappy / 10.0) * 1.6 * gain)
