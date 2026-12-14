# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Claves module for Rhythm808, inspired by the TR-808 claves."""

from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, GraphDrum


class Rhythm808Claves(GraphDrum):
    NAME = "Rhythm808Claves"
    DISPLAY_NAME = "Rhythm808 Claves"
    GAIN = 2.985
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True

    def _init_core(self):
        c = self.core
        c.frequency = 2500.0
        c.decay = 0.025
        c.pitch_drop_cents = 0.0
        c.click_level = 0.3
        c.click_tone_hz = 4000.0
        c.noise_mix = 0.0
        c.hpf_hz = 200.0

    def _graph_params(self):
        v = self._gvel()
        self._bt.apply(
            frequency=2500.0,
            decay_sec=0.025,
            drop_cents=0.0,
            bend_time_sec=0.035,
            click_level=0.3,
            click_tone_hz=4000.0,
            gain=self._gain(v),
            velocity=v,
        )
