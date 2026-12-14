# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Closed and open hi-hat modules for Rhythm606, inspired by the TR-606."""

from .._drums_graph import HatVoice


class _Hat606(HatVoice):
    PARAMS = (("level", 7.0), ("accent", 5.0), ("tune", 5.0), ("decay", 5.0))
    HAT_FILTERS = (8000.0, 7800.0)

    def _decay_sec(self):
        return self.DECAY_INIT * (2.0 ** ((self.decay - 5.0) / 5.0))


class Rhythm606ClosedHat(_Hat606):
    NAME = "Rhythm606ClosedHat"
    DISPLAY_NAME = "Rhythm606 Closed Hat"
    DECAY_INIT = 0.038
    GAIN = 1.98


class Rhythm606OpenHat(_Hat606):
    NAME = "Rhythm606OpenHat"
    DISPLAY_NAME = "Rhythm606 Open Hat"
    DECAY_INIT = 0.25
    GAIN = 2.49
