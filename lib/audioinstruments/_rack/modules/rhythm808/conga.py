# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Conga module for Rhythm808, inspired by the TR-808 low, mid, and high congas."""

from .tom import _TunedBT

CONGA_SPECS = {
    "low": {"freq_range": (165.0, 220.0), "decay": 0.22, "drop": 15.0, "hpf": 50.0},
    "mid": {"freq_range": (250.0, 310.0), "decay": 0.18, "drop": 10.0, "hpf": 60.0},
    "high": {"freq_range": (370.0, 455.0), "decay": 0.16, "drop": 8.0, "hpf": 80.0},
}


class Rhythm808Conga(_TunedBT):
    NAME = "Rhythm808Conga"
    DISPLAY_NAME = "Rhythm808 Conga"
    SPECS = CONGA_SPECS
    GAIN = 5.95
    BEND_SEC = 0.020
    CLICK_LEVEL = 0.2
    CLICK_HZ = 2500.0
