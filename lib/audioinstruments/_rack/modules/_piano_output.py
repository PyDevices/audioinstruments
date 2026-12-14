# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Run the common preamp and stereo pan circuit for piano outputs."""

import audiobiquad

from ..core.bridge import NodeBridge, biquad_kwargs
from ..core.jack import SignalType
from ..core.module import Module
from ..core.signal import copy_into
from ..dsp.tremolo import TremoloCore

#: Preamp filter corner frequencies in Hz.
DC_HZ = 15.0
BASS_HZ = 200.0
TREBLE_HZ = 3000.0

#: Vibrato rate sweep range across 0..10 knob: 1.5 Hz to 9.0 Hz exponential.
VIBRATO_HZ_SPAN = (1.5, 9.0)

_FILTERS = (
    (audiobiquad.HIGH_PASS, DC_HZ, "dc_node"),
    (audiobiquad.LOW_SHELF, BASS_HZ, "bass_node"),
    (audiobiquad.HIGH_SHELF, TREBLE_HZ, "treble_node"),
)
_GRAPH_FILTERS = (
    (audiobiquad.HIGH_PASS, DC_HZ, "_n_dc"),
    (audiobiquad.LOW_SHELF, BASS_HZ, "_n_bass"),
    (audiobiquad.HIGH_SHELF, TREBLE_HZ, "_n_treble"),
)


class PianoOutput(Module):
    """A shared output stage with instrument-specific tone controls."""

    HP = 10
    LATENCY_FRAMES = 0
    _tilt_tone = False

    def _build(self):
        audio = SignalType.AUDIO
        self.left_in = self.add_input("left", "Left In", audio)
        self.right_in = self.add_input("right", "Right In", audio)
        self.left_out = self.add_output("left", "Left Out", audio)
        self.right_out = self.add_output("right", "Right Out", audio)

        # Panel controls (0..10 scale)
        self.add_param("volume", "Master Volume", default=7.0, min_val=0.0, max_val=10.0)
        self._add_tone_controls()
        self.add_param("vibrato_rate", "Vibrato Rate", default=4.0, min_val=0.0, max_val=10.0)
        self.add_param("vibrato_depth", "Vibrato Depth", default=0.0, min_val=0.0, max_val=10.0)

        self._build_preamp(self.block_size)
        self.tremolo = TremoloCore(self.sample_rate, self.block_size)

        for name in ("_mono", "_eq_out", "_tmp"):
            self.add_scratch(name)

    def _build_preamp(self, n):
        kwargs = biquad_kwargs(n)
        for mode, frequency, attr in _FILTERS:
            node = audiobiquad.Biquad(
                mode=mode,
                frequency=frequency,
                sample_rate=self.sample_rate,
                channel_count=1,
                **kwargs,
            )
            setattr(self, attr, node)
        self.bridge = NodeBridge(n, self.sample_rate).chain(
            self.dc_node, self.bass_node, self.treble_node
        )

    def set_block_size(self, block_size):
        super().set_block_size(block_size)
        self._build_preamp(block_size)
        self.tremolo.set_block_size(block_size)

    def reset(self):
        self.bridge.reset()
        self.tremolo.reset()

    def process(self, block_size):
        left = self.left_in.get_buffer()
        right = self.right_in.get_buffer()
        out_l = self.left_out.buffer
        out_r = self.right_out.buffer

        if left is None and right is None:
            out_l[:] = 0.0
            out_r[:] = 0.0
            return

        mono = self._mono
        if left is not None and right is not None:
            copy_into(mono, left)
            mono += right
            mono *= 0.5
        elif left is not None:
            copy_into(mono, left)
        else:
            copy_into(mono, right)

        # Preamp shelving EQ
        p = self.params
        if self._tilt_tone:
            tilt_db = (p["tone"] - 5.0) * 2.4
            self.treble_node.gain_db = tilt_db
            self.bass_node.gain_db = -tilt_db
        else:
            bass_db = (p["bass"] - 5.0) * 2.4
            treble_db = (p["treble"] - 5.0) * 2.4
            self.bass_node.gain_db = bass_db
            self.treble_node.gain_db = treble_db

        eq_out = self._eq_out
        self.bridge.process(mono, eq_out)

        # Master volume
        vol_gain = (p["volume"] / 10.0) * 1.5
        eq_out *= vol_gain

        # Stereo vibrato auto-pan
        v_rate = p["vibrato_rate"] / 10.0
        low_hz, high_hz = VIBRATO_HZ_SPAN
        rate_hz = low_hz * ((high_hz / low_hz) ** v_rate)
        depth = p["vibrato_depth"] / 10.0

        self.tremolo.set(rate_hz=rate_hz, depth=depth, mode="pan")
        self.tremolo.render(eq_out, out_l, out_r)

    def fragment(self, f):
        import audiograph as ag

        self._ag = ag
        self._fragment = f
        left = f.input(self.left_in)
        right = f.input(self.right_in)
        out_l = f.output(self.left_out)
        out_r = f.output(self.right_out)

        if left is not None and right is not None:
            b_mono = f.buffer()
            mix = f.add(ag.MIX, (left, right), b_mono)
            f.set(mix, 0, 0.5)
            f.set(mix, 1, 0.5)
        elif left is not None:
            b_mono = left
        else:
            b_mono = right

        b_treble = b_mono
        for mode, frequency, attr in _GRAPH_FILTERS:
            out = f.buffer()
            node = f.add(ag.BIQUAD, (b_treble,), out)
            f.set(node, ag.BIQUAD_MODE, mode)
            f.set(node, ag.BIQUAD_FREQUENCY, frequency)
            setattr(self, attr, node)
            b_treble = out

        b_vol = f.buffer()
        self._n_vol = f.add(ag.MIX, (b_treble,), b_vol)

        self._n_tremolo = f.add(ag.TREMOLO, (b_vol,), (out_l, out_r))
        f.set(self._n_tremolo, ag.TREMOLO_MODE, ag.TREMOLO_PAN)

        self._bind_tone(f)
        f.bind(("volume",), self._graph_volume)
        f.bind(("vibrato_rate", "vibrato_depth"), self._graph_tremolo)
        f.on_reset(self._graph_reset)

    def _graph_volume(self):
        vol_gain = (self.params["volume"] / 10.0) * 1.5
        self._fragment.set(self._n_vol, 0, vol_gain)

    def _graph_tremolo(self):
        v_rate = self.params["vibrato_rate"] / 10.0
        low_hz, high_hz = VIBRATO_HZ_SPAN
        rate_hz = low_hz * ((high_hz / low_hz) ** v_rate)
        depth = self.params["vibrato_depth"] / 10.0
        self._fragment.set(self._n_tremolo, self._ag.TREMOLO_RATE, rate_hz)
        self._fragment.set(self._n_tremolo, self._ag.TREMOLO_DEPTH, depth)

    def _graph_reset(self):
        f = self._fragment
        f.reset(self._n_dc)
        f.reset(self._n_bass)
        f.reset(self._n_treble)
        f.reset(self._n_tremolo)
