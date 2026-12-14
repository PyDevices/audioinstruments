# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Cowbell module for Rhythm808, inspired by the TR-808 cowbell."""

from ...dsp.drums import CowbellCore
from .._drums_graph import CowbellGraph, GraphDrum


class Rhythm808Cowbell(GraphDrum):
    NAME = "Rhythm808Cowbell"
    DISPLAY_NAME = "Rhythm808 Cowbell"
    GAIN = 1.495
    CORE_CLS = CowbellCore
    GRAPH_CLS = CowbellGraph
    GRAPH_ATTR = "_cb"
    GRAPH_SR = True
