# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Tom module for Rhythm808, inspired by the TR-808 low, mid, and high toms."""

from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, SpecDrumVoice

TOM_SPECS = {
    "low": {"freq_range": (80.0, 100.0), "decay": 0.35, "drop": 60.0, "hpf": 30.0},
    "mid": {"freq_range": (120.0, 160.0), "decay": 0.24, "drop": 88.0, "hpf": 40.0},
    "high": {"freq_range": (165.0, 220.0), "decay": 0.29, "drop": 45.0, "hpf": 50.0},
}


class _TunedBT(SpecDrumVoice):
    PARAMS = (("level", 7.0), ("tuning", 5.0), ("accent", 5.0))
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True
    BEND_SEC = 0.025
    CLICK_LEVEL = 0.15
    CLICK_HZ = 1500.0
    NOISE_MIX = 0.0

    def _freq(self, spec):
        lo, hi = spec["freq_range"]
        return lo + max(0.0, min(1.0, self.tuning / 10.0)) * (hi - lo)

    def set_which(self, which):
        self.which = which
        spec = self.SPECS[which]
        c = self.core
        c.decay = spec["decay"]
        c.pitch_drop_cents = spec["drop"]
        c.hpf_hz = spec["hpf"]
        c.frequency = self._freq(spec)

    def _init_core(self):
        spec = self._spec()
        c = self.core
        c.decay = spec["decay"]
        c.pitch_drop_cents = spec["drop"]
        c.bend_time_sec = self.BEND_SEC
        c.click_level = self.CLICK_LEVEL
        c.click_tone_hz = self.CLICK_HZ
        c.noise_mix = self.NOISE_MIX
        c.hpf_hz = spec["hpf"]

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        self.core.frequency = self._freq(self._spec())
        a = self.accent / 10.0
        self._render(gate, v, (1.0 - a) + a * (v**1.85))

    def _graph_params(self):
        v = self._gvel()
        spec = self._spec()
        self._bt.apply(
            frequency=self._freq(spec),
            decay_sec=spec["decay"],
            drop_cents=spec["drop"],
            bend_time_sec=self.BEND_SEC,
            click_level=self.CLICK_LEVEL,
            click_tone_hz=self.CLICK_HZ,
            noise_mix=self.NOISE_MIX,
            gain=self._gain(v),
            velocity=v,
        )


class Rhythm808Tom(_TunedBT):
    NAME = "Rhythm808Tom"
    DISPLAY_NAME = "Rhythm808 Tom"
    SPECS = TOM_SPECS
    GAIN = 7.95
    NOISE_MIX = 0.08
    GRAPH_KW = (("noise", True),)
