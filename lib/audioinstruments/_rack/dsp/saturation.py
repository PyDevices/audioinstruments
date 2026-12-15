# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Drive a signal through the graph's soft clipper and high shelf."""

from ..core.bridge import GraphBridge


class Overdrive(GraphBridge):
    def __init__(self, sample_rate, block_size):
        super().__init__("OVERDRIVE", sample_rate, block_size)

    def render(self, src, dst, drive, tone, level):
        self.set(self.ag.OVERDRIVE_DRIVE, drive)
        self.set(self.ag.OVERDRIVE_TONE, tone)
        self.set(self.ag.OVERDRIVE_LEVEL, level)
        self.process(src, dst)
