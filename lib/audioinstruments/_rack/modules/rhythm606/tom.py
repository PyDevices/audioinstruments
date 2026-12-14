# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Low and high tom modules for Rhythm606, inspired by the TR-606 toms."""

from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, SpecDrumVoice

TOM_SPECS = {
    "low": {"base_freq": 120.0, "hpf": 35.0},
    "high": {"base_freq": 180.0, "hpf": 50.0},
}


class Rhythm606Tom(SpecDrumVoice):
    NAME = "Rhythm606Tom"
    DISPLAY_NAME = "Rhythm606 Tom"
    SPECS = TOM_SPECS
    PARAMS = (("level", 7.0), ("accent", 5.0), ("tune", 5.0), ("decay", 5.0))
    GAIN = 7.1
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True
    GRAPH_KW = (("noise", True),)

    def set_which(self, which):
        self.which = which
        spec = TOM_SPECS[which]
        self.core.frequency = spec["base_freq"]
        self.core.hpf_hz = spec["hpf"]

    def _init_core(self):
        spec = self._spec()
        c = self.core
        c.frequency = spec["base_freq"]
        c.decay = 0.25
        c.pitch_drop_cents = 75.0
        c.bend_time_sec = 0.025
        c.click_level = 0.18
        c.click_tone_hz = 1800.0
        c.noise_mix = 0.09
        c.noise_decay_sec = 0.025
        c.hpf_hz = spec["hpf"]

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        self.core.frequency = self._spec()["base_freq"] * (2.0 ** ((self.tune - 5.0) / 15.0))
        self.core.decay = 0.25 * (2.0 ** ((self.decay - 5.0) / 5.0))
        a = self.accent / 10.0
        self._render(gate, v, (1.0 - a) + a * (v**1.85))

    def _graph_params(self):
        v = self._gvel()
        self._bt.apply(
            frequency=self._spec()["base_freq"] * (2.0 ** ((self.tune - 5.0) / 15.0)),
            decay_sec=0.25 * (2.0 ** ((self.decay - 5.0) / 5.0)),
            drop_cents=75.0,
            bend_time_sec=0.025,
            click_level=0.18,
            click_tone_hz=1800.0,
            noise_mix=0.09,
            noise_decay_sec=0.025,
            gain=self._gain(v),
            velocity=v,
        )
