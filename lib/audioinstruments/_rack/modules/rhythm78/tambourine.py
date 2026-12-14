# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Tambourine voice module for Rhythm78, inspired by the Roland CR-78."""

from ...dsp.drums import JingleCore
from .._drums_graph import BurstNoiseGraph, GraphDrum


class Rhythm78Tambourine(GraphDrum):
    """Tambourine jingle circuit: ringing narrow band-passed noise shaken by burst spikes."""

    NAME = "Rhythm78Tambourine"
    DISPLAY_NAME = "Rhythm78 Tambourine"
    GAIN = 1.385
    CORE_CLS = JingleCore
    GRAPH_CLS = BurstNoiseGraph
    TABLE = ((0.0, 0.8), (0.016, 0.8), (0.032, 0.8), (0.048, 1.0))
    GRAPH_KW = (
        ("table", TABLE),
        ("burst_sec", 0.005),
        ("tail_sec", 0.220 / 4.60517),
        ("filters", ((5500.0, 5.0), (9200.0, 6.0))),
        ("scale", 2.4),
    )
