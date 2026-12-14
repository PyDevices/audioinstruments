# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Bass drum module for Rhythm808, inspired by the TR-808 bass drum."""

from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, GraphDrum


class Rhythm808BassDrum(GraphDrum):
    NAME = "Rhythm808BassDrum"
    DISPLAY_NAME = "Rhythm808 Bass Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("tone", 5.0), ("decay", 5.0), ("accent", 5.0))
    GAIN = 8.95
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True

    def _init_core(self):
        c = self.core
        c.frequency = 52.7
        c.pitch_drop_cents = 232.0
        c.bend_time_sec = 0.035
        c.hpf_hz = 32.0

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        a = self.accent / 10.0
        o = 1.0 - a
        c = self.core
        c.decay = 0.08 * ((1.6 / 0.08) ** (self.decay / 10.0))
        t = self.tone / 10.0
        k = 0.8 + 0.4 * (o + a * v)
        c.click_tone_hz = (300.0 * ((3000.0 / 300.0) ** t)) * k
        c.click_level = (0.08 + 0.25 * t) * k
        self._render(gate, v, o + a * (v**1.85))

    def _graph_params(self):
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        t = self.tone / 10.0
        k = 0.8 + 0.4 * (o + a * v)
        self._bt.apply(
            frequency=52.7,
            decay_sec=0.08 * ((1.6 / 0.08) ** (self.decay / 10.0)),
            drop_cents=232.0,
            bend_time_sec=0.035,
            click_level=(0.08 + 0.25 * t) * k,
            click_tone_hz=(300.0 * ((3000.0 / 300.0) ** t)) * k,
            gain=(self.level / 10.0) * (o + a * (v**1.85)) * 8.95,
            velocity=v,
        )
