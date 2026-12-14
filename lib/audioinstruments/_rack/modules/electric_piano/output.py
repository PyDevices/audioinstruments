# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""ElectricPiano output section, inspired by the Fender Rhodes Suitcase 73 preamp.

Everything after the voices are mixed:
1. Preamp tone: active shelving filters (low shelf at 200 Hz, high shelf at
   3 kHz, ±12 dB span) implemented with audiodsp's ``audiobiquad.Biquad`` in
   a ``NodeBridge``, after a high-pass at 15 Hz that keeps the pickups'
   offset (which follows each note's envelope) out of the output.
2. Master volume control.
3. Stereo vibrato: an equal-power auto-pan (``TremoloCore``) sweeping between
   the left and right channels at 1.5 Hz to 9 Hz, with zero latency.
"""

from .._piano_output import BASS_HZ as BASS_HZ
from .._piano_output import DC_HZ as DC_HZ
from .._piano_output import TREBLE_HZ as TREBLE_HZ
from .._piano_output import VIBRATO_HZ_SPAN as VIBRATO_HZ_SPAN
from .._piano_output import PianoOutput


class ElectricPianoOutput(PianoOutput):
    """Output stage for ElectricPiano: preamp tone and stereo vibrato."""

    NAME = "ElectricPianoOutput"
    DISPLAY_NAME = "Electric Piano Output"

    def _add_tone_controls(self):
        self.add_param("bass", "Bass Shelf", default=5.0, min_val=0.0, max_val=10.0)
        self.add_param("treble", "Treble Shelf", default=5.0, min_val=0.0, max_val=10.0)

    def _bind_tone(self, f):
        f.bind(("bass",), self._graph_bass)
        f.bind(("treble",), self._graph_treble)

    def _graph_bass(self):
        bass_db = (self.params["bass"] - 5.0) * 2.4
        self._fragment.set(self._n_bass, self._ag.BIQUAD_GAIN_DB, bass_db)

    def _graph_treble(self):
        treble_db = (self.params["treble"] - 5.0) * 2.4
        self._fragment.set(self._n_treble, self._ag.BIQUAD_GAIN_DB, treble_db)
