# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""A bass drum struck again while it rings sounds the same in the compiled and rack forms.

The rack's swept-oscillator and bridged-T drums add a new strike to the level still ringing and keep
the tone's phase, so a re-strike stacks on the hit before it. The compiled form
replaced the level and restarted the tone, which made the output jump at the strike
and then ring at a different level and phase. Its amp now carries the strike and its
tone restarts only from silence.
"""

import audioinstruments._rack.adapter as adapter
import numpy as np
import pytest
import test_graph_electronic_drums5 as electronic_drums5
import test_graph_rhythm808 as rhythm808
import test_graph_rhythm909 as rhythm909

pytestmark = pytest.mark.skipif(
    not adapter.graph_available(), reason="the compiled form needs audiograph"
)

KICK = 36
HOLD = 1500
#: Samples between the first strike and the second: a ringing kick at three tone phases.
GAPS = (3600, 5400, 7200)
#: The largest gap between the two forms, over the 2000 samples after the strike, as a
#: fraction of the first hit's peak. They were 0.6 to 1.7 apart before the fix.
RING_TOLERANCE = 0.03
#: How far the two forms' largest step at the strike may differ, as a fraction of peak.
STEP_TOLERANCE = 0.01
VOICES = (
    ("rhythm909", rhythm909),
    ("electronic_drums5", electronic_drums5),
    ("rhythm808", rhythm808),
)


def _restrike(voice, gap):
    """Rack and graph renders of a kick struck twice, ``gap`` samples apart, and where."""
    block = voice.BUFFER
    first = 2 * block
    second = first + gap
    events = [
        (first, 1, KICK, 100),
        (first + HOLD, 0, KICK, 0),
        (second, 1, KICK, 100),
        (second + HOLD, 0, KICK, 0),
    ]
    blocks = (second + 4000) // block + 1
    out = {
        engine: voice.render(engine, phrase=(events, blocks), quiet=True).astype(np.float64).mean(1)
        for engine in ("rack", "graph")
    }
    return out, first, second, block


@pytest.mark.parametrize("gap", GAPS)
@pytest.mark.parametrize("name,voice", VOICES, ids=[n for n, _ in VOICES])
def test_a_restruck_kick_rings_as_the_rack_does(name, voice, gap):
    out, first, second, block = _restrike(voice, gap)
    peak = np.abs(out["rack"][first : first + 4800]).max()
    ring = slice(second - 8, second + 2000)
    worst = np.abs(out["rack"][ring] - out["graph"][ring]).max() / peak
    assert worst < RING_TOLERANCE


@pytest.mark.parametrize("gap", GAPS)
@pytest.mark.parametrize("name,voice", VOICES, ids=[n for n, _ in VOICES])
def test_a_restruck_kick_steps_as_the_rack_does(name, voice, gap):
    out, first, second, block = _restrike(voice, gap)
    peak = np.abs(out["rack"][first : first + 4800]).max()
    at = slice(second - 8, second + block + 8)
    steps = {engine: np.abs(np.diff(out[engine][at])).max() / peak for engine in out}
    assert abs(steps["graph"] - steps["rack"]) < STEP_TOLERANCE
