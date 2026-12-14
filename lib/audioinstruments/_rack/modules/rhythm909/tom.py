# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Tom module for Rhythm909, inspired by the TR-909 low, mid, and high toms."""

from ...dsp.drums import SweptOscillatorDrumCore
from .._drums_graph import SpecDrumVoice, SweptOscGraph

TOM_SPECS = {
    "low": {"freq_range": (80.0, 120.0), "decay_base": 0.35},
    "mid": {"freq_range": (120.0, 180.0), "decay_base": 0.28},
    "high": {"freq_range": (160.0, 240.0), "decay_base": 0.24},
}


class Rhythm909Tom(SpecDrumVoice):
    NAME = "Rhythm909Tom"
    DISPLAY_NAME = "Rhythm909 Tom"
    SPECS = TOM_SPECS
    PARAMS = (("level", 7.0), ("tune", 5.0), ("decay", 5.0), ("accent", 5.0))
    GAIN = 2.095
    CORE_CLS = SweptOscillatorDrumCore
    GRAPH_CLS = SweptOscGraph
    GRAPH_ATTR = "_so"
    GRAPH_SR = True
    GRAPH_KW = (("noise", True), ("noise_filter_mode", "HP"))
    PRIME = True

    def set_which(self, which):
        self.which = which
        spec = TOM_SPECS[which]
        self.decay_base = spec["decay_base"]
        lo, hi = spec["freq_range"]
        self.core.frequency = lo + max(0.0, min(1.0, self.tune / 10.0)) * (hi - lo)

    def _init_core(self):
        spec = self._spec()
        self.decay_base = spec["decay_base"]
        lo, hi = spec["freq_range"]
        c = self.core
        c.frequency = (lo + hi) * 0.5
        c.pitch_drop_cents = 2800.0
        c.sweep_time_sec = 0.035
        c.decay = self.decay_base
        c.click_level = 0.20
        c.click_tone_hz = 2500.0
        c.noise_mix = 0.08
        c.noise_decay_sec = 0.08
        c.shape = 1.0

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        lo, hi = self._spec()["freq_range"]
        self.core.frequency = lo + (self.tune / 10.0) * (hi - lo)
        self.core.decay = 0.150 + (self.decay / 10.0) * 0.650
        a = self.accent / 10.0
        self._render(gate, v, (1.0 - a) + a * (v**1.85))

    def _init_graph(self, f, g):
        import audiotone

        g.set_noise_filter(audiotone.HIGH_PASS, 2000.0, 1.0)

    def _graph_params(self):
        v = self._gvel()
        lo, hi = self._spec()["freq_range"]
        self._so.apply(
            frequency=lo + (self.tune / 10.0) * (hi - lo),
            decay_sec=0.150 + (self.decay / 10.0) * 0.650,
            drop_cents=2800.0,
            bend_time_sec=0.035,
            click_level=0.20,
            click_tone_hz=2500.0,
            gain=self._gain(v),
            velocity=v,
            noise_mix=0.08,
            noise_decay_sec=0.08,
            noise_cutoff_hz=2000.0,
            accent=0.5,
        )
