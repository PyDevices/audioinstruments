# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""A Modular55 patch compiled to a graph sounds the rack's Modular55 patch.

The VCO, the low-pass, the envelope and the VCA have graph fragments, and the
MIDI-to-CV module gives its jacks as controls, so a patch of those compiles
whole and the audio pump can play it. These tests hold the compiled form to
the rack form on the same notes, and plant a fault to show the comparison sees
it. On the patches here the two match to 6 counts of the int16 output at worst: the
rest is the rack's float blocks against the graph's 16-bit wires.
"""

import audioinstruments._rack.adapter as adapter
import numpy as np
import pytest
from audioinstruments._rack import (
    MidiCVModule,
    Modular55Envelope,
    Modular55LowPass,
    Modular55VCA,
    Modular55VCO,
    Rack,
)
from audioinstruments._rack.core.graph import UNIT, compile_rack

pytestmark = pytest.mark.skipif(
    not adapter.graph_available(), reason="the compiled form needs audiograph"
)

BLOCK = 64
SCALE = 27000.0
#: The bound, in counts of the int16 output.
MATCH = 8.0
RMS = 2.0


def patch(vco1=None, vco2=None, lpf=None, env=None, vca=None, wave="saw_out", neg=True, cvs=1):
    """play_audio's movement 4, with knobs and cables to vary."""
    rack = Rack(sample_rate=48000, block_size=BLOCK)
    midi = rack.add_module(MidiCVModule("midi_cv"))
    m = {
        "vco1": rack.add_module(Modular55VCO("vco1")),
        "vco2": rack.add_module(Modular55VCO("vco2")),
        "lpf": rack.add_module(Modular55LowPass("lpf")),
        "env": rack.add_module(Modular55Envelope("env")),
        "vca": rack.add_module(Modular55VCA("vca")),
    }
    rack.connect(midi.pitch_out, m["vco1"].freq_cv1)
    rack.connect(midi.pitch_out, m["vco2"].freq_cv1)
    if cvs > 1:
        rack.connect(midi.mod_out, m["vco1"].freq_cv2)
    rack.connect(midi.gate_out, m["env"].trigger_in)
    rack.connect(getattr(m["vco1"], wave), m["lpf"].audio_in)
    rack.connect(m["lpf"].audio_out, m["vca"].audio_in_pos)
    if neg:
        rack.connect(m["vco2"].rect_out, m["vca"].audio_in_neg)
    rack.connect(m["env"].env_out, m["lpf"].cv1_in)
    rack.connect(m["env"].env_out, m["vca"].cv1_in)
    rack.connect(m["vca"].audio_out_pos, rack.master_left_in)
    rack.connect(m["vca"].audio_out_neg, rack.master_right_in)
    knobs = {
        "vco1": dict(range=1.0, fine=0.0),
        "vco2": dict(range=0.0, pw=0.40, fine=0.02),
        "lpf": dict(fixed_cv=-0.4, regen=0.65, drive=1.6),
        "env": dict(t1=0.006, t2=0.22, es=0.18, t3=0.15),
        "vca": dict(mode=1.0, fixed_cv=0.0),
    }
    for name, extra in (("vco1", vco1), ("vco2", vco2), ("lpf", lpf), ("env", env), ("vca", vca)):
        for k, v in dict(knobs[name], **(extra or {})).items():
            m[name].set_param(k, v)
    return rack, midi


def play(rack, midi, step):
    """Eight notes, one every 60 blocks, held for 40; ``step`` renders a block as int16 pairs."""
    out = []
    for b in range(8 * 60 + 120):
        k, t = divmod(b, 60)
        if k < 8 and t == 0:
            midi.control_change(1, 20 * k)
            midi.note_on(43 + 3 * k, 110)
        elif k < 8 and t == 40:
            midi.note_off(43 + 3 * k)
        out.append(step())
    return np.concatenate(out).astype(np.float64)


def rack_render(**kw):
    rack, midi = patch(**kw)

    def step():
        rack.step()
        pair = np.stack([rack.output_buffer_left, rack.output_buffer_right], axis=1) * SCALE
        return np.round(np.clip(pair, -SCALE, SCALE))

    return play(rack, midi, step)


def graph_render(**kw):
    rack, midi = patch(**kw)
    compiled = compile_rack(rack, scale=SCALE / UNIT)
    assert compiled.rack_side == []
    raw = bytearray(BLOCK * 4)

    def step():
        compiled.step(raw, 0)
        return np.frombuffer(bytes(raw), dtype=np.int16).reshape(-1, 2)

    return play(rack, midi, step)


def compare(**kw):
    a = rack_render(**kw)
    g = graph_render(**kw)
    d = np.abs(a - g)
    return float(d.max()), float(np.sqrt(np.mean(d**2))), float(np.sqrt(np.mean(a**2)))


CASES = [
    {},
    {"wave": "rect_out"},
    {"wave": "tri_out"},
    {"wave": "sine_out"},
    {"wave": "inv_saw_out"},
    {"neg": False},
    {"cvs": 2},
    {"vca": {"mode": 0.0, "fixed_cv": 0.25}},
    {"lpf": {"range": 2.0, "regen": 0.3, "drive": 1.0}},
    {"vco1": {"coarse": 1.0, "fine": 0.1}, "vco2": {"pw": 0.75}},
    {"env": {"t1": 0.05, "t2": 0.5, "es": 0.6, "t3": 0.3}},
]


def _ids(c):
    return ",".join("%s=%s" % kv for kv in c.items()) or "movement 4"


@pytest.mark.parametrize("kw", CASES, ids=_ids)
def test_the_compiled_patch_matches_the_rack(kw):
    top, rms, level = compare(**kw)
    assert level > 200.0
    assert top <= MATCH and rms <= RMS, (top, rms)


def test_a_planted_fault_is_seen(monkeypatch):
    # a ladder driven half as hard as the rack's
    real = Modular55LowPass._graph_ladder

    def half(self):
        real(self)
        import audiograph as ag

        self._fragment.set(self._n_ladder, ag.LADDER_DRIVE, self.params["drive"])

    monkeypatch.setattr(Modular55LowPass, "_graph_ladder", half)
    top, rms, _level = compare()
    assert top > MATCH or rms > RMS


def test_a_knob_moved_after_the_compile_reaches_the_graph():
    rack, midi = patch()
    compiled = compile_rack(rack, scale=SCALE / UNIT)
    raw = bytearray(BLOCK * 4)
    midi.note_on(48, 110)
    for _ in range(20):
        compiled.step(raw, 0)
    loud = np.abs(np.frombuffer(bytes(raw), dtype=np.int16)).max()
    rack.get_module("vca").set_param("mode", 0.0)  # linear: the same envelope, far louder
    rack.get_module("lpf").set_param("fixed_cv", 2.0)
    for _ in range(2):
        compiled.step(raw, 0)
    assert np.abs(np.frombuffer(bytes(raw), dtype=np.int16)).max() > 2 * loud


def test_the_midi_module_compiles_to_controls():
    rack, _midi = patch()
    compiled = compile_rack(rack, scale=SCALE / UNIT)
    assert compiled.rack_side == []
    compiled.attach()  # nothing in the patch runs in Python each block


def _rack_levels(rack):
    """What ``RackModel`` reads off the rack: each cabled output's peak and the master's."""

    def peak(buf):
        return float(np.max(np.abs(buf)))

    levels = {}
    for cable in rack.cables:
        if cable.is_connected:
            levels.setdefault(cable.source.qualified_name, peak(cable.source.buffer))
    return levels, [peak(rack.output_buffer_left), peak(rack.output_buffer_right)]


def test_the_meters_read_what_the_rack_reads():
    rack, midi = patch()
    graph_rack, graph_midi = patch()
    compiled = compile_rack(graph_rack, scale=SCALE / UNIT, meters=True)
    raw = bytearray(BLOCK * 4)
    for m in (midi, graph_midi):
        m.note_on(48, 110)
    seen = 0
    for b in range(120):
        if b == 80:
            midi.note_off(48)
            graph_midi.note_off(48)
        rack.step()
        compiled.step(raw, 0)
        want, want_master = _rack_levels(rack)
        got, got_master = compiled.levels()
        assert sorted(got) == sorted(want)
        for name, v in want.items():
            assert abs(got[name] - v) <= 0.01, (b, name, got[name], v)
        for g, w in zip(got_master, want_master):
            assert abs(g - w) <= 0.01, (b, got_master, want_master)
        seen = max(seen, got["vco1.saw_out"], got_master[0])
    assert seen > 0.1


def test_the_meters_read_a_pulled_graph():
    import audiocore

    rack, midi = patch()
    compiled = compile_rack(rack, scale=SCALE / UNIT, meters=True)
    graph = compiled.attach()
    compiled.control()
    audiocore.get_buffer(graph)
    levels, master = compiled.levels()
    assert levels["vco1.saw_out"] > 0.1  # the oscillator runs free
    assert levels["midi_cv.gate"] == 0.0 and max(master) < 0.005  # the VCA closed
    midi.note_on(48, 110)
    for _ in range(20):
        compiled.control()
        audiocore.get_buffer(graph)
    levels, master = compiled.levels()
    assert levels["vco1.saw_out"] > 0.1
    assert levels["midi_cv.gate"] == 1.0
    assert master[0] > 0.05
    # a patch change compiles a new graph, which meters too
    rack.disconnect(rack.get_module("vca").audio_in_neg)
    compiled = compiled.recompile()
    for _ in range(4):
        compiled.control()
        audiocore.get_buffer(compiled.graph)
    levels, master = compiled.levels()
    assert "vco2.rect_out" not in levels
    assert levels["vco1.saw_out"] > 0.1


def test_a_rack_compiled_without_meters_has_no_levels():
    rack, _midi = patch()
    compiled = compile_rack(rack, scale=SCALE / UNIT)
    with pytest.raises(RuntimeError):
        compiled.levels()
