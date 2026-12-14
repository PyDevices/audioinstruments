# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Bridged-T drum voice module for Rhythm78, inspired by the Roland CR-78."""

from ...core.signal import DEFAULT_BLOCK_SIZE, DEFAULT_SAMPLE_RATE, scale
from ...dsp.drums import BridgedTDrumCore
from .._drums_graph import BridgedTGraph, SpecDrumVoice

DRUM_SPECS = {
    "bd": {
        "freq": 58.0,
        "decay": 0.25,
        "drop": 80.0,
        "bend_time": 0.025,
        "click": 0.06,
        "click_tone": 900.0,
        "hpf": 30.0,
        "gain": 18,
    },
    "rs": {
        "freq": 500.0,
        "decay": 0.020,
        "drop": 0.0,
        "bend_time": 0.020,
        "click": 0.25,
        "click_tone": 2500.0,
        "hpf": 350.0,
        "gain": 4.435,
    },
    "cl": {
        "freq": 2200.0,
        "decay": 0.025,
        "drop": 0.0,
        "bend_time": 0.020,
        "click": 0.12,
        "click_tone": 3500.0,
        "hpf": 200.0,
        "gain": 5.6,
    },
    "hb": {
        "freq": 400.0,
        "decay": 0.13,
        "drop": -100.0,
        "bend_time": 0.015,
        "click": 0.15,
        "click_tone": 2000.0,
        "hpf": 80.0,
        "gain": 6.95,
    },
    "lb": {
        "freq": 300.0,
        "decay": 0.15,
        "drop": -100.0,
        "bend_time": 0.015,
        "click": 0.15,
        "click_tone": 1800.0,
        "hpf": 60.0,
        "gain": 7.55,
    },
    "lc": {
        "freq": 200.0,
        "decay": 0.18,
        "drop": -100.0,
        "bend_time": 0.015,
        "click": 0.15,
        "click_tone": 1500.0,
        "hpf": 50.0,
        "gain": 7.85,
    },
}


class Rhythm78Drum(SpecDrumVoice):
    """Bridged-T drum voice for Rhythm78 bass drum, rim shot, claves, bongos, and conga."""

    NAME = "Rhythm78Drum"
    DISPLAY_NAME = "Rhythm78 Drum"
    DEFAULT_WHICH = "bd"
    SPECS = DRUM_SPECS
    CORE_CLS = BridgedTDrumCore
    GRAPH_CLS = BridgedTGraph
    GRAPH_ATTR = "_bt"
    GRAPH_SR = True

    def __init__(
        self, name, which="bd", sample_rate=DEFAULT_SAMPLE_RATE, block_size=DEFAULT_BLOCK_SIZE
    ):
        super().__init__(name, which, sample_rate, block_size)

    def set_which(self, which):
        self.which = which
        self._init_core()

    def _init_core(self):
        spec = self._spec()
        c = self.core
        c.frequency = spec["freq"]
        c.decay = spec["decay"]
        c.pitch_drop_cents = spec["drop"]
        c.bend_time_sec = spec["bend_time"]
        c.click_level = spec["click"]
        c.click_tone_hz = spec["click_tone"]
        c.noise_mix = 0.0
        c.hpf_hz = spec["hpf"]

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        out = self.audio_out.buffer
        self.core.render(gate, out, velocity=v)
        scale(out, self._gain(v, self._spec()["gain"]))

    def _graph_params(self):
        v = self._gvel()
        spec = self._spec()
        self._bt.apply(
            frequency=spec["freq"],
            decay_sec=spec["decay"],
            drop_cents=spec["drop"],
            bend_time_sec=spec["bend_time"],
            click_level=spec["click"],
            click_tone_hz=spec["click_tone"],
            gain=self._gain(v, spec["gain"]),
            velocity=v,
        )
