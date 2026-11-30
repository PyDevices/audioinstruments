# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""The MIDI-to-CV module in a compiled rack: its cabled jacks become controls.

Each block a control holds the value ``process()`` leaves at the end of the
block. The glide moves a block at a time, and a pulse is a level for the
blocks it covers. These tests step the module on the rack and in a compiled
rack side by side and compare.
"""

import audioinstruments._rack.adapter as adapter
import pytest
from audioinstruments._rack import MidiCVModule, Modular55VCA, Rack
from audioinstruments._rack.core.graph import compile_rack

pytestmark = pytest.mark.skipif(
    not adapter.graph_available(), reason="the compiled form needs audiograph"
)

BLOCK = 64
JACKS = ("pitch", "note", "gate", "vel", "bend", "mod", "pedal", "legato", "press", "expr")


def rig(jacks=JACKS):
    """A MIDI module with the named outputs cabled into VCA inputs, so the graph reads them."""
    rack = Rack(sample_rate=48000, block_size=BLOCK)
    midi = rack.add_module(MidiCVModule("midi"))
    for i, name in enumerate(jacks):
        vca = rack.add_module(Modular55VCA("vca%d" % i))
        rack.connect(getattr(midi, name + "_out"), vca.cv1_in)
    return rack, midi


def script(midi, b):
    if b == 2:
        midi.note_on(60, 100)
    elif b == 5:
        midi.note_on(67, 50)
        midi.pitch_bend(0.5)
        midi.control_change(1, 64)
        midi.control_change(64, 127)
    elif b == 9:
        midi.note_off(67)
        midi.channel_pressure(90)
    elif b == 12:
        midi.note_off(60)
        midi.control_change(11, 30)
    elif b == 15:
        midi.control_change(64, 0)


def test_controls_hold_what_process_leaves():
    rack, midi = rig()
    ref = MidiCVModule("ref")
    compiled = compile_rack(rack)
    assert compiled.rack_side == []
    raw = bytearray(BLOCK * 4)
    for b in range(20):
        script(midi, b)
        script(ref, b)
        compiled.step(raw, 0)
        ref.process(BLOCK)
        for name in JACKS:
            jack = getattr(midi, name + "_out")
            want = float(getattr(ref, name + "_out").buffer[-1])
            assert compiled.controls[jack].value == pytest.approx(want, abs=1e-6), (b, name)


def test_the_glide_moves_a_block_at_a_time():
    rack, midi = rig(("pitch",))
    ref = MidiCVModule("ref")
    for m in (midi, ref):
        m.set_param("glide", 0.2)
        m.note_on(48, 100)
    compiled = compile_rack(rack)
    raw = bytearray(BLOCK * 4)
    compiled.step(raw, 0)
    ref.process(BLOCK)
    midi.note_on(60, 100)
    ref.note_on(60, 100)
    seen = []
    for _ in range(30):
        compiled.step(raw, 0)
        ref.process(BLOCK)
        got = compiled.controls[midi.pitch_out].value
        assert got == pytest.approx(float(ref.pitch_out.buffer[-1]), abs=1e-4)
        seen.append(got)
    assert seen[0] < seen[-1] < 0.0  # on its way up to C4 (0.0), not there yet


def test_a_pulse_is_a_level_for_the_blocks_it_covers():
    rack, midi = rig(("trig", "clock"))
    compiled = compile_rack(rack)
    raw = bytearray(BLOCK * 4)
    midi.note_on(60, 100)  # trig: 2 ms, 96 frames
    midi.clock_pulse()
    levels = []
    for _ in range(3):
        compiled.step(raw, 0)
        levels.append(compiled.controls[midi.trig_out].value)
    assert levels == [1.0, 0.5, 0.0]


def test_an_uncabled_jack_costs_no_control():
    rack, midi = rig(("gate",))
    compiled = compile_rack(rack)
    assert midi.gate_out in compiled.controls
    assert midi.pitch_out not in compiled.controls
