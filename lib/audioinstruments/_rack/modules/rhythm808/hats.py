# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Closed and open hi-hat modules for Rhythm808, inspired by the TR-808."""

from .._drums_graph import HatVoice


class Rhythm808ClosedHat(HatVoice):
    NAME = "Rhythm808ClosedHat"
    DISPLAY_NAME = "Rhythm808 Closed Hat"
    DECAY_INIT = 0.055
    FIXED_DECAY = 0.055
    GAIN = 1.76


class Rhythm808OpenHat(HatVoice):
    NAME = "Rhythm808OpenHat"
    DISPLAY_NAME = "Rhythm808 Open Hat"
    PARAMS = (("level", 7.0), ("decay", 5.0), ("accent", 5.0))
    GAIN = 1.98

    def _decay_sec(self):
        return 0.10 * ((0.80 / 0.10) ** (self.decay / 10.0))
