# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Run four ladder presets on `audiotone.Ladder`.

The presets set the feedback scale, cutoff floor, output tap and passband
compensation. The clean preset can add a high-pass biquad before the ladder.
The cutoff input reads the rack's CV every sample.

Every ladder takes its output from the fourth stage (the third for ``diode``)
unless ``render`` is given ``poles=``: 1 to 4, the stage the output is taken
from, which is 6 to 24 dB per octave. ``poles=2`` is the 12 dB slope, and it can
change from block to block. The feedback still comes from the fourth stage at
every setting, so resonance is the same loop whatever the slope: the filter
rings and self-oscillates at the cutoff from 12 dB too, only louder, about 6 dB
above its 24 dB level, because the tone is larger two stages earlier in the
loop. A linear two-pole feedback would not self-oscillate at all.
"""

import array
import math

import audiocore
import audiofilters
import audiotone
import synthio

from ..core.bridge import NODE_MAX_FRAMES, NodeBridge, effect_kwargs, node_frames, node_kwargs
from ..core.signal import DEFAULT_SAMPLE_RATE, INT16_DTYPE, create_buffer, np, to_int16

# Feedback scale, cutoff floor in Hz, output tap and compensation per unit of feedback.
PRESETS = {
    "transistor": (4.0, 5.0, 4, 0.0),
    "clean": (4.0, 10.0, 4, 0.0),
    "cem3320": (4.15, 20.0, 4, 0.45 / 4.15),
    "diode": (4.4, 20.0, 3, 0.0),
}


def _check_poles(poles):
    if poles not in (1, 2, 3, 4):
        raise ValueError("poles must be 1, 2, 3 or 4, not %r" % (poles,))
    return poles


class NodeLadderCore:
    """A ladder with per-sample cutoff modulation.

    On the int16 wire the rack's +-0.5 (+-5 V) is a quarter of full scale, while
    the node's saturator is scaled to full scale. So the drive into the loop
    is doubled and the output halved on the way back.

    The cutoff CV goes onto the same wire, into the node's cutoff input:
    1.0 is half of full scale and 0.1 is an octave, so full scale is twenty
    octaves, times ``mod_depth``. The node clamps the cutoff it reaches to
    1 Hz up to just under the oversampled Nyquist rather than to the preset's
    floor and 0.45 of the sample rate; both ends are outside what a ladder
    lets through anyway.
    """

    def __init__(self, sample_rate=DEFAULT_SAMPLE_RATE, model="transistor"):
        self.sample_rate = sample_rate
        self.model = model
        if not hasattr(audiotone, "Ladder") or not hasattr(audiotone.Ladder, "modulate"):
            raise ImportError("audiodsp with audiotone.Ladder.modulate is required")
        self._k_scale, self._min_hz, self._tap, self._comp = PRESETS[model]
        self._bridge = None
        self._node = None
        self._hp = None
        self._fc = self._res = self._drive = self._poles = None
        self._octaves = None
        self._hp_hz = None
        self._wired = False

    def _build(self, block_size):
        sr = self.sample_rate
        self._node = audiotone.Ladder(
            poles=self._tap, passband_comp=self._comp, **node_kwargs(block_size, sr)
        )
        self._bridge = NodeBridge(block_size, sr)
        if self.model == "clean":
            self._biquad = synthio.Biquad(synthio.FilterMode.HIGH_PASS, 20.0, Q=0.5)
            self._hp = audiofilters.Filter(filter=None, **effect_kwargs(block_size, sr))
            self._bridge.chain(self._hp, self._node, direct=True)
        else:
            self._bridge.chain(self._node, direct=True)
        self._fc = self._res = self._drive = self._poles = None
        self._octaves = None
        self._hp_hz = None
        # The cutoff CV's own int16 block, handed to the node by a looping
        # RawSample, as OscillatorBridge feeds an Oscillator's inputs.
        self._wired = False
        self._cv = array.array("h", bytes(block_size * 2))
        self._cv_view = np.frombuffer(self._cv, dtype=INT16_DTYPE)
        self._cv_tmp = create_buffer(block_size)
        self._cv_raw = audiocore.RawSample(self._cv, channel_count=1, sample_rate=sr)

    def reset(self):
        if self._node is not None:
            self._node.clear()

    def render(
        self,
        block_size,
        src,
        dst,
        cutoff_hz=1000.0,
        cutoff_cv=None,
        mod_depth=1.0,
        resonance=0.0,
        drive=1.0,
        hp_cutoff_hz=0.0,
        poles=None,
    ):
        """Filter one block. ``resonance`` 0..1 self-oscillates near the top.

        Use ``poles`` to select stage 1 to 4, or None for the preset's tap.
        """
        tap = self._tap if poles is None else _check_poles(poles)
        if block_size > NODE_MAX_FRAMES:
            n = node_frames(block_size)
            for i in range(0, block_size, n):
                self.render(
                    n,
                    src[i : i + n] if src is not None else None,
                    dst[i : i + n],
                    cutoff_hz,
                    cutoff_cv[i : i + n] if cutoff_cv is not None else None,
                    mod_depth,
                    resonance,
                    drive,
                    hp_cutoff_hz,
                    tap,
                )
            return
        if self._bridge is None or self._bridge.block_size != block_size:
            self._build(block_size)
        res = resonance * self._k_scale
        wired = cutoff_cv is not None
        if wired:
            to_int16(self._cv_view, cutoff_cv, self._cv_tmp)
        if wired != self._wired:
            self._wired = wired
            self._node.modulate(cutoff=self._cv_raw if wired else None)
        fc = max(self._min_hz, min(cutoff_hz, self.sample_rate * 0.45))
        octaves = 20.0 * mod_depth
        if (
            fc != self._fc
            or res != self._res
            or drive != self._drive
            or octaves != self._octaves
            or tap != self._poles
        ):
            self._fc = fc
            self._res = res
            self._drive = drive
            self._octaves = octaves
            self._poles = tap
            self._node.set(
                cutoff_hz=fc,
                resonance=res,
                drive=drive * 2.0,
                cutoff_octaves=octaves,
                poles=tap,
            )
        if self._hp is not None and hp_cutoff_hz != self._hp_hz:
            self._hp_hz = hp_cutoff_hz
            if hp_cutoff_hz > 5.0:
                self._biquad.frequency = hp_cutoff_hz
                self._hp.filter = self._biquad
            else:
                self._hp.filter = None
        if src is None:
            dst[:] = 0.0
            src = dst
        self._bridge.process(src, dst)
        dst *= 0.5


LadderCore = NodeLadderCore


class AcidFilterCore:
    """Acid303's diode ladder with its accent circuit.

    Four one-pole stages; the feedback is high-passed so bass thins as
    resonance rises, and an accent capacitor pushes cutoff and drive for a
    short burst. The cutoff coefficient is refreshed every four samples.
    """

    def __init__(self, sample_rate=DEFAULT_SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.inv_sr = 1.0 / sample_rate
        self.s0 = self.s1 = self.s2 = self.s3 = 0.0
        self.hp_state = 0.0
        self.accent_env = 0.0
        self.slide_pitch = 0.0

    def reset(self):
        self.s0 = self.s1 = self.s2 = self.s3 = 0.0
        self.hp_state = 0.0
        self.accent_env = 0.0
        self.slide_pitch = 0.0

    def slide(self, target_pitch, active):
        """Advance the slide circuit one block toward target_pitch (about 60 ms) and return it."""
        if active:
            alpha = 1.0 - math.exp(-self.inv_sr / 0.060)
            self.slide_pitch += alpha * (target_pitch - self.slide_pitch)
        else:
            self.slide_pitch = target_pitch
        return self.slide_pitch

    def render(self, block_size, src, dst, cutoff_hz, resonance, env_mod, env, accent):
        decay = math.exp(-self.inv_sr / 0.15)
        s0, s1, s2, s3 = self.s0, self.s1, self.s2, self.s3
        hp = self.hp_state
        acc_env = self.accent_env
        res_gain = resonance * 4.2
        g = 0.5
        for i in range(block_size):
            x = src[i] if src is not None else 0.0
            e = env[i] if env is not None else 0.0
            acc = accent[i] if accent is not None else 0.0
            if acc > 0.3:
                acc_env = 1.0
            else:
                acc_env *= decay
            if (i & 3) == 0:
                total_env = e + acc_env * 0.4
                f = max(30.0, min(14000.0, cutoff_hz * (2.0 ** (total_env * env_mod * 4.0))))
                g = max(0.001, min(0.95, math.tan(math.pi * f * self.inv_sr)))
            res_hp = s3 - hp
            hp += 0.95 * res_hp
            u = math.tanh(x - math.tanh(res_hp * res_gain))
            s0 += g * (u - s0)
            s1 += g * (s0 - s1)
            s2 += g * (s1 - s2)
            s3 += g * (s2 - s3)
            y = s3
            if acc_env > 0.01:
                y = math.tanh(y * (1.0 + acc_env * 1.5))
            dst[i] = y
        self.s0, self.s1, self.s2, self.s3 = s0, s1, s2, s3
        self.hp_state = hp
        self.accent_env = acc_env
