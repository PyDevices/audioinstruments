# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Rim shot module for Rhythm808, inspired by the TR-808 rim shot."""

from ...dsp.drums import RimShotCore
from .._drums_graph import GraphDrum, _add_dual_bt


class Rhythm808RimShot(GraphDrum):
    NAME = "Rhythm808RimShot"
    DISPLAY_NAME = "Rhythm808 Rim Shot"
    GAIN = 2.115
    CORE_CLS = RimShotCore

    def fragment(self, f):
        self._fragment = f
        _add_dual_bt(self, f, f.input(self.gate_in), hp_hz=450.0)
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
            frequency=480.0,
            decay_sec=0.03,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.4,
            click_tone_hz=3000.0,
            gain=gain,
            velocity=v,
            amp_step=0.40,
        )
        self._bt2.apply(
            frequency=1700.0,
            decay_sec=0.025,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.3,
            click_tone_hz=3000.0,
            gain=0.8 * gain,
            velocity=v,
            amp_step=0.40,
        )
