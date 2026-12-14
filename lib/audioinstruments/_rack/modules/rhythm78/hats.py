# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Hi-hat and cymbal voice modules for Rhythm78, inspired by the Roland CR-78."""

from ...core.signal import scale
from ...dsp.blocks import EdgeDetector
from ...dsp.drums import NoiseHatCore
from .._drums_graph import GraphDrum, NoiseHatGraph


class Rhythm78HiHat(GraphDrum):
    """Noise hi-hat voice: closed (keys 42, 44) and open (key 46) sharing one circuit."""

    NAME = "Rhythm78HiHat"
    DISPLAY_NAME = "Rhythm78 Hi-Hat"
    GAIN = 1.25
    CORE_CLS = NoiseHatCore
    GRAPH_CLS = NoiseHatGraph
    GRAPH_KW = (("bp_hz", 7500.0), ("bp_q", 4.0), ("hp_hz", 6500.0))

    def _init_core(self):
        self.edges = EdgeDetector(self.block_size)
        self.core.set_params(decay_sec=0.040, bp_hz=7500.0, bp_q=4.0, hp_hz=6500.0)

    def set_block_size(self, block_size):
        self.edges = EdgeDetector(block_size)
        super().set_block_size(block_size)

    def reset(self):
        self.edges.high = False
        super().reset()

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        pitch = self.pitch_in.get_buffer()
        if gate is not None and self.edges.scan(gate)[0] >= 0:
            cv = float(pitch[0]) if pitch is not None else -0.15
            if int(round(cv * 120.0 + 60.0)) == 46:
                decay_sec = 0.320
                bp_hz = 8200.0
            elif int(round(v * 127.0)) >= 120:
                decay_sec = 0.090
                bp_hz = 7900.0
            else:
                decay_sec = 0.040
                bp_hz = 7500.0
            self.core.set_params(decay_sec=decay_sec, bp_hz=bp_hz, hp_hz=6500.0)
        out = self.audio_out.buffer
        self.core.render(gate, out, velocity=v)
        scale(out, self._gain(v))

    def _init_graph(self, f, g):
        self._cv = -0.15

    def _watch_graph(self, f):
        f.watch(self.pitch_in, self._graph_pitch)

    def _graph_pitch(self, value):
        self._cv = value
        self._graph_params()

    def _graph_params(self):
        v = self._gvel()
        if int(round(self._cv * 120.0 + 60.0)) == 46:
            decay_sec = 0.320
            bp_hz = 8200.0
        elif int(round(v * 127.0)) >= 120:
            decay_sec = 0.090
            bp_hz = 7900.0
        else:
            decay_sec = 0.040
            bp_hz = 7500.0
        self._g.apply(
            decay_sec=decay_sec,
            bp_hz=bp_hz,
            gain=self._gain(v),
            velocity=v,
        )


class Rhythm78Cymbal(GraphDrum):
    """Noise cymbal voice: lower voiced and longer decay (1.2 s)."""

    NAME = "Rhythm78Cymbal"
    DISPLAY_NAME = "Rhythm78 Cymbal"
    GAIN = 1.25
    CORE_CLS = NoiseHatCore
    GRAPH_CLS = NoiseHatGraph
    GRAPH_KW = (("bp_hz", 5200.0), ("bp_q", 3.5), ("hp_hz", 4000.0))

    def _init_core(self):
        self.core.set_params(decay_sec=1.200, bp_hz=5200.0, bp_q=3.5, hp_hz=4000.0)

    def _graph_params(self):
        v = self._gvel()
        self._g.apply(
            decay_sec=1.2,
            bp_hz=5200.0,
            gain=self._gain(v),
            velocity=v,
        )
