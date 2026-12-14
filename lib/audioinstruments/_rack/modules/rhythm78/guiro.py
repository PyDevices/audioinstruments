# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Guiro voice module for Rhythm78, inspired by the Roland CR-78."""

from ...core.signal import DEFAULT_BLOCK_SIZE, DEFAULT_SAMPLE_RATE
from ...dsp.drums import GuiroCore
from .._drums_graph import BurstNoiseGraph, SpecDrumVoice


class Rhythm78Guiro(SpecDrumVoice):
    """Guiro scraped click voice module: short (6 clicks, 80 ms) or long (12 clicks, 250 ms)."""

    NAME = "Rhythm78Guiro"
    DISPLAY_NAME = "Rhythm78 Guiro"
    DEFAULT_WHICH = "short"
    GAIN = 3.14

    def __init__(
        self, name, which="short", sample_rate=DEFAULT_SAMPLE_RATE, block_size=DEFAULT_BLOCK_SIZE
    ):
        super().__init__(name, which, sample_rate, block_size)

    def set_which(self, which):
        self.which = which
        self.core.set_mode(which)

    def _build(self):
        self._add_io()
        self.core = GuiroCore(
            mode=getattr(self, "which", "short"),
            sample_rate=self.sample_rate,
            block_size=self.block_size,
        )

    def _make_graph(self, f, gate, out):
        long = self.which == "long"
        count = 12 if long else 6
        interval = (0.250 if long else 0.080) / (count - 1)
        table = tuple((k * interval, 0.6 + 0.4 * k / (count - 1)) for k in range(count))
        return BurstNoiseGraph(
            f,
            gate,
            out,
            table=table,
            burst_sec=0.0040 if long else 0.0035,
            tail_sec=0.0100 if long else 0.0080,
            filters=((2500.0, 2.5),),
            scale=3.0,
        )
