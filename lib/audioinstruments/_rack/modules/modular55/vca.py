# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Modular55 VCA, inspired by the Moog 902: differential inputs and outputs, linear or exponential, fixed CV bias."""

from ...core.graph import UNIT
from ...core.jack import SignalType
from ...core.module import Module
from ...core.signal import add, copy_into, sub
from ...dsp.amplifier import AmplifierCore


class Modular55VCA(Module):
    NAME = "Modular55VCA"
    DISPLAY_NAME = "Modular55 VCA"
    HP = 8

    MACRO_LABELS = ("fixed_cv", "mode")

    def _build(self):
        self.vca_core = AmplifierCore(self.block_size)
        self.audio_in_pos = self.add_input("audio_in_pos", "Audio In (+)", SignalType.AUDIO)
        self.audio_in_neg = self.add_input("audio_in_neg", "Audio In (-)", SignalType.AUDIO)
        self.cv1_in = self.add_input("cv1_in", "Control 1", SignalType.CV)
        self.cv2_in = self.add_input("cv2_in", "Control 2", SignalType.CV)
        self.cv3_in = self.add_input("cv3_in", "Control 3", SignalType.CV)
        self.audio_out_pos = self.add_output("audio_out_pos", "Audio Out (+)", SignalType.AUDIO)
        self.audio_out_neg = self.add_output("audio_out_neg", "Audio Out (-)", SignalType.AUDIO)
        self.add_param("fixed_cv", "Fixed Control Voltage", default=0.0, min_val=-2.0, max_val=2.0)
        self.add_param("mode", "Response (0=Lin, 1=Exp)", default=1.0, min_val=0.0, max_val=1.0)
        self.add_scratch("_audio")
        self.add_scratch("_cv")

    def set_block_size(self, block_size):
        super().set_block_size(block_size)
        self.vca_core.set_block_size(block_size)

    def process(self, block_size):
        p = self.params
        audio = self._audio
        copy_into(audio, self.audio_in_pos.get_buffer())
        sub(audio, self.audio_in_neg.get_buffer())
        cv = self._cv
        copy_into(cv, self.cv1_in.get_buffer())
        add(cv, self.cv2_in.get_buffer())
        add(cv, self.cv3_in.get_buffer())
        cv += max(0.0, p["fixed_cv"])
        self.vca_core.render(audio, self.audio_out_pos.buffer, cv, exponential=p["mode"] >= 0.5)
        neg = self.audio_out_neg.buffer
        neg[:] = 0.0
        neg -= self.audio_out_pos.buffer

    # -- as graph nodes ----------------------------------------------------------------

    def fragment(self, f):
        """The difference of the inputs through a ``VCA`` node, its control the sum of the
        three CVs and the fixed bias; the negative output is the positive one negated."""
        import audiograph as ag

        if not hasattr(ag, "VCA_CURVE"):
            return False
        self._ag = ag
        self._fragment = f
        pos = f.input(self.audio_in_pos)
        neg = f.input(self.audio_in_neg)
        if neg is not None:
            audio = f.buffer()
            node = f.add(ag.MIX, (pos, neg), audio)
            f.set(node, 0, 1.0)
            f.set(node, 1, -1.0)
        else:
            audio = pos
        cv = f.buffer()
        self._n_cv = f.add(
            ag.MIX, (f.input(self.cv1_in), f.input(self.cv2_in), f.input(self.cv3_in)), cv
        )
        out = f.output(self.audio_out_pos) if self.audio_out_pos.cables else f.buffer()
        self._n_vca = f.add(ag.VCA, (audio, cv, None), out)
        f.set(self._n_vca, ag.VCA_SELECT, 0.0)
        f.set(self._n_vca, ag.VCA_GAIN, 1.0)
        if self.audio_out_neg.cables:
            node = f.add(ag.MIX, (out,), f.output(self.audio_out_neg))
            f.set(node, 0, -1.0)
        f.bind(("fixed_cv", "mode"), self._graph_vca)

    def _graph_vca(self):
        p = self.params
        f = self._fragment
        ag = self._ag
        f.set(self._n_cv, ag.MIX_OFFSET, max(0.0, p["fixed_cv"]) * UNIT)
        curve = ag.VCA_EXPONENTIAL if p["mode"] >= 0.5 else ag.VCA_LINEAR
        f.set(self._n_vca, ag.VCA_CURVE, curve)
