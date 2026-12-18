# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Graph fragments for the drum cores in ``_rack/dsp/drums.py``.

Each builder wires the nodes that stand in for one rack core and writes the
core's own maths into their parameters. Modules call them from ``fragment``
and feed the result from ``_graph_params``; nothing here allocates on the
block path.
"""

import math

from ..core.graph import UNIT
from ..core.jack import SignalType
from ..core.module import Module
from ..core.signal import (
    DEFAULT_BLOCK_SIZE,
    DEFAULT_SAMPLE_RATE,
    clear_buffer,
    create_buffer,
    mul,
    scale,
)
from ..dsp.drums import MetallicBankCore, OneShotEnvelopeCore

#: The rack's ``exp(-4.60517 / (sr * t))`` fall time; DECAY takes seconds to -40 dB.
LN_100 = 4.60517
#: The 909 crash's and ride's (low band, high band, noise or bell) fall times in seconds.
CRASH_TIMES = (1.8, 2.0, 1.6)
RIDE_TIMES = (2.2, 2.5, 0.08)


class GraphDrum(Module):
    """Shared rack and graph plumbing for single-core and custom drum modules."""

    HP = 6
    PARAMS = (("level", 7.0), ("accent", 5.0))
    GAIN = None
    CORE_CLS = None
    REINIT_CORE = False
    GRAPH_CLS = None
    GRAPH_ATTR = None
    GRAPH_SR = False
    GRAPH_KW = ()
    PRIME = False

    def _build_drum_jacks(self):
        self.gate_in = self.add_input("gate_in", "Gate In", SignalType.GATE)
        self.vel_in = self.add_input("vel_in", "Velocity In", SignalType.CV)
        self.pitch_in = self.add_input("pitch_in", "Pitch In", SignalType.CV)
        self.audio_out = self.add_output("audio_out", "Audio Out", SignalType.AUDIO)

    def _add_io(self):
        self._build_drum_jacks()
        for item in self.PARAMS:
            name, default = item[0], item[1]
            if isinstance(default, bool):
                self.add_param(name, default=default)
            else:
                lo = item[2] if len(item) > 2 else 0.0
                hi = item[3] if len(item) > 3 else 10.0
                self.add_param(name, default=default, min_val=lo, max_val=hi)
            setattr(self, name, default)

    def _build(self):
        self._add_io()
        if self.CORE_CLS is not None:
            self.core = self.CORE_CLS(self.sample_rate, self.block_size)
        self._init_core()

    def _init_core(self):
        pass

    def on_param(self, name, value):
        setattr(self, name, value)

    def set_block_size(self, block_size):
        super().set_block_size(block_size)
        self.core.set_block_size(block_size)
        if self.REINIT_CORE:
            self._init_core()

    def reset(self):
        super().reset()
        self.core.reset()
        if self.REINIT_CORE == "all":
            self._init_core()

    def _vel(self):
        vel = self.vel_in.get_buffer()
        if vel is None:
            return 100.0 / 127.0
        v = float(vel[0])
        return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)

    def _gain(self, v, k=None):
        a = self.accent / 10.0
        g = (self.level / 10.0) * ((1.0 - a) + a * (v**1.85))
        if k is None:
            k = self.GAIN
        return g if k is None else g * k

    def _render(self, gate, v, ag):
        out = self.audio_out.buffer
        self.core.render(gate, out, velocity=v)
        g = (self.level / 10.0) * ag
        scale(out, g if self.GAIN is None else g * self.GAIN)

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        vel = self.vel_in.get_buffer()
        if vel is None:
            v = 100.0 / 127.0
        else:
            v = float(vel[0])
            v = 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)
        out = self.audio_out.buffer
        self.core.render(gate, out, velocity=v)
        a = self.accent / 10.0
        g = (self.level / 10.0) * ((1.0 - a) + a * (v**1.85))
        scale(out, g if self.GAIN is None else g * self.GAIN)

    def _make_graph(self, f, gate, out):
        kw = dict(self.GRAPH_KW)
        if self.GRAPH_SR:
            kw["sample_rate"] = self.sample_rate
        return self.GRAPH_CLS(f, gate, out, **kw)

    def _init_graph(self, f, g):
        pass

    def _watch_graph(self, f):
        pass

    def _bind_graph(self, f):
        self._fragment = f
        self._velocity = 100.0 / 127.0
        self._init_graph(f, getattr(self, "_g", None))
        f.bind(tuple(p[0] for p in self.PARAMS), self._graph_params)
        f.watch(self.vel_in, self._graph_velocity)
        self._watch_graph(f)
        if self.PRIME:
            f.prime(self._graph_prime)
        f.on_reset(self._graph_reset)
        self._graph_params()

    def fragment(self, f):
        self._fragment = f
        g = self._make_graph(f, f.input(self.gate_in), f.output(self.audio_out))
        self._g = g
        if self.GRAPH_ATTR is not None:
            setattr(self, self.GRAPH_ATTR, g)
        self._bind_graph(f)

    def _graph_prime(self, run):
        self._g.prime_frequency(self.block_size)
        run(self._fragment.bits, (self._g.n_osc,))
        self._graph_params()

    def _graph_velocity(self, value):
        self._velocity = value
        self._graph_params()

    def _graph_reset(self):
        self._g.reset(self._fragment)

    def _gvel(self):
        v = self._velocity
        return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)

    def _graph_params(self):
        v = self._velocity
        v = 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)
        a = self.accent / 10.0
        g = (self.level / 10.0) * ((1.0 - a) + a * (v**1.85))
        self._g.apply(
            gain=g if self.GAIN is None else g * self.GAIN,
            velocity=v,
        )


class SpecDrumVoice(GraphDrum):
    """A ``GraphDrum`` selected among multiple voicings by ``which``."""

    DEFAULT_WHICH = "low"
    SPECS = None

    def __init__(
        self, name, which="low", sample_rate=DEFAULT_SAMPLE_RATE, block_size=DEFAULT_BLOCK_SIZE
    ):
        self.which = which
        super().__init__(name, sample_rate=sample_rate, block_size=block_size)

    def _spec(self):
        return self.SPECS.get(
            getattr(self, "which", self.DEFAULT_WHICH), self.SPECS[self.DEFAULT_WHICH]
        )


class HatVoice(GraphDrum):
    """Shared ``MetallicBankCore`` + ``OneShotEnvelopeCore`` hi-hat voice."""

    GRAPH_ATTR = "_bank"
    GRAPH_KW = (("kind", "hats"),)
    HAT_FILTERS = None
    DECAY_INIT = None
    FIXED_DECAY = None

    def _apply_hat_filters(self):
        if self.HAT_FILTERS is not None:
            self.core.hat_bp.set(self.HAT_FILTERS[0])
            self.core.hat_hp.set(self.HAT_FILTERS[1])

    def _build(self):
        self._add_io()
        sr, bs = self.sample_rate, self.block_size
        self.core = MetallicBankCore(sr, bs)
        self._apply_hat_filters()
        self.env = OneShotEnvelopeCore(sr, bs)
        if self.DECAY_INIT is not None:
            self.env.set_times(0.001, self.DECAY_INIT)
        self._env_buf = create_buffer(bs)

    def set_block_size(self, block_size):
        super(GraphDrum, self).set_block_size(block_size)
        self.core.set_block_size(block_size)
        self._apply_hat_filters()
        self.env.set_block_size(block_size)
        self._env_buf = create_buffer(block_size)

    def reset(self):
        super(GraphDrum, self).reset()
        self.core.reset()
        self.env.reset()

    def _decay_sec(self):
        return self.FIXED_DECAY

    def process(self, block_size):
        gate = self.gate_in.get_buffer()
        v = self._vel()
        if self.FIXED_DECAY is None:
            self.env.set_times(0.001, self._decay_sec())
        rising = -1
        if gate is not None:
            rising, _ = self.env.edges.scan(gate)
        if rising >= 0:
            self.env.trigger(v)
        out = self.audio_out.buffer
        if not self.env.ringing and rising < 0:
            clear_buffer(out)
            return
        self.core.render_hats(out)
        self.env.render(gate if rising >= 0 else None, self._env_buf)
        mul(out, self._env_buf)
        scale(out, self._gain(v))

    def _make_graph(self, f, gate, out):
        return MetallicBankGraph(f, gate, out, kind="hats")

    def _init_graph(self, f, g):
        if self.HAT_FILTERS is not None:
            import audiograph as ag

            f.set(g.n_filts[0], ag.BIQUAD_FREQUENCY, self.HAT_FILTERS[0])
            f.set(g.n_filts[1], ag.BIQUAD_FREQUENCY, self.HAT_FILTERS[1])

    def _graph_params(self):
        v = self._gvel()
        self._bank.apply(
            decay_sec=self._decay_sec(),
            gain_low=self._gain(v),
            velocity=v,
        )


def _add_dual_bt(mod, f, gate, hp_hz=None, g2=1.0):
    """Wire two ``BridgedTGraph`` tones into a sum buffer (and optional HPF to ``audio_out``)."""
    import audiograph as ag
    import audiotone

    b1, b2, b_sum = f.buffer(), f.buffer(), f.buffer()
    sr = mod.sample_rate
    mod._bt1 = BridgedTGraph(f, gate, b1, sample_rate=sr)
    mod._bt2 = BridgedTGraph(f, gate, b2, sample_rate=sr)
    n_sum = f.add(ag.MIX, (b1, b2), b_sum)
    f.set(n_sum, 0, 1.0)
    f.set(n_sum, 1, g2)
    mod._n_sum = mod._n_tones = n_sum
    if hp_hz is not None:
        mod._n_hp = _biquad(
            f, ag, audiotone, b_sum, f.output(mod.audio_out), audiotone.HIGH_PASS, hp_hz, 1.0
        )
    return b_sum


def _add_noise_snap(
    mod, f, gate, b_body, out, hz, q=1.0, decay_sec=None, band_pass=False, noise_first=False
):
    """Wire an open-velocity filtered white-noise snap summed with ``b_body`` into ``out``."""
    import audiograph as ag
    import audiotone

    mode = audiotone.BAND_PASS if band_pass else audiotone.HIGH_PASS
    mod._ag = ag
    b_vel, b_env = f.buffer(), f.buffer()
    b_white, b_filt, b_noise = f.buffer(), f.buffer(), f.buffer()
    if noise_first:
        mod._n_white = f.add(ag.NOISE, (), b_white)
        f.set(mod._n_white, 0, 0.5 * UNIT)
        mod._n_filt = _biquad(f, ag, audiotone, b_white, b_filt, mode, hz, q)
    mod._n_noise_vel = f.add(ag.CONST, (), b_vel)
    f.set(mod._n_noise_vel, 0, UNIT)
    mod._n_noise_env = f.add(ag.DECAY, (gate, b_vel), b_env)
    if decay_sec is not None:
        f.set(mod._n_noise_env, ag.DECAY_DECAY, decay_sec)
        f.set(mod._n_noise_env, ag.DECAY_RESTRIKE, decay_sec)
    if not noise_first:
        mod._n_white = f.add(ag.NOISE, (), b_white)
        f.set(mod._n_white, 0, 0.5 * UNIT)
        mod._n_filt = _biquad(f, ag, audiotone, b_white, b_filt, mode, hz, q)
    mod._n_noise_vca = f.add(ag.VCA, (b_filt, b_env, None), b_noise)
    f.set(mod._n_noise_vca, ag.VCA_SELECT, 0.0)
    mod._n_mix = f.add(ag.MIX, (b_body, b_noise), out)
    f.set(mod._n_mix, 0, 1.0)
    f.set(mod._n_mix, 1, 1.0)


def _reset_noise_snap(mod):
    f = mod._fragment
    for node in (mod._n_noise_env, mod._n_white, mod._n_filt, mod._n_noise_vca):
        f.reset(node)


def relative_decay(seconds, master):
    """The fall time that, under a master envelope falling over ``master``, falls over ``seconds``.

    Both envelopes fall exponentially, 40 dB over their time, so their rates add:
    ``1 / seconds = 1 / master + 1 / relative``. ``seconds`` must be shorter than
    ``master``.
    """
    if not 0.0 < seconds < master:
        raise ValueError("a relative envelope needs 0 < seconds < master")
    return 1.0 / (1.0 / seconds - 1.0 / master)


def _pulse_bank(f, ag, freqs, group=None):
    """Pulse OSCs at ``freqs`` summed by a MIX, in ``group``: (oscillators, sum node, sum buffer)."""
    oscs, bufs = [], []
    for freq in freqs:
        buf = f.buffer()
        node = f.add(ag.OSC, (None, None, None, None), buf, group=group)
        f.set(node, ag.OSC_WAVEFORM, 2)
        f.set(node, ag.OSC_LEVEL, 0.25)
        f.set(node, ag.OSC_FREQUENCY, freq)
        f.set(node, ag.OSC_PULSE_WIDTH, 0.5)
        oscs.append(node)
        bufs.append(buf)
    b_sum = f.buffer()
    n_sum = f.add(ag.MIX, tuple(bufs), b_sum, group=group)
    for i in range(len(bufs)):
        f.set(n_sum, i, 1.0)
    return oscs, n_sum, b_sum


def shared_909_bank(f, ag):
    """The 909's metal bank, one for the whole kit: the buffer of its six pulses' sum.

    The crash and the ride ring from the same six pulses at
    ``MetallicBankGraph.FREQS``, each through its own filters and envelopes, so the
    bank costs once however many of them are sounding. It runs while either does.
    Its oscillators free-run across strikes and voices, so two cymbals that overlap
    hear the bank at the same phase.

    Returns None when the graph has no group to spare; the cymbal then builds a bank
    of its own.
    """

    def build(group):
        oscs, n_sum, b_sum = _pulse_bank(f, ag, MetallicBankGraph.FREQS, group)

        def reset():
            for node in oscs + [n_sum]:
                f.reset(node)

        return b_sum, reset

    return f.shared("rhythm909.metal", build)


class Parts:
    """The parts of a drum voice that finish before the voice does, each stopped on its own.

    A kick's click lasts a few milliseconds and its tone most of a second, but every
    node of a voice runs until the voice parks. A part is a ``switch`` group of the
    module's own: its nodes run from the strike until its envelopes have stopped
    ringing and its output has been silent for a block, then stop. Their outputs stay
    at zero, which is what the stopped envelopes were writing, so the voice sounds the
    same. The next rising gate turns the part back on, in the batch that raises the
    gate, and resets the part's envelopes: a stopped envelope differs from a reset one
    only in the gate it last saw, so the strike finds it as a running one would. A
    filter, an oscillator or a noise generator in a part keeps its state while it is
    stopped, as the rack's cores do while they are silent.

    One ``Parts`` serves every builder in a module (``of``). A part takes a group only
    while the graph has one to spare, so a kit with too many voices for that keeps the
    rest of its parts in the voice's group, as before. A gate that no control feeds (a
    voice patched by hand from a signal) has no parts: nothing would see its edge in
    time to wake them.
    """

    @staticmethod
    def of(f):
        """The module's ``Parts`` for fragment ``f``, made on first use."""
        module = f.module
        parts = getattr(module, "_graph_parts", None)
        if parts is None or parts.f is not f:
            parts = module._graph_parts = Parts(f, getattr(module, "gate_in", None))
        return parts

    def __init__(self, f, gate_jack):
        self.f = f
        self.names = []
        self.groups = []
        self.on = []
        self.wires = []  # per part, a wire that rings on after its envelopes, or None
        self.decays = []  # per part, the nodes a strike resets
        self.awake = 0
        self.live = gate_jack is not None and f.is_control(gate_jack)
        if self.live:
            f.watch(gate_jack, self._gate)
            f.after_run(self._after)

    def group(self):
        """A group for a new part, or None (the voice's own) when the graph has none to spare."""
        f = self.f
        if not self.live or f.spare_groups < 1:
            return None
        name = "part%d" % len(self.names)
        group = f.switch(name, False)
        self.names.append(name)
        self.groups.append(group)
        self.on.append(False)
        self.wires.append(None)
        self.decays.append(())
        return group

    def close(self, group, resets, wire=None):
        """Finish part ``group`` (from ``group()``; None does nothing).

        Args:
            group: The part's group.
            resets: The nodes a strike resets: its envelopes, and a lag after them.
            wire: A wire of the part's own that rings on after its envelopes stop (a
                lag); the part stops only once its last block was silent.
        """
        if group is None:
            return
        i = self.groups.index(group)
        self.decays[i] = tuple(resets)
        if wire is not None:
            self.f.keep(wire)
            self.wires[i] = wire

    def _gate(self, value):
        if value <= 0.5 or self.awake == len(self.on):
            return
        f = self.f
        for i in range(len(self.on)):
            if not self.on[i]:
                self.on[i] = True
                self.awake += 1
                f.enable(self.names[i], True)
                for node in self.decays[i]:
                    f.reset(node)

    def _after(self, sounding):
        if self.awake == 0:
            return
        f = self.f
        for i in range(len(self.on)):
            if self.on[i] and not (sounding >> self.groups[i]) & 1:
                wire = self.wires[i]
                if wire is not None and f.peak(wire) != 0:
                    continue
                self.on[i] = False
                self.awake -= 1
                f.enable(self.names[i], False)


def _biquad(f, ag, audiotone, src, dst, mode, freq, q, group=None):
    node = f.add(ag.BIQUAD, (src,), dst, group=group)
    f.set(node, ag.BIQUAD_MODE, mode)
    f.set(node, ag.BIQUAD_FREQUENCY, freq)
    f.set(node, ag.BIQUAD_Q, q)
    return node


class BridgedTGraph:
    """``BridgedTDrumCore`` as nodes: sine under amp-minus-rise, click, optional pink.

    The tone is an OSC sine (the rack writes ``sin(phase * 2π) * 0.5``) under a
    DECAY amp-minus-rise; the pitch bend is a DECAY into the OSC's pitch, its
    level the drop in octaves. The click is a DECAY through a one-pole
    (SAMPLE_HOLD lag), standing in for the rack's analytical two-exponential
    impulse. The noise mix is white through PINK under its own DECAY. ``gain``
    is the module's ``scale(out, gain)``, folded into the MIX.

    The rack adds ``velocity * amp_step`` to amp on a retrigger, and so does the amp
    (``carried_amp``), so two hits closer than the ring stack on both. A
    ``RimShotCore`` or ``NoiseSnareCore`` strikes its tones twice on one gate edge
    (once in the core's ``trigger``, again when ``tone.render(gate)`` sees the edge),
    so those modules pass ``amp_step=0.40``. The click is assigned, not added, so it
    stays at ``velocity`` either way. The oscillator restarts its phase on each strike
    that finds the amp silent, so every hit that starts from silence starts the sine
    where a new instrument's first hit does, and a re-strike lets it run on.
    """

    def __init__(self, f, gate, out, *, sample_rate, noise=False):
        import audiograph as ag

        self.ag = ag
        self.f = f
        self.sample_rate = float(sample_rate)

        b_vel, b_drop, b_click_vel = f.buffer(), f.buffer(), f.buffer()
        b_amp, b_sweep, b_tone = f.buffer(), f.buffer(), f.buffer()
        b_tone_env = f.buffer()
        b_click_env, b_click_lp = f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_drop = f.add(ag.CONST, (), b_drop)
        self.n_click_vel = f.add(ag.CONST, (), b_click_vel)

        self.n_amp, self.n_amp_idle, b_idle = carried_amp(f, gate, b_vel, b_amp)
        self.n_sweep = f.add(ag.DECAY, (gate, b_drop), b_sweep)
        self.n_osc = f.add(ag.OSC, (b_sweep, None, None, b_idle), b_tone)
        f.set(self.n_osc, ag.OSC_WAVEFORM, 8)
        f.set(self.n_osc, ag.OSC_LEVEL, 0.25)
        f.set(self.n_osc, ag.OSC_PITCH_OCTAVES, 20.0)
        self.n_tone_vca = f.add(ag.VCA, (b_tone, b_amp, None), b_tone_env)
        f.set(self.n_tone_vca, ag.VCA_SELECT, 0.0)
        f.set(self.n_tone_vca, ag.VCA_GAIN, 1.0)

        # the click: an envelope through a one-pole, gone in a few milliseconds
        parts = Parts.of(f)
        g = parts.group()
        self.n_click_env = f.add(ag.DECAY, (gate, b_click_vel), b_click_env, group=g)
        self.n_click_lp = f.add(ag.SAMPLE_HOLD, (b_click_env, None), b_click_lp, group=g)
        f.set(self.n_click_lp, ag.SH_RATE, self.sample_rate)
        parts.close(g, (self.n_click_env, self.n_click_lp), b_click_lp)

        mix_in = [b_tone_env, b_click_lp]
        self.n_white = None
        self.n_noise_env = None
        self.n_noise_vca = None
        if noise:
            b_white, b_pink = f.buffer(), f.buffer()
            b_noise_env, b_noise = f.buffer(), f.buffer()
            g = parts.group()
            self.n_white = f.add(ag.NOISE, (), b_white, group=g)
            f.set(self.n_white, 0, 0.5 * UNIT)
            self.n_pink = f.add(ag.PINK, (b_white,), b_pink, group=g)
            self.n_noise_env = f.add(ag.DECAY, (gate, b_vel), b_noise_env, group=g)
            self.n_noise_vca = f.add(ag.VCA, (b_pink, b_noise_env, None), b_noise, group=g)
            f.set(self.n_noise_vca, ag.VCA_SELECT, 0.0)
            parts.close(g, (self.n_noise_env,))
            mix_in.append(b_noise)

        self.n_mix = f.add(ag.MIX, tuple(mix_in), out)
        self.b_amp = b_amp
        self.b_tone = b_tone
        self.b_tone_env = b_tone_env
        self.b_click_lp = b_click_lp
        self.b_out = out

    def apply(
        self,
        *,
        frequency,
        decay_sec,
        drop_cents,
        bend_time_sec,
        click_level,
        click_tone_hz,
        gain,
        velocity,
        noise_mix=0.0,
        noise_decay_sec=0.025,
        amp_step=0.20,
    ):
        ag = self.ag
        f = self.f
        sr = self.sample_rate
        unit = UNIT
        v = max(0.0, min(1.0, velocity))

        f0 = max(10.0, min(sr * 0.45, frequency))
        rise_sec = min(0.001, 0.5 / f0) * LN_100
        drop = drop_cents / 12000.0
        click_sec = 0.002 * LN_100
        click_hz = max(100.0, min(sr * 0.45, click_tone_hz))
        alpha = 1.0 - math.exp(-2.0 * math.pi * click_hz / sr)
        beta = 1.0 - alpha

        f.set(self.n_vel, 0, v * amp_step * unit)
        # DECAY does not carry a negative level, so a drop below pitch (the rack's
        # negative ``pitch_drop_cents``) is a positive level into a negative OSC range.
        f.set(self.n_drop, 0, abs(drop) * unit)
        f.set(self.n_osc, ag.OSC_PITCH_OCTAVES, 20.0 if drop >= 0.0 else -20.0)
        f.set(self.n_click_vel, 0, v * unit)

        f.set(self.n_osc, ag.OSC_FREQUENCY, f0)
        set_carried_amp(
            f, self.n_amp, self.n_amp_idle, decay_sec=max(0.01, decay_sec), rise_sec=rise_sec
        )
        f.set(self.n_sweep, ag.DECAY_DECAY, max(0.001, bend_time_sec) * LN_100)
        f.set(self.n_sweep, ag.DECAY_RESTRIKE, max(0.001, bend_time_sec) * LN_100)
        f.set(self.n_click_env, ag.DECAY_DECAY, click_sec)
        f.set(self.n_click_env, ag.DECAY_RESTRIKE, click_sec)
        f.set(self.n_click_lp, ag.SH_LAG, beta)

        f.set(self.n_mix, 0, gain)
        f.set(self.n_mix, 1, click_level * gain)
        if self.n_noise_vca is not None:
            noise_1e = max(0.005, noise_decay_sec)
            f.set(self.n_noise_env, ag.DECAY_DECAY, noise_1e * LN_100)
            f.set(self.n_noise_env, ag.DECAY_RESTRIKE, noise_1e * LN_100)
            f.set(self.n_noise_vca, ag.VCA_GAIN, noise_mix * gain)
            f.set(self.n_mix, 2, 1.0)

    def reset(self, f):
        nodes = [
            self.n_amp,
            self.n_amp_idle,
            self.n_sweep,
            self.n_tone_vca,
            self.n_click_env,
            self.n_click_lp,
        ]
        if self.n_white is not None:
            nodes.extend([self.n_white, self.n_noise_env, self.n_noise_vca])
        for node in nodes:
            f.reset(node)

    @property
    def noise_nodes(self):
        """The NOISE nodes, for a test that silences the generator on both sides."""
        if self.n_white is None:
            return ()
        return (self.n_white,)


class HandClapGraph:
    """``HandClapCore`` as nodes: a DECAY burst table over band-passed white noise.

    The spike table is the rack's four strikes (levels times velocity); the
    burst fall is ``DECAY_RESTRIKE`` 0.0028 s to -40 dB and the tail
    ``DECAY_DECAY`` 0.065 s (0.090 s on the 909). Noise is white through a
    BIQUAD band-pass at 1100 Hz (1350 Hz on the 909), q 2.0, then the rack's
    ``scale(dst, 2.2)``.
    """

    TABLE = ((0.0, 0.75), (0.0105, 0.75), (0.0210, 0.75), (0.0315, 0.85))

    def __init__(self, f, gate, out, *, tail_sec=0.065, filter_hz=1100.0):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b_white, b_filt, b_shaped = f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        f.table(self.n_env, self.TABLE)
        f.set(self.n_env, ag.DECAY_RESTRIKE, 0.0028 * LN_100)
        f.set(self.n_env, ag.DECAY_DECAY, tail_sec * LN_100)

        self.n_white = f.add(ag.NOISE, (), b_white)
        f.set(self.n_white, 0, 0.5 * UNIT)
        self.n_filt = _biquad(
            f, ag, audiotone, b_white, b_filt, audiotone.BAND_PASS, filter_hz, 2.0
        )
        self.n_vca = f.add(ag.VCA, (b_filt, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_mix = f.add(ag.MIX, (b_shaped,), out)
        f.set(self.n_mix, 0, 2.2)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        self.f.set(self.n_mix, 0, 2.2 * gain)

    def reset(self, f):
        for node in (self.n_env, self.n_white, self.n_filt, self.n_vca):
            f.reset(node)

    @property
    def noise_nodes(self):
        return (self.n_white,)


class CowbellGraph:
    """``CowbellCore`` as nodes: two pulse OSCs through a band-pass, two-stage DECAY.

    The rack sums square waves at 540 and 800 Hz, filters at 2600 Hz q 2.8, and
    shapes with a fast ``exp(-1/(sr*0.006))`` stage for 0.015 s then a tail of
    ``exp(-6.908/(sr*0.250))``. DECAY takes seconds to -40 dB, so the fast stage
    is 0.006 * ln 100 and the tail is 0.250 * ln 100 / 6.908. Output ``* 2.2``.

    The rack freezes its oscillators while the envelope is silent; the node's
    free-run, so a second hit lands at a different phase.
    """

    FREQS = (540.0, 800.0)

    def __init__(self, f, gate, out, *, sample_rate):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b1, b2, b_sum = f.buffer(), f.buffer(), f.buffer()
        b_filt, b_tone = f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        tail = 0.250 * LN_100 / 6.908
        f.set(self.n_env, ag.DECAY_RESTRIKE, tail)
        f.set(self.n_env, ag.DECAY_DECAY, tail)
        f.set(self.n_env, ag.DECAY_FAST, 0.006 * LN_100)
        f.set(self.n_env, ag.DECAY_FAST_SEC, 0.015)

        self.n_osc1 = f.add(ag.OSC, (None, None, None, None), b1)
        self.n_osc2 = f.add(ag.OSC, (None, None, None, None), b2)
        for node, freq in ((self.n_osc1, self.FREQS[0]), (self.n_osc2, self.FREQS[1])):
            f.set(node, ag.OSC_WAVEFORM, 2)
            f.set(node, ag.OSC_LEVEL, 0.25)
            f.set(node, ag.OSC_FREQUENCY, freq)
            f.set(node, ag.OSC_PULSE_WIDTH, 0.5)
        self.n_sum = f.add(ag.MIX, (b1, b2), b_sum)
        f.set(self.n_sum, 0, 1.0)
        f.set(self.n_sum, 1, 1.0)

        self.n_filt = _biquad(f, ag, audiotone, b_sum, b_filt, audiotone.BAND_PASS, 2600.0, 2.8)
        self.n_vca = f.add(ag.VCA, (b_filt, b_env, None), b_tone)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_mix = f.add(ag.MIX, (b_tone,), out)
        f.set(self.n_mix, 0, 2.2)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        self.f.set(self.n_mix, 0, 2.2 * gain)

    def reset(self, f):
        for node in (self.n_osc1, self.n_osc2, self.n_filt, self.n_env, self.n_vca):
            f.reset(node)


class MaracasGraph:
    """``MaracasCore`` as nodes: high-passed white noise on a soft-attack DECAY.

    The rack ramps 0 to velocity over 0.008 s then falls
    ``exp(-4.60517/(sr*0.045))``. DECAY's ``DECAY_ATTACK`` is that ramp and
    ``DECAY_DECAY`` is already the -40 dB time. Output ``* 2.0``.
    """

    def __init__(self, f, gate, out):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b_white, b_filt, b_shaped = f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        f.set(self.n_env, ag.DECAY_RESTRIKE, 0.045)
        f.set(self.n_env, ag.DECAY_DECAY, 0.045)
        f.set(self.n_env, ag.DECAY_ATTACK, 0.008)

        self.n_white = f.add(ag.NOISE, (), b_white)
        f.set(self.n_white, 0, 0.5 * UNIT)
        self.n_filt = _biquad(f, ag, audiotone, b_white, b_filt, audiotone.HIGH_PASS, 4500.0, 1.0)
        self.n_vca = f.add(ag.VCA, (b_filt, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_mix = f.add(ag.MIX, (b_shaped,), out)
        f.set(self.n_mix, 0, 2.0)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        f = self.f
        f.set(self.n_mix, 0, 2.0 * gain)

    def reset(self, f):
        for node in (self.n_env, self.n_white, self.n_filt, self.n_vca):
            f.reset(node)

    @property
    def noise_nodes(self):
        return (self.n_white,)


class MetallicBankGraph:
    """``MetallicBankCore`` plus a ``OneShotEnvelopeCore`` as nodes.

    ``enveloped=False`` (hats only) leaves the envelope off the bank's output and
    keeps it in ``b_env``, for a module that applies it after a later stage.

    Six pulse OSCs at the rack's ``METALLIC_FREQS`` are summed and filtered
    (hats: band-pass 7500 q 2.5 then high-pass 7000; cymbal: two band-passes at
    3400 and 7100, q 3.0). The envelope is a DECAY under a ``OneShotEnvelopeCore``.
    The module pre-scans that envelope's edges to find the strike, so the core's
    ``render`` does not see the edge again and the level stays at ``trigger(v)``:
    the DECAY velocity is ``v``. The cymbal's low envelope is scanned inside its
    own ``render``, which forces 1.0, so its velocity is open.

    The rack freezes the bank while the envelope is silent. A hat's bank does
    the same: it is a part of its own, which stops while the hat is silent, so
    every hit starts from the same phase. The cymbals' bank, and a hat's in a
    graph with no spare group, free-run, so a second hit on the same bank lands
    at a different phase.
    """

    FREQS = (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)
    #: Six pulses of ±0.5 sum to ±3.0, past the graph's int16 rail of ±2.0. The
    #: rack's filter bridge saturates the sum the same way, so both sides see
    #: the same clipped bank and no pre-scale is needed.
    BANK_SCALE = 1.0
    BANK_GAIN = 1.0

    def __init__(self, f, gate, out, *, kind="hats", enveloped=True):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f
        self.kind = kind
        # Every hat bank is a part of its own, enveloped or not (the 909's envelope comes
        # after its crush): the bank stops with the part, as the rack's does while the
        # envelope is silent.
        parts = Parts.of(f) if kind == "hats" else None
        g = parts.group() if parts is not None else None

        b_vel, b_env = f.buffer(), f.buffer()
        #: The bank's oscillators as (node, buffer).
        self.n_oscs = []
        b_sum = f.buffer()
        for freq in self.FREQS:
            buf = f.buffer()
            node = f.add(ag.OSC, (None, None, None, None), buf, group=g)
            f.set(node, ag.OSC_WAVEFORM, 2)
            f.set(node, ag.OSC_LEVEL, 0.25 * self.BANK_SCALE)
            f.set(node, ag.OSC_FREQUENCY, freq)
            f.set(node, ag.OSC_PULSE_WIDTH, 0.5)
            self.n_oscs.append((node, buf))
        self.n_sum = f.add(ag.MIX, tuple(buf for _, buf in self.n_oscs), b_sum, group=g)
        for i in range(len(self.n_oscs)):
            f.set(self.n_sum, i, 1.0)

        self.n_vel = f.add(ag.CONST, (), b_vel, group=g)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env, group=g)
        self.n_envs = [self.n_env]
        self.n_vels = [self.n_vel]

        self.n_filts = []
        self.n_vcas = []
        #: The envelope's buffer, for a module that applies it later (``enveloped=False``).
        self.b_env = b_env
        if kind == "hats":
            b1 = f.buffer()
            b_filt = f.buffer() if enveloped else out
            self.n_filts.append(
                _biquad(f, ag, audiotone, b_sum, b1, audiotone.BAND_PASS, 7500.0, 2.5, g)
            )
            self.n_filts.append(
                _biquad(f, ag, audiotone, b1, b_filt, audiotone.HIGH_PASS, 7000.0, 1.0, g)
            )
            if enveloped:
                n_vca = f.add(ag.VCA, (b_filt, b_env, None), out, group=g)
                f.set(n_vca, ag.VCA_SELECT, 0.0)
                self.n_vcas.append(n_vca)
            if parts is not None:
                parts.close(g, (self.n_env,))
            self.n_mix = None
        else:
            # cymbal: two envelopes, the low band's 0.9 of the high band's time.
            # The module pre-scans env_high's edges, so that envelope stays at
            # trigger(v); env_low's first scan is inside its render and forces
            # the level to 1.0. Each gets its own velocity CONST.
            b_env_low, b_vel_low = f.buffer(), f.buffer()
            self.n_vels.append(f.add(ag.CONST, (), b_vel_low))
            self.n_envs.append(f.add(ag.DECAY, (gate, b_vel_low), b_env_low))
            b_low, b_high = f.buffer(), f.buffer()
            self.n_filts.append(
                _biquad(f, ag, audiotone, b_sum, b_low, audiotone.BAND_PASS, 3400.0, 3.0)
            )
            self.n_filts.append(
                _biquad(f, ag, audiotone, b_sum, b_high, audiotone.BAND_PASS, 7100.0, 3.0)
            )
            b_low_env, b_high_env = f.buffer(), f.buffer()
            n_low = f.add(ag.VCA, (b_low, b_env_low, None), b_low_env)
            f.set(n_low, ag.VCA_SELECT, 0.0)
            n_high = f.add(ag.VCA, (b_high, b_env, None), b_high_env)
            f.set(n_high, ag.VCA_SELECT, 0.0)
            self.n_vcas.extend([n_low, n_high])
            self.n_mix = f.add(ag.MIX, (b_low_env, b_high_env), out)

    def apply(self, *, decay_sec, gain_low, gain_high=None, velocity=1.0, low_ratio=0.9):
        ag = self.ag
        f = self.f
        k = self.BANK_GAIN
        v = max(0.0, min(1.0, velocity))
        f.set(self.n_vel, 0, v * UNIT)
        if self.kind == "hats":
            d = max(0.001, decay_sec)
            f.set(self.n_env, ag.DECAY_DECAY, d)
            f.set(self.n_env, ag.DECAY_RESTRIKE, d)
            if self.n_vcas:
                f.set(self.n_vcas[0], ag.VCA_GAIN, gain_low * k)
        else:
            f.set(self.n_vels[1], 0, UNIT)
            d_high = max(0.001, decay_sec)
            d_low = max(0.001, decay_sec * low_ratio)
            f.set(self.n_envs[0], ag.DECAY_DECAY, d_high)
            f.set(self.n_envs[0], ag.DECAY_RESTRIKE, d_high)
            f.set(self.n_envs[1], ag.DECAY_DECAY, d_low)
            f.set(self.n_envs[1], ag.DECAY_RESTRIKE, d_low)
            f.set(self.n_vcas[0], ag.VCA_GAIN, gain_low * k)
            f.set(
                self.n_vcas[1], ag.VCA_GAIN, (gain_high if gain_high is not None else gain_low) * k
            )
            f.set(self.n_mix, 0, 1.0)
            f.set(self.n_mix, 1, 1.0)

    def set_tune(self, ratio, cym_low=3400.0, cym_high=7100.0):
        """Scale the bank's six pulses and the cymbal's band-passes by ``ratio``."""
        ag = self.ag
        f = self.f
        for (node, _), freq in zip(self.n_oscs, self.FREQS):
            f.set(node, ag.OSC_FREQUENCY, freq * ratio)
        if self.kind != "hats":
            f.set(self.n_filts[0], ag.BIQUAD_FREQUENCY, cym_low)
            f.set(self.n_filts[1], ag.BIQUAD_FREQUENCY, cym_high)
        else:
            # hats: band-pass then high-pass at their nominal centres
            f.set(self.n_filts[0], ag.BIQUAD_FREQUENCY, 7500.0 * ratio)
            f.set(self.n_filts[1], ag.BIQUAD_FREQUENCY, 7000.0 * ratio)

    def reset(self, f):
        for node, _ in self.n_oscs:
            f.reset(node)
        for node in self.n_filts + self.n_envs + self.n_vcas + self.n_vels:
            f.reset(node)


#: A triangle bent toward the rack's ``x * (1.5 - 0.5 x^2)`` sine: ``SHAPE_LINEAR * x +
#: SHAPE_TANH * tanh(SHAPE_K * x)``, the least-squares fit, within 1.5% of it.
SHAPE_K = 0.8
SHAPE_LINEAR = -1.497
SHAPE_TANH = 3.781


def carried_amp(f, gate, velocity, out):
    """``SweptOscillatorDrumCore``'s amp as nodes: a strike adds to the level still ringing.

    The rack's ``trigger`` does ``amp += velocity``, so a hit struck again over a ringing
    one stacks on it. ``DECAY_CARRY`` does the same in the graph. The tone's oscillator
    runs on through such a re-strike and restarts only when the hit starts from silence,
    which a second ``DECAY``, set alongside the first, reports as a one-sample pulse.
    Returns the amp node, the pulse node and the pulse's buffer; ``set_carried_amp``
    sets both nodes' times together.
    """
    import audiograph as ag

    pulse_buf = f.buffer()
    pulse = f.add(ag.DECAY, (gate, velocity), pulse_buf)
    amp = f.add(ag.DECAY, (gate, velocity), out)
    for node in (pulse, amp):
        f.set(node, ag.DECAY_CARRY, 1)
    f.set(pulse, ag.DECAY_IDLE_PULSE, 1)
    return amp, pulse, pulse_buf


def set_carried_amp(f, amp, pulse, *, decay_sec, rise_sec):
    """Give a ``carried_amp``'s two nodes the same fall and rise, so the pulse tracks the amp."""
    import audiograph as ag

    for node in (amp, pulse):
        f.set(node, ag.DECAY_DECAY, decay_sec)
        f.set(node, ag.DECAY_RESTRIKE, decay_sec)
        f.set(node, ag.DECAY_RISE, rise_sec)


def swept_sine(f, pitch, gate, out, sync=None):
    """The rack's drum tone as nodes: a triangle restarted by ``sync``, bent toward a sine.

    The rack starts its triangle at its low point on a new instrument and shapes it with
    ``x * (1.5 - 0.5 x^2)``. A sine could only restart at zero, so this restarts a
    triangle, which starts low, and bends it. ``sync`` restarts it; with none, every
    strike on ``gate`` does. Returns the oscillator, the bend and the sum (the node that
    writes ``out``).
    """
    import audiograph as ag

    tri, bent = f.buffer(), f.buffer()
    osc = f.add(ag.OSC, (pitch, None, None, gate if sync is None else sync), tri)
    f.set(osc, ag.OSC_WAVEFORM, 4)
    f.set(osc, ag.OSC_LEVEL, 0.25)
    f.set(osc, ag.OSC_PITCH_OCTAVES, 20.0)
    shape = f.add(ag.TANH, (tri,), bent)
    f.set(shape, ag.TANH_DRIVE, 2.0 * SHAPE_K)
    f.set(shape, ag.TANH_LEVEL, 0.5 * SHAPE_TANH)
    total = f.add(ag.MIX, (tri, bent), out)
    f.set(total, 0, SHAPE_LINEAR)
    f.set(total, 1, 1.0)
    return osc, shape, total


class SweptOscGraph:
    """``SweptOscillatorDrumCore`` as nodes: shaped sine under amp-minus-rise, click, noise.

    The rack shapes a triangle toward a sine with ``x * (1.5 - 0.5 x^2)``; a triangle
    bent by a tanh agrees with that shape to within 1.5%, and it restarts on every strike
    that finds the amp silent, so each hit from silence starts where a new instrument's
    first does and a re-strike over a ringing hit carries on from where it was.
    The tone is under a DECAY amp-minus-rise, the pitch bend a DECAY into the
    OSC's pitch. The click is a DECAY through a one-pole (SAMPLE_HOLD lag) plus
    a high-passed noise burst on the same envelope. The noise mix is white
    through a BIQUAD under its own DECAY.

    ``trigger`` adds ``velocity`` to amp (not 0.20 as a bridged-T), and a module
    that also passes ``gate`` into ``render`` strikes twice, so those modules
    pass ``amp_step=2.0``. Click and noise envelopes are assigned, not added.
    """

    def __init__(self, f, gate, out, *, sample_rate, noise=False, noise_filter_mode="HP"):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f
        self.sample_rate = float(sample_rate)

        b_vel, b_drop, b_click_vel = f.buffer(), f.buffer(), f.buffer()
        b_amp, b_sweep, b_tone = f.buffer(), f.buffer(), f.buffer()
        b_tone_env = f.buffer()
        b_click_env, b_click_lp = f.buffer(), f.buffer()
        b_white_c, b_hp, b_click_noise = f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_drop = f.add(ag.CONST, (), b_drop)
        self.n_click_vel = f.add(ag.CONST, (), b_click_vel)

        self.n_amp, self.n_amp_idle, b_idle = carried_amp(f, gate, b_vel, b_amp)
        self.n_sweep = f.add(ag.DECAY, (gate, b_drop), b_sweep)
        self.n_osc, self.n_shape, self.n_sine = swept_sine(f, b_sweep, gate, b_tone, sync=b_idle)
        self.n_tone_vca = f.add(ag.VCA, (b_tone, b_amp, None), b_tone_env)
        f.set(self.n_tone_vca, ag.VCA_SELECT, 0.0)
        f.set(self.n_tone_vca, ag.VCA_GAIN, 1.0)

        # the click: an envelope through a one-pole and over high-passed noise
        parts = Parts.of(f)
        g = parts.group()
        self.n_click_env = f.add(ag.DECAY, (gate, b_click_vel), b_click_env, group=g)
        self.n_click_lp = f.add(ag.SAMPLE_HOLD, (b_click_env, None), b_click_lp, group=g)
        f.set(self.n_click_lp, ag.SH_RATE, self.sample_rate)

        self.n_white_c = f.add(ag.NOISE, (), b_white_c, group=g)
        f.set(self.n_white_c, 0, 0.5 * UNIT)
        self.n_click_hp = f.add(ag.BIQUAD, (b_white_c,), b_hp, group=g)
        f.set(self.n_click_hp, ag.BIQUAD_MODE, audiotone.HIGH_PASS)
        self.n_click_vca = f.add(ag.VCA, (b_hp, b_click_env, None), b_click_noise, group=g)
        f.set(self.n_click_vca, ag.VCA_SELECT, 0.0)
        parts.close(g, (self.n_click_env, self.n_click_lp), b_click_lp)

        mix_in = [b_tone_env, b_click_lp, b_click_noise]
        self.n_white = None
        self.n_noise_env = None
        self.n_noise_vca = None
        self.n_filt = None
        if noise:
            b_white, b_filt, b_noise_env, b_noise = f.buffer(), f.buffer(), f.buffer(), f.buffer()
            g = parts.group()
            self.n_noise_env = f.add(ag.DECAY, (gate, b_vel), b_noise_env, group=g)
            self.n_white = f.add(ag.NOISE, (), b_white, group=g)
            f.set(self.n_white, 0, 0.5 * UNIT)
            self.n_filt = f.add(ag.BIQUAD, (b_white,), b_filt, group=g)
            self.n_noise_vca = f.add(ag.VCA, (b_filt, b_noise_env, None), b_noise, group=g)
            f.set(self.n_noise_vca, ag.VCA_SELECT, 0.0)
            parts.close(g, (self.n_noise_env,))
            self._noise_mode = noise_filter_mode
            mix_in.append(b_noise)

        self.n_mix = f.add(ag.MIX, tuple(mix_in), out)

    def apply(
        self,
        *,
        frequency,
        decay_sec,
        drop_cents,
        bend_time_sec,
        click_level,
        click_tone_hz,
        gain,
        velocity,
        tone_mix=1.0,
        noise_mix=0.0,
        noise_decay_sec=0.05,
        noise_cutoff_hz=2000.0,
        accent=0.5,
        amp_step=1.0,
    ):
        ag = self.ag
        f = self.f
        sr = self.sample_rate
        unit = UNIT
        v = max(0.0, min(1.0, velocity))

        f0 = max(10.0, min(sr * 0.45, frequency))
        rise_sec = min(0.001, 0.5 / f0) * LN_100
        drop = drop_cents / 12000.0
        click_sec = 0.002 * LN_100
        click_hz = max(100.0, min(sr * 0.45, click_tone_hz))
        alpha = 1.0 - math.exp(-2.0 * math.pi * click_hz / sr)
        beta = 1.0 - alpha
        c = math.exp(-1.0 / (sr * 0.002))

        f.set(self.n_vel, 0, v * amp_step * unit)
        f.set(self.n_drop, 0, drop * unit)
        f.set(self.n_click_vel, 0, v * (1.0 + 0.4 * accent) * unit)

        f.set(self.n_osc, ag.OSC_FREQUENCY, f0)
        set_carried_amp(
            f, self.n_amp, self.n_amp_idle, decay_sec=max(0.01, decay_sec), rise_sec=rise_sec
        )
        f.set(self.n_sweep, ag.DECAY_DECAY, max(0.001, bend_time_sec) * LN_100)
        f.set(self.n_sweep, ag.DECAY_RESTRIKE, max(0.001, bend_time_sec) * LN_100)
        f.set(self.n_click_env, ag.DECAY_DECAY, click_sec)
        f.set(self.n_click_env, ag.DECAY_RESTRIKE, click_sec)
        f.set(self.n_click_lp, ag.SH_LAG, beta)
        f.set(self.n_click_hp, ag.BIQUAD_FREQUENCY, click_hz)
        f.set(self.n_click_hp, ag.BIQUAD_Q, 1.0)

        click_noise_scale = 0.4 * alpha / (c - beta) if abs(c - beta) > 1e-9 else 0.0
        f.set(self.n_click_vca, ag.VCA_GAIN, click_noise_scale * click_level * gain)
        f.set(self.n_mix, 0, tone_mix * gain)
        f.set(self.n_mix, 1, click_level * gain)
        f.set(self.n_mix, 2, 1.0)
        if self.n_noise_vca is not None:
            noise_1e = max(0.005, noise_decay_sec)
            f.set(self.n_noise_env, ag.DECAY_DECAY, noise_1e * LN_100)
            f.set(self.n_noise_env, ag.DECAY_RESTRIKE, noise_1e * LN_100)
            f.set(self.n_noise_vca, ag.VCA_GAIN, noise_mix * gain)
            f.set(self.n_mix, 3, 1.0)

    def set_noise_filter(self, mode_const, cutoff_hz, q=1.0):
        f = self.f
        f.set(self.n_filt, self.ag.BIQUAD_MODE, mode_const)
        f.set(self.n_filt, self.ag.BIQUAD_FREQUENCY, cutoff_hz)
        f.set(self.n_filt, self.ag.BIQUAD_Q, q)

    def prime_frequency(self, block_size):
        """Set the sine a quarter-cycle behind, for the block that primes it."""
        self.f.set(self.n_osc, self.ag.OSC_FREQUENCY, 0.75 * self.sample_rate / float(block_size))

    def reset(self, f):
        nodes = [
            self.n_amp,
            self.n_amp_idle,
            self.n_sweep,
            self.n_tone_vca,
            self.n_click_env,
            self.n_click_lp,
            self.n_click_hp,
            self.n_white_c,
            self.n_click_vca,
        ]
        if self.n_white is not None:
            nodes.extend([self.n_white, self.n_filt, self.n_noise_env, self.n_noise_vca])
        for node in nodes:
            f.reset(node)

    @property
    def noise_nodes(self):
        nodes = [self.n_white_c]
        if self.n_white is not None:
            nodes.append(self.n_white)
        return tuple(nodes)


class CrushGraph:
    """``BitDepthRateCore`` as nodes: anti-alias LP, CRUSH, SAMPLE_HOLD, dry bypass.

    The rack low-passes at ``min(rate * 0.45, sr * 0.45)`` with two biquad stages
    (q 0.7071), quantises each sample to ``2^(1 - bits)`` in units of 1.0, and
    holds it at ``min(round(rate), sr)``. ``CRUSH`` is the quantise and
    ``SAMPLE_HOLD`` the hold. ``crush=False`` on the rack copies the input
    through, so the graph keeps a dry path and switches the MIX gains.
    """

    def __init__(self, f, src, out, *, sample_rate):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f
        self.sample_rate = float(sample_rate)

        b_lp1, b_lp2, b_q, b_hold = f.buffer(), f.buffer(), f.buffer(), f.buffer()
        self.n_lp1 = _biquad(f, ag, audiotone, src, b_lp1, audiotone.LOW_PASS, 14400.0, 0.7071)
        self.n_lp2 = _biquad(f, ag, audiotone, b_lp1, b_lp2, audiotone.LOW_PASS, 14400.0, 0.7071)
        self.n_crush = f.add(ag.CRUSH, (b_lp2,), b_q)
        self.n_hold = f.add(ag.SAMPLE_HOLD, (b_q, None), b_hold)
        f.set(self.n_hold, ag.SH_LAG, 0.0)
        self.n_mix = f.add(ag.MIX, (src, b_hold), out)
        f.set(self.n_mix, 0, 1.0)
        f.set(self.n_mix, 1, 0.0)

    def apply(self, *, bits, rate, crush, gain):

        ag = self.ag
        f = self.f
        sr = self.sample_rate
        r = max(4000.0, min(sr * 0.95, float(rate)))
        cutoff = min(r * 0.45, sr * 0.45)
        hold_rate = min(int(round(r)), int(sr))
        f.set(self.n_lp1, ag.BIQUAD_FREQUENCY, cutoff)
        f.set(self.n_lp2, ag.BIQUAD_FREQUENCY, cutoff)
        f.set(self.n_crush, ag.CRUSH_BITS, int(max(1, min(15, int(bits)))))
        f.set(self.n_hold, ag.SH_RATE, float(hold_rate))
        if crush:
            f.set(self.n_mix, 0, 0.0)
            f.set(self.n_mix, 1, gain)
        else:
            f.set(self.n_mix, 0, gain)
            f.set(self.n_mix, 1, 0.0)

    def reset(self, f):
        for node in (self.n_lp1, self.n_lp2, self.n_crush, self.n_hold):
            f.reset(node)


class Cymbal909Graph:
    """The 909 crash and ride: ``MetallicBankCore`` bands through the crusher, then an envelope.

    The high band's envelope is the master: it comes after the crusher, as on the
    original, whose DAC reference follows the envelope, so the reduction stage's
    step shrinks as the sound decays and a quiet tail stays a scaled copy of the
    sound. The other parts (the low band, and the crash's high-passed white noise
    or the ride's 820 Hz pulse bell) go into the crusher under their envelope
    divided by the master's (``relative_decay``), so after the master each part
    falls over its own time, as before.

    The envelopes (1 ms attack, long fall) are each first scanned inside their own
    ``render``, which forces 1.0, so every DECAY velocity is open. A relative
    envelope slower than the master holds its fall for the master's life and then
    stops, so it never keeps the voice awake. ``tune`` moves the crusher's rate,
    the bank, the band-pass centres and the bell together.
    """

    def __init__(self, f, gate, out, *, sample_rate, kind="crash"):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f
        self.kind = kind
        self.sample_rate = float(sample_rate)

        # The kit's shared bank plays at the default tune. A cymbal tuned away from it
        # turns on a bank of its own at its own pitch (switch ``own_bank``, parked
        # otherwise), and the selector ``n_pick`` takes one or the other.
        self.n_pick = None
        b_shared = shared_909_bank(f, ag)
        if b_shared is None:
            self.n_oscs, self.n_sum, b_sum = _pulse_bank(f, ag, MetallicBankGraph.FREQS)
        else:
            own = f.switch("own_bank", False)
            self.n_oscs, self.n_sum, b_own = _pulse_bank(f, ag, MetallicBankGraph.FREQS, own)
            b_sum = f.buffer()
            self.n_pick = f.add(ag.MIX, (b_shared, b_own), b_sum)
            f.set(self.n_pick, 0, 1.0)
            f.set(self.n_pick, 1, 0.0)

        self.n_vels = []
        #: The master envelope, then the low band's and the third part's relative ones.
        self.n_envs = []
        #: The low band's and the third part's VCAs; the high band's gain is ``n_mix`` input 1.
        self.n_vcas = []
        b_low, b_high = f.buffer(), f.buffer()
        self.n_lowf = _biquad(f, ag, audiotone, b_sum, b_low, audiotone.BAND_PASS, 3400.0, 3.0)
        self.n_highf = _biquad(f, ag, audiotone, b_sum, b_high, audiotone.BAND_PASS, 7100.0, 3.0)
        b_master = self._envelope(f, ag, gate)
        shaped = [self._voice(f, ag, gate, b_low), b_high]

        self.n_white = None
        self.n_noise_hp = None
        self.n_bell = None
        if kind == "crash":
            b_white, b_hp = f.buffer(), f.buffer()
            self.n_white = f.add(ag.NOISE, (), b_white)
            f.set(self.n_white, 0, 0.5 * UNIT)
            self.n_noise_hp = _biquad(
                f, ag, audiotone, b_white, b_hp, audiotone.HIGH_PASS, 6000.0, 1.0
            )
            shaped.append(self._voice(f, ag, gate, b_hp))
        else:
            # the ride's bell falls in a tenth of a second, under a tail of seconds
            parts = Parts.of(f)
            g = parts.group()
            b_bell = f.buffer()
            self.n_bell = f.add(ag.OSC, (None, None, None, None), b_bell, group=g)
            f.set(self.n_bell, ag.OSC_WAVEFORM, 2)
            f.set(self.n_bell, ag.OSC_LEVEL, 0.25)
            f.set(self.n_bell, ag.OSC_FREQUENCY, 820.0)
            f.set(self.n_bell, ag.OSC_PULSE_WIDTH, 0.5)
            shaped.append(self._voice(f, ag, gate, b_bell, g))
            parts.close(g, (self.n_envs[-1],))

        b_mix, b_crushed = f.buffer(), f.buffer()
        self.n_mix = f.add(ag.MIX, tuple(shaped), b_mix)
        self.crush = CrushGraph(f, b_mix, b_crushed, sample_rate=sample_rate)
        self.n_master = f.add(ag.VCA, (b_crushed, b_master, None), out)
        f.set(self.n_master, ag.VCA_SELECT, 0.0)
        f.set(self.n_master, ag.VCA_GAIN, 1.0)

    def _envelope(self, f, ag, gate, group=None):
        b_vel, b_env = f.buffer(), f.buffer()
        n_vel = f.add(ag.CONST, (), b_vel, group=group)
        f.set(n_vel, 0, UNIT)
        self.n_vels.append(n_vel)
        self.n_envs.append(f.add(ag.DECAY, (gate, b_vel), b_env, group=group))
        return b_env

    def _voice(self, f, ag, gate, src, group=None):
        b_env, b_out = self._envelope(f, ag, gate, group), f.buffer()
        n_vca = f.add(ag.VCA, (src, b_env, None), b_out, group=group)
        f.set(n_vca, ag.VCA_SELECT, 0.0)
        self.n_vcas.append(n_vca)
        return b_out

    def apply(self, *, tune, bits, crush, accent, velocity, level):
        ag = self.ag
        f = self.f
        sr = self.sample_rate
        v = max(0.0, min(1.0, velocity))
        a = accent
        accent_gain = (1.0 - a) + a * (v**1.85)
        # (low, high, third) fall times and gains; the high band's is the master.
        if self.kind == "crash":
            high_boost = (1.0 - a) + a * (0.5 + 0.9 * v)
            times = CRASH_TIMES
            gains = (0.9, 1.1 * high_boost, 0.45 * high_boost)
        else:
            high_boost = (1.0 - a) + a * (0.6 + 0.7 * v)
            times = RIDE_TIMES
            gains = (0.9, 1.2 * high_boost, 0.5 * high_boost)
        rate = 24000.0 + (tune / 10.0) * 16000.0
        ratio = rate / 32000.0
        for node, freq in zip(self.n_oscs, MetallicBankGraph.FREQS):
            f.set(node, ag.OSC_FREQUENCY, freq * ratio)
        if self.n_pick is not None:
            own = ratio != 1.0
            f.enable("own_bank", own)
            f.set(self.n_pick, 0, 0.0 if own else 1.0)
            f.set(self.n_pick, 1, 1.0 if own else 0.0)
        f.set(self.n_lowf, ag.BIQUAD_FREQUENCY, min(sr * 0.45, 3400.0 * ratio))
        f.set(self.n_highf, ag.BIQUAD_FREQUENCY, min(sr * 0.45, 7100.0 * ratio))
        if self.n_bell is not None:
            f.set(self.n_bell, ag.OSC_FREQUENCY, 820.0 * ratio)
        master = times[1]
        n_master, n_low, n_third = self.n_envs
        self._decay(n_master, master, 0.0)
        for node, t in ((n_low, times[0]), (n_third, times[2])):
            rel = relative_decay(t, master)
            if rel > master:
                # Held at its own fall for the master's life (silent at 2 * master,
                # checked once a block), then gone in a millisecond.
                self._decay(node, 0.001, rel, 2.0 * master + 0.1)
            else:
                self._decay(node, rel, 0.0)
        f.set(self.n_vcas[0], ag.VCA_GAIN, gains[0])
        f.set(self.n_vcas[1], ag.VCA_GAIN, gains[2])
        f.set(self.n_mix, 0, 1.0)
        f.set(self.n_mix, 1, gains[1])
        f.set(self.n_mix, 2, 1.0)
        self.crush.apply(bits=bits, rate=rate, crush=crush, gain=level / 10.0 * accent_gain * 1.25)

    def _decay(self, node, tail, fast, fast_sec=0.0):
        ag = self.ag
        self.f.set(node, ag.DECAY_DECAY, tail)
        self.f.set(node, ag.DECAY_RESTRIKE, tail)
        self.f.set(node, ag.DECAY_FAST, fast)
        self.f.set(node, ag.DECAY_FAST_SEC, fast_sec)

    def reset(self, f):
        nodes = [self.n_sum, self.n_lowf, self.n_highf, self.n_mix, self.n_master]
        nodes += list(self.n_oscs) + self.n_envs + self.n_vcas
        for node in (self.n_white, self.n_noise_hp, self.n_bell, self.n_pick):
            if node is not None:
                nodes.append(node)
        for node in nodes:
            f.reset(node)
        self.crush.reset(f)

    @property
    def noise_nodes(self):
        return (self.n_white,) if self.n_white is not None else ()


class NoiseHatGraph:
    """``NoiseHatCore`` as nodes: white noise, band-pass, high-pass, one DECAY.

    The rack's core triggers inside its own ``render``, so the envelope peaks at
    the strike velocity. The core's ``scale(dst, 2.5)`` is folded into the MIX
    with the module's gain; ``decay_sec`` is the rack's -40 dB time.
    """

    def __init__(self, f, gate, out, *, bp_hz, bp_q, hp_hz):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b_white, b_bp, b_hp, b_shaped = f.buffer(), f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        self.n_white = f.add(ag.NOISE, (), b_white)
        f.set(self.n_white, 0, 0.5 * UNIT)
        self.n_bp = _biquad(f, ag, audiotone, b_white, b_bp, audiotone.BAND_PASS, bp_hz, bp_q)
        self.n_hp = _biquad(f, ag, audiotone, b_bp, b_hp, audiotone.HIGH_PASS, hp_hz, 1.0)
        self.n_vca = f.add(ag.VCA, (b_hp, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_mix = f.add(ag.MIX, (b_shaped,), out)
        f.set(self.n_mix, 0, 2.5)

    def apply(self, *, decay_sec, bp_hz, gain, velocity):
        ag = self.ag
        f = self.f
        d = max(0.005, decay_sec)
        f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        f.set(self.n_env, ag.DECAY_DECAY, d)
        f.set(self.n_env, ag.DECAY_RESTRIKE, d)
        f.set(self.n_bp, ag.BIQUAD_FREQUENCY, bp_hz)
        f.set(self.n_mix, 0, 2.5 * gain)

    def reset(self, f):
        for node in (self.n_env, self.n_white, self.n_bp, self.n_hp, self.n_vca):
            f.reset(node)

    @property
    def noise_nodes(self):
        return (self.n_white,)


class BurstNoiseGraph:
    """A burst table over band-passed white noise: the rack's ``JingleCore`` and ``GuiroCore``.

    ``table`` is ``(seconds, level)`` pairs (levels times velocity). Between
    spikes the envelope falls ``burst_sec`` (1/e) and after the last it falls
    ``tail_sec`` (also 1/e): DECAY takes both to -40 dB, so each is times ``ln 100``.
    ``filters`` are ``(frequency, q)`` band-passes on the same noise, summed.
    ``scale`` is the core's own final ``scale(dst, k)``. The table is written once;
    a hit changes nothing but the velocity.
    """

    def __init__(self, f, gate, out, *, table, burst_sec, tail_sec, filters, scale):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f
        self.scale = scale

        b_vel, b_env, b_white = f.buffer(), f.buffer(), f.buffer()
        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        f.table(self.n_env, table)
        f.set(self.n_env, ag.DECAY_RESTRIKE, burst_sec * LN_100)
        f.set(self.n_env, ag.DECAY_DECAY, tail_sec * LN_100)

        self.n_white = f.add(ag.NOISE, (), b_white)
        f.set(self.n_white, 0, 0.5 * UNIT)
        self.n_filts = []
        bands = []
        for freq, q in filters:
            b_band = f.buffer()
            self.n_filts.append(
                _biquad(f, ag, audiotone, b_white, b_band, audiotone.BAND_PASS, freq, q)
            )
            bands.append(b_band)
        if len(bands) > 1:
            b_sum = f.buffer()
            self.n_sum = f.add(ag.MIX, tuple(bands), b_sum)
            for i in range(len(bands)):
                f.set(self.n_sum, i, 1.0)
        else:
            self.n_sum = None
            b_sum = bands[0]
        b_shaped = f.buffer()
        self.n_vca = f.add(ag.VCA, (b_sum, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_mix = f.add(ag.MIX, (b_shaped,), out)
        f.set(self.n_mix, 0, scale)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        self.f.set(self.n_mix, 0, self.scale * gain)

    def reset(self, f):
        nodes = [self.n_env, self.n_white, self.n_vca] + self.n_filts
        for node in nodes:
            f.reset(node)

    @property
    def noise_nodes(self):
        return (self.n_white,)


class Cowbell78Graph:
    """The Rhythm78 cowbell: two pulse OSCs under a two-stage DECAY, then a band-pass.

    The rack shapes the tones (520 and 780 Hz) before the band-pass at 2400 Hz,
    q 2.5, so the filter rings on through a re-strike. The envelope falls
    ``exp(-1/(sr*0.011))`` for 0.012 s, then reaches -40 dB 0.150 s later. Output
    ``* 2.2``.
    """

    FREQS = (520.0, 780.0)

    def __init__(self, f, gate, out):
        import audiograph as ag
        import audiotone

        self.ag = ag
        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b1, b2, b_sum, b_shaped, b_filt = f.buffer(), f.buffer(), f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        f.set(self.n_env, ag.DECAY_RESTRIKE, 0.150)
        f.set(self.n_env, ag.DECAY_DECAY, 0.150)
        f.set(self.n_env, ag.DECAY_FAST, 0.011 * LN_100)
        f.set(self.n_env, ag.DECAY_FAST_SEC, 0.012)

        self.n_osc1 = f.add(ag.OSC, (None, None, None, None), b1)
        self.n_osc2 = f.add(ag.OSC, (None, None, None, None), b2)
        for node, freq in ((self.n_osc1, self.FREQS[0]), (self.n_osc2, self.FREQS[1])):
            f.set(node, ag.OSC_WAVEFORM, 2)
            f.set(node, ag.OSC_LEVEL, 0.25)
            f.set(node, ag.OSC_FREQUENCY, freq)
            f.set(node, ag.OSC_PULSE_WIDTH, 0.5)
        self.n_sum = f.add(ag.MIX, (b1, b2), b_sum)
        f.set(self.n_sum, 0, 1.0)
        f.set(self.n_sum, 1, 1.0)
        self.n_vca = f.add(ag.VCA, (b_sum, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_filt = _biquad(f, ag, audiotone, b_shaped, b_filt, audiotone.BAND_PASS, 2400.0, 2.5)
        self.n_mix = f.add(ag.MIX, (b_filt,), out)
        f.set(self.n_mix, 0, 2.2)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        self.f.set(self.n_mix, 0, 2.2 * gain)

    def reset(self, f):
        for node in (self.n_osc1, self.n_osc2, self.n_env, self.n_vca, self.n_filt):
            f.reset(node)


class MetalBeat78Graph:
    """The Rhythm78 metal beat: a pulse OSC under a DECAY with a rise, then a high-pass.

    The rack shapes the square at ``FREQ`` before the high-pass at 4 kHz, q 1.5, so
    only the upper harmonics of its edges come through, as a short metal tick.
    Output ``* GAIN``.
    """

    FREQ = 600.0
    DECAY_SEC = 0.080
    RISE_SEC = 0.001
    CUTOFF = 4000.0
    Q = 1.5
    GAIN = 1.9

    def __init__(self, f, gate, out):
        import audiograph as ag
        import audiotone

        self.f = f

        b_vel, b_env = f.buffer(), f.buffer()
        b_osc, b_shaped, b_filt = f.buffer(), f.buffer(), f.buffer()

        self.n_vel = f.add(ag.CONST, (), b_vel)
        self.n_env = f.add(ag.DECAY, (gate, b_vel), b_env)
        f.set(self.n_env, ag.DECAY_RESTRIKE, self.DECAY_SEC)
        f.set(self.n_env, ag.DECAY_DECAY, self.DECAY_SEC)
        f.set(self.n_env, ag.DECAY_RISE, self.RISE_SEC)

        self.n_osc = f.add(ag.OSC, (None, None, None, None), b_osc)
        f.set(self.n_osc, ag.OSC_WAVEFORM, 2)
        f.set(self.n_osc, ag.OSC_LEVEL, 0.25)
        f.set(self.n_osc, ag.OSC_FREQUENCY, self.FREQ)
        f.set(self.n_osc, ag.OSC_PULSE_WIDTH, 0.5)
        self.n_vca = f.add(ag.VCA, (b_osc, b_env, None), b_shaped)
        f.set(self.n_vca, ag.VCA_SELECT, 0.0)
        self.n_filt = _biquad(
            f, ag, audiotone, b_shaped, b_filt, audiotone.HIGH_PASS, self.CUTOFF, self.Q
        )
        self.n_mix = f.add(ag.MIX, (b_filt,), out)
        f.set(self.n_mix, 0, self.GAIN)

    def apply(self, *, gain, velocity):
        self.f.set(self.n_vel, 0, max(0.0, min(1.0, velocity)) * UNIT)
        self.f.set(self.n_mix, 0, self.GAIN * gain)

    def reset(self, f):
        for node in (self.n_osc, self.n_env, self.n_vca, self.n_filt):
            f.reset(node)
