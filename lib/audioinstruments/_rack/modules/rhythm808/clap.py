# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Hand clap module for Rhythm808, inspired by the TR-808 hand clap."""

from ...dsp.drums import HandClapCore
from .._drums_graph import GraphDrum, HandClapGraph


class Rhythm808Clap(GraphDrum):
    NAME = "Rhythm808Clap"
    DISPLAY_NAME = "Rhythm808 Hand Clap"
    GAIN = 3.76
    CORE_CLS = HandClapCore
    GRAPH_CLS = HandClapGraph
    GRAPH_ATTR = "_clap"
