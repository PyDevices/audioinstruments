# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Bass drum module for Rhythm606, inspired by the TR-606 bass drum."""

from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, GraphDrum


class Rhythm606BassDrum(GraphDrum):
    NAME = "Rhythm606BassDrum"
    DISPLAY_NAME = "Rhythm606 Bass Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("accent", 5.0), ("tune", 5.0), ("decay", 5.0))
    GAIN = 4.745
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True

    def _init_core(self):
        c = self.core
        c.frequency = 56.0
        c.pitch_drop_cents = 140.0
        c.bend_time_sec = 0.025
        c.hpf_hz = 32.0

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        a = self.accent / 10.0
        o = 1.0 - a
        c = self.core
        c.frequency = 56.0 * (2.0 ** ((self.tune - 5.0) / 15.0))
        c.decay = 0.20 * (2.0 ** ((self.decay - 5.0) / 5.0))
        k = 0.8 + 0.4 * (o + a * v)
        c.click_tone_hz = 2800.0 * k
        c.click_level = 0.35 * k
        self._render(gate, v, o + a * (v**1.85))

    def _graph_params(self):
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        k = 0.8 + 0.4 * (o + a * v)
        self._bt.apply(
            frequency=56.0 * (2.0 ** ((self.tune - 5.0) / 15.0)),
            decay_sec=0.20 * (2.0 ** ((self.decay - 5.0) / 5.0)),
            drop_cents=140.0,
            bend_time_sec=0.025,
            click_level=0.35 * k,
            click_tone_hz=2800.0 * k,
            gain=(self.level / 10.0) * (o + a * (v**1.85)) * 4.745,
            velocity=v,
        )
