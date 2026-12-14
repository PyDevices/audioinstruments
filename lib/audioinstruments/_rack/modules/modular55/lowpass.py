# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Modular55 low-pass filter, inspired by the Moog 904A: a 24 dB/oct transistor ladder with regeneration and three ranges."""

from ...core.jack import SignalType
from ...core.module import Module
from ...core.signal import add, copy_into
from ...dsp.ladder import PRESETS, LadderCore

RANGE_HZ = (250.0, 1000.0, 4000.0)


class Modular55LowPass(Module):
    NAME = "Modular55LowPass"
    DISPLAY_NAME = "Modular55 Low Pass Filter"
    HP = 8

    MACRO_LABELS = ("fixed_cv", "regen", "range", "drive")

    def _build(self):
        self.ladder_core = LadderCore(self.sample_rate, "transistor")
        self.audio_in = self.add_input("audio_in", "Audio In", SignalType.AUDIO)
        self.cv1_in = self.add_input("cv1_in", "Control 1 (1V/Oct)", SignalType.CV)
        self.cv2_in = self.add_input("cv2_in", "Control 2", SignalType.CV)
        self.cv3_in = self.add_input("cv3_in", "Control 3", SignalType.CV)
        self.audio_out = self.add_output("audio_out", "Audio Out", SignalType.AUDIO)
        self.add_param(
            "fixed_cv", "Fixed Control Voltage (octaves)", default=0.0, min_val=-4.0, max_val=4.0
        )
        self.add_param("regen", "Regeneration", default=0.0, min_val=0.0, max_val=1.0)
        self.add_param(
            "range", "Range (0=Low, 1=Mid, 2=High)", default=1.0, min_val=0.0, max_val=2.0
        )
        self.add_param("drive", "Input Drive", default=1.0, min_val=0.2, max_val=3.0)
        self.add_scratch("_cv")

    def reset(self):
        self.ladder_core.reset()

    def process(self, block_size):
        p = self.params
        cv = self._cv
        copy_into(cv, self.cv1_in.get_buffer())
        add(cv, self.cv2_in.get_buffer())
        add(cv, self.cv3_in.get_buffer())
        self.ladder_core.render(
            block_size,
            self.audio_in.get_buffer(),
            self.audio_out.buffer,
            cutoff_hz=RANGE_HZ[int(p["range"]) % 3] * (2.0 ** p["fixed_cv"]),
            cutoff_cv=cv,
            resonance=p["regen"],
            drive=p["drive"],
        )

    # -- as graph nodes ----------------------------------------------------------------

    def fragment(self, f):
        """The ladder as a ``LADDER`` node, set as the core sets its `audiotone.Ladder` node: the
        drive doubled into the loop and the output halved on the way back."""
        import audiograph as ag

        self._ag = ag
        self._fragment = f
        cvs = [f.input(j) for j in (self.cv1_in, self.cv2_in, self.cv3_in)]
        fed = [b for b in cvs if b is not None]
        if len(fed) > 1:
            cv = f.buffer()
            f.add(ag.MIX, cvs, cv)
        else:
            cv = fed[0] if fed else None
        b_lad = f.buffer()
        self._n_ladder = f.add(ag.LADDER, (f.input(self.audio_in), cv), b_lad)
        f.set(self._n_ladder, ag.LADDER_POLES, 4.0)
        f.set(self._n_ladder, ag.LADDER_PASSBAND_COMP, 0.0)
        f.set(self._n_ladder, ag.LADDER_CUTOFF_OCTAVES, 20.0)
        self._n_out = f.add(ag.MIX, (b_lad,), f.output(self.audio_out))
        f.set(self._n_out, 0, 0.5)
        f.bind(("fixed_cv", "regen", "range", "drive"), self._graph_ladder)
        f.on_reset(lambda: f.reset(self._n_ladder))

    def _graph_ladder(self):
        p = self.params
        f = self._fragment
        ag = self._ag
        k_scale, min_hz = PRESETS["transistor"][:2]
        fc = RANGE_HZ[int(p["range"]) % 3] * (2.0 ** p["fixed_cv"])
        fc = max(min_hz, min(fc, self.sample_rate * 0.45))
        f.set(self._n_ladder, ag.LADDER_CUTOFF_HZ, fc)
        f.set(self._n_ladder, ag.LADDER_RESONANCE, p["regen"] * k_scale)
        f.set(self._n_ladder, ag.LADDER_DRIVE, p["drive"] * 2.0)
