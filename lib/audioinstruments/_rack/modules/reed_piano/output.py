# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""ReedPiano output section, inspired by the Hohner Pianet preamp and built-in pan.

Everything after the voices are mixed:
1. Preamp tone control using shelving filters (low shelf at 200 Hz, high
   shelf at 3 kHz moved in opposite directions, ±12 dB span) implemented
   with audiodsp's ``audiobiquad.Biquad`` in a ``NodeBridge``, preceded by
   a DC-blocking high-pass at 15 Hz that prevents pickup offsets from
   entering the output.
2. Master volume control.
3. Stereo vibrato auto-pan: an equal-power stereo auto-pan (``TremoloCore``
   in ``pan`` mode) sweeping between left and right channels at 1.5 Hz to
   9 Hz, with zero latency.
"""

from .._piano_output import BASS_HZ as BASS_HZ
from .._piano_output import DC_HZ as DC_HZ
from .._piano_output import TREBLE_HZ as TREBLE_HZ
from .._piano_output import VIBRATO_HZ_SPAN as VIBRATO_HZ_SPAN
from .._piano_output import PianoOutput


class ReedPianoOutput(PianoOutput):
    """Output stage for ReedPiano: preamp tone and stereo auto-pan."""

    NAME = "ReedPianoOutput"
    DISPLAY_NAME = "Reed Piano Output"
    _tilt_tone = True

    def _add_tone_controls(self):
        self.add_param("tone", "Tilt Tone", default=5.0, min_val=0.0, max_val=10.0)

    def _bind_tone(self, f):
        f.bind(("tone",), self._graph_tone)

    def _graph_tone(self):
        p = self.params
        bass_db = -(p["tone"] - 5.0) * 2.4
        treble_db = (p["tone"] - 5.0) * 2.4
        self._fragment.set(self._n_bass, self._ag.BIQUAD_GAIN_DB, bass_db)
        self._fragment.set(self._n_treble, self._ag.BIQUAD_GAIN_DB, treble_db)
