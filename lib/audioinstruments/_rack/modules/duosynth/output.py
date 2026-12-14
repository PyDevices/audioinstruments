# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""DuoSynth output section: a DC block after the voice.

A 6 dB per octave high-pass at 10 Hz on left and right takes out DC: sync,
ring mod and filter FM leave a slowly moving offset. The high-pass is the
source less a one-pole low-pass from an AllPass node in a NodeBridge, with
no added latency.
"""

from .._stereo_dc import DC_HZ, StereoDCOutput  # noqa: F401


class DuoSynthOutput(StereoDCOutput):
    NAME = "DuoSynthOutput"
    DISPLAY_NAME = "DuoSynth Output"
