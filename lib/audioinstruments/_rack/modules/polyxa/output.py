# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""PolyXa output section: a DC block after the voices.

A 6 dB per octave high-pass at 10 Hz on left and right takes out DC: sync and
the filter cross-mod leave a slowly moving offset, and the original's output is
AC-coupled. The high-pass is the source less a one-pole low-pass from an
AllPass node in a NodeBridge, with no added latency.
"""

from .._stereo_dc import DC_HZ, StereoDCOutput  # noqa: F401


class PolyXaOutput(StereoDCOutput):
    NAME = "PolyXaOutput"
    DISPLAY_NAME = "PolyXa Output"
