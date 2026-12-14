# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Hand clap module for Rhythm909, inspired by the TR-909 hand clap."""

import math

from ...dsp.drums import HandClapCore
from .._drums_graph import GraphDrum, HandClapGraph


class Rhythm909Clap(GraphDrum):
    NAME = "Rhythm909Clap"
    DISPLAY_NAME = "Rhythm909 Hand Clap"
    GAIN = 3.48
    CORE_CLS = HandClapCore
    REINIT_CORE = "all"
    GRAPH_CLS = HandClapGraph
    GRAPH_ATTR = "_clap"
    GRAPH_KW = (("tail_sec", 0.090), ("filter_hz", 1350.0))

    def _init_core(self):
        self.core.filter.set(1350.0)
        self.core._decay_tail = math.exp(-1.0 / (float(self.sample_rate) * 0.090))
