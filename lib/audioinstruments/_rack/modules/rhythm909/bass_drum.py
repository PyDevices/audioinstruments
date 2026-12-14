# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Bass drum module for Rhythm909, inspired by the TR-909 bass drum."""

from ...dsp.drums import SweptOscillatorDrumCore
from .._drums_graph import GraphDrum, SweptOscGraph


class Rhythm909BassDrum(GraphDrum):
    NAME = "Rhythm909BassDrum"
    DISPLAY_NAME = "Rhythm909 Bass Drum"
    HP = 8
    PARAMS = (("level", 7.0), ("tune", 5.0), ("attack", 5.0), ("decay", 5.0), ("accent", 5.0))
    GAIN = 2.845
    CORE_CLS = SweptOscillatorDrumCore
    GRAPH_CLS = SweptOscGraph
    GRAPH_ATTR = "_so"
    GRAPH_SR = True
    PRIME = True

    def _init_core(self):
        c = self.core
        c.frequency = 54.0
        c.pitch_drop_cents = 2300.0
        c.sweep_time_sec = 0.032
        c.decay = 0.35
        c.click_tone_hz = 3200.0
        c.shape = 1.0

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        a = self.accent / 10.0
        o = 1.0 - a
        c = self.core
        t = self.tune / 10.0
        c.frequency = 45.0 + t * 20.0
        c.pitch_drop_cents = 1800.0 + t * 800.0
        c.decay = 0.10 + (self.decay / 10.0) * 0.80
        c.click_level = ((self.attack / 10.0) * 0.65 + 0.05) * (0.7 + 0.6 * (o + a * v))
        c.accent = a
        self._render(gate, v, o + a * (v**1.85))

    def _graph_params(self):
        v = self._gvel()
        a = self.accent / 10.0
        o = 1.0 - a
        t = self.tune / 10.0
        self._so.apply(
            frequency=45.0 + t * 20.0,
            decay_sec=0.10 + (self.decay / 10.0) * 0.80,
            drop_cents=1800.0 + t * 800.0,
            bend_time_sec=0.032,
            click_level=((self.attack / 10.0) * 0.65 + 0.05) * (0.7 + 0.6 * (o + a * v)),
            click_tone_hz=3200.0,
            gain=(self.level / 10.0) * (o + a * (v**1.85)) * 2.845,
            velocity=v,
            accent=a,
        )
