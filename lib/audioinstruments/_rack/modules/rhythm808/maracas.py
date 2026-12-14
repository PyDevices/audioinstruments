# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Maracas module for Rhythm808, inspired by the TR-808 maracas."""

from ...dsp.drums import MaracasCore
from .._drums_graph import GraphDrum, MaracasGraph


class Rhythm808Maracas(GraphDrum):
    NAME = "Rhythm808Maracas"
    DISPLAY_NAME = "Rhythm808 Maracas"
    GAIN = 0.75
    CORE_CLS = MaracasCore
    GRAPH_CLS = MaracasGraph
    GRAPH_ATTR = "_ma"
