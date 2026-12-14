# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""A polyphonic rack as an audio component.

``create()`` returns an ``Instrument``: an audio component, the contract
audioeffects' effects answer too, so a host written for one drives the other.
MIDI goes in through ``note_on()``, ``note_off()``, ``pitch_bend()`` and
``control_change()``, which feed a ``PolyMidiCV``; the voices run in a rack;
and ``output`` is something audiodsp can pull, so ``audio_out.play(inst.output)``
and a plugin's sidecar take it as they take any other instrument.

    import audioinstruments._rack.adapter as adapter

    inst = adapter.create(48000, voice="mono_one", voices=8)
    audio_out.play(inst.output)
    inst.note_on(60, 100)

``voice`` names one of the single-module voices in ``ALL``, or is a
``VoicePatch`` you wrote. ``voices`` is how many notes sound at once and is
settable while they play, up to ``max_voices``. ``inst.voice_pool`` is the
``VoicePool`` underneath.

How ``output`` is pulled depends on the interpreter. On CPython it is an
object audiodsp's pull calls into, and the rack renders inside the pull. A
MicroPython build's audio nodes are native code and cannot call back into
Python, so there ``output`` is an ``audiopump.Ring`` and you call
``inst.fill()`` from a timer, every 10 to 20 ms, to keep it topped up.
``fill()`` is a harmless no-op on CPython, so one loop serves both.

With ``output="graph"`` a patch compiled to a graph is played by whatever
pulls it: ``output`` is the ``audiograph.Graph`` itself, so on a board whose
audio pump has a core of its own the whole patch renders there. ``fill()``
then renders nothing; call it once a turn of your loop and it applies what
changed (notes, knobs, voices going quiet) to the graph as one batch at the
top of a block. A note lands at the next block after the turn that played it.
"""

from .core.poly import VoicePool
from .core.rack import Rack
from .core.signal import BRIDGE_SCALE, ULAB, create_buffer, np

try:
    from _thread import allocate_lock as _allocate_lock
    from _thread import get_ident as _get_ident
except ImportError:  # a build without threads
    _allocate_lock = None

#: The most voices a pump plays unless asked for more. Past what has groups of its own, voices
#: share them, and a key that sounds runs a neighbour's nodes as well.
PUMP_VOICES = 24

#: Single-module voices ``create(voice=...)`` accepts: the module, the jack
#: its pitch goes into, the jack its gate goes into, and the jack its audio
#: leaves from.
_MODULE_VOICES = {
    "acid303": ("Acid303", "pitch_in", "gate_in", "audio_out"),
    "duo20": ("Duo20", "kybd_cv", "kybd_gate", "vca_out"),
    "mono_one": ("MonoOne", "kybd_cv", "kybd_gate", "vca_out"),
    "state_variable_mono": ("StateVariableMono", "kybd_cv", "kybd_gate", "vca_out"),
    "patch2600": ("Patch2600", "kybd_cv", "kybd_gate", "vca_out"),
    "hybrid_mono": ("HybridMono", "kybd_cv", "kybd_gate", "vca_out"),
    "west_coast_synth": ("WestCoastSynth", "kybd_cv", "kybd_gate", "lpg2_out"),
}

#: Single-module voices that play one note at a time, as the machine did.
_MONO_MODULE_VOICES = ("acid303",)

#: Instruments built from several modules, with presets: the name, the
#: submodule of ``audioinstruments._rack.instruments`` and the ``VoicePatch`` class in it.
_PATCH_VOICES = {
    "bass_pedals": ("bass_pedals", "BassPedals"),
    "clavichord": ("clavichord", "Clavichord"),
    "combo_organ": ("combo_organ", "ComboOrgan"),
    "compact_organ": ("compact_organ", "CompactOrgan"),
    "duosynth": ("duosynth", "DuoSynth"),
    "electric_grand70": ("electric_grand70", "ElectricGrand70"),
    "electric_piano": ("electric_piano", "ElectricPiano"),
    "electronic_drums5": ("electronic_drums5", "ElectronicDrums5"),
    "mono101": ("mono101", "Mono101"),
    "mono_synth": ("mono_synth", "MonoSynth"),
    "poly106": ("poly106", "Poly106"),
    "poly5": ("poly5", "Poly5"),
    "poly6": ("poly6", "Poly6"),
    "poly8": ("poly8", "Poly8"),
    "poly80": ("poly80", "Poly80"),
    "polya6": ("polya6", "PolyA6"),
    "polyxa": ("polyxa", "PolyXa"),
    "reed_piano": ("reed_piano", "ReedPiano"),
    "reed_piano200a": ("reed_piano200a", "ReedPiano200A"),
    "rhythm606": ("rhythm606", "Rhythm606"),
    "rhythm78": ("rhythm78", "Rhythm78"),
    "rhythm808": ("rhythm808", "Rhythm808"),
    "rhythm909": ("rhythm909", "Rhythm909"),
    "string_ensemble": ("string_ensemble", "StringEnsemble"),
    "tonewheel3": ("tonewheel3", "Tonewheel3"),
    "vocoder330": ("vocoder330", "Vocoder330"),
}

#: Instruments that play recorded samples through `audiovoices.Sampler` and have
#: no rack: a SoundFont bank's melodic presets, and its kits. Each is a module
#: of ``audioinstruments._rack`` with its own ``create()``; they take ``bank=``, ``voices=`` and
#: ``voice_pool=`` where the rack voices take the options of ``Instrument``.
SAMPLERS = ("soundfont", "soundfont_drums")

#: The voices ``create(voice=name)`` can build without a patch of your own.
ALL = tuple(sorted(list(_MODULE_VOICES) + list(_PATCH_VOICES) + list(SAMPLERS)))

#: A float of 1.0 is 10 V; the rack's blocks are written to PCM at 27000 per
#: 1.0, the scale the demo movements use.
PCM_SCALE = 27000.0

#: Audio the pull hands back is 16-bit signed, as audiodsp's nodes are.
BITS_PER_SAMPLE = 16

_MORE_DATA = 1


class _NoLock:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def mine(self):
        return False

    def run(self, fn, *args):
        fn(*args)


class _Lock:
    """The adapter's lock, safe against a callback on the thread that holds it.

    A scheduled callback (a timer's ``fill()``, a governor setting
    ``voices``) can run on the thread that is part way through a note call,
    between two of its bytecodes. A plain lock would wait for itself there
    forever. This one lets its own thread in again, and `run` holds a change
    that arrives that way until the outer call lets go, so a note or a voice
    count never lands half way through another.
    """

    def __init__(self):
        self._lock = _allocate_lock()
        self._owner = None
        self._depth = 0
        self._later = []

    def __enter__(self):
        me = _get_ident()
        if self._owner != me:
            self._lock.acquire()
            self._owner = me
        self._depth += 1
        return self

    def __exit__(self, *exc):
        if self._depth == 1:
            later = self._later
            try:
                while later:
                    fn, args = later.pop(0)
                    fn(*args)
            finally:
                del later[:]
                self._owner = None
                self._depth = 0
                self._lock.release()
        else:
            self._depth -= 1
        return False

    def mine(self):
        """True when this thread holds the lock: the caller is a callback inside it."""
        return self._depth > 0 and self._owner == _get_ident()

    def run(self, fn, *args):
        """``fn(*args)`` under the lock, or when the outer call lets go if this thread holds it."""
        if self.mine():
            self._later.append((fn, args))
            return
        with self:
            fn(*args)


def _lock():
    return _Lock() if _allocate_lock is not None else _NoLock()


class VoicePatch:
    """What an Instrument plays: one voice's modules and the macros over them.

    Subclass it, or use ``ModuleVoice`` for a single module. ``build(voice)``
    installs the voice's modules with ``voice.add()``, patches them with
    ``voice.connect()`` from ``voice.pitch``, ``voice.gate`` and
    ``voice.velocity``, and returns the OutputJack that carries the audio.
    ``build_shared(rack, left, right)`` builds the section after the voices,
    once, and returns the two jacks that go to the master. A patch with
    ``BUSES`` gets a fourth argument, ``buses`` (see ``BUSES``). ``set_macro``
    moves macro ``index`` to ``norm`` (0..1) in every voice.

    A monophonic patch sets ``MONO = True`` and ``VOICES = 1``. Its one voice
    never steals or fades: ``voice.pitch``, ``voice.gate`` and
    ``voice.velocity`` carry the line (last-note priority unless the player
    chooses another), and ``voice.trig``, ``voice.legato`` and ``voice.note``
    say when a note starts, whether it was played legato and what its pitch
    is before the bend, for a portamento (``dsp.glide.GlideCore``).
    """

    NAME = "voice"
    #: The name a host shows, ``NAME`` when None.
    DISPLAY_NAME = None
    CATEGORIES = ("Synth",)
    VENDOR = "PyDevices"
    #: True for a monophonic patch: ``create()`` builds one voice and refuses more.
    MONO = False
    #: How many voices ``create()`` builds when it is not told.
    VOICES = 8
    #: Frames the patch delays its sound by (a chorus or a look-ahead).
    LATENCY_SAMPLES = 0
    #: Names of mono buses beside the main jack. ``build(voice)`` sends a jack to one
    #: with ``voice.bus(name, jack)`` and ``build_shared`` gets a fourth argument, a
    #: dict from each name to the jack carrying that bus's sum.
    BUSES = ()
    MACRO_LABELS = ()
    #: {index: "UNIPOLAR" | "BIPOLAR" | "TOGGLE"}, one per macro.
    MACRO_MODES = {}
    #: {index: (name, macro values 0..127)}; patch 0 is the sound a fresh
    #: instrument makes.
    PATCHES = {0: ("Init", ())}

    def build(self, voice):
        raise NotImplementedError

    def build_global(self, rack, midi):
        """Modules every voice reads that exist once (one LFO for all), built first."""
        pass

    def build_shared(self, rack, left, right):
        return left, right

    def apply_patch(self, pool, index):
        """Set what patch ``index`` sets beyond its macros. ``program_change`` calls it."""
        pass

    def set_macro(self, pool, index, norm):
        pass


class ModuleVoice(VoicePatch):
    """One module as a voice, with the module's own macros and patches.

    Patch 0 is the module's defaults, called "Init". A module with ``PRESETS``
    (see ``Module``) has those as its patches too. A change of patch resets every
    parameter the new patch doesn't name, and plugs and pulls the cables the two
    patches differ by. Only a change of cables compiles the graph again.
    """

    def __init__(self, name):
        try:
            module_name, self._pitch, self._gate, self._audio = _MODULE_VOICES[name]
        except KeyError:
            raise ValueError(
                "unknown voice %r; the built-in voices are %s" % (name, ", ".join(ALL))
            ) from None
        from .modules import get_module_class

        self.NAME = name
        if name in _MONO_MODULE_VOICES:
            self.MONO = True
            self.VOICES = 1
        self._cls = get_module_class(module_name)
        self.MACRO_LABELS = tuple(self._cls.MACRO_LABELS)
        self.DISPLAY_NAME = self._cls.DISPLAY_NAME
        self.MACRO_MODES = dict(self._cls.MACRO_MODES)
        probe = self._cls("probe")
        # what the module starts from as a voice, where that differs from the panel
        for param, value in getattr(self._cls, "VOICE_PARAMS", {}).items():
            probe.set_param(param, value)
        self._shared = None
        defaults = tuple(
            int(round(probe.get_macro(i) * 127.0)) for i in range(len(self.MACRO_LABELS))
        )
        self.PATCHES = {0: ("Init", defaults)}
        self._presets = self._cls.PRESETS
        self._cables = ()  # the jacks the patch that is up has plugged
        self._defaults = tuple(probe.params.items())
        fresh = dict(self._defaults)
        for index in range(1, len(self._presets)):
            name, controls = self._presets[index][:2]
            for param, value in controls.items():
                probe.set_param(param, value)
            # not rounded: a macro is a coarse step on a wide knob, and a patch's tuning is exact
            self.PATCHES[index] = (
                name,
                tuple(probe.get_macro(i) * 127.0 for i in range(len(self.MACRO_LABELS))),
            )
            for param in controls:
                probe.set_param(param, fresh[param])

    def build(self, voice):
        module = voice.add(self._cls, "synth")
        voice.connect(voice.pitch, module.inputs[self._pitch])
        voice.connect(voice.gate, module.inputs[self._gate])
        return module.outputs[self._audio]

    def build_shared(self, rack, left, right):
        """The module's ``VOICE_SHARED`` section, if it names one: a module after the voices'
        mix, built once, and the parameters of the voice that it takes over."""
        shared = getattr(self._cls, "VOICE_SHARED", None)
        if shared is None:
            return left, right
        from .modules import get_module_class

        name, params = shared
        module = rack.add_module(
            get_module_class(name)(
                "shared", sample_rate=rack.sample_rate, block_size=rack.block_size
            )
        )
        for param in params:
            module.set_param(param, getattr(self._cls, "VOICE_PARAMS", {}).get(param, 0.0))
        rack.connect(left, module.left_in)
        rack.connect(right, module.right_in)
        self._shared = (module, params)
        return module.left_out, module.right_out

    def _sync_shared(self, pool):
        """Hand the shared section the voices' value of each parameter it takes over."""
        if self._shared is None:
            return
        module, params = self._shared
        voices = pool.modules("synth")
        if not voices:
            return
        for param in params:
            value = voices[0].params[param]
            if module.params[param] != value:
                module.set_param(param, value)

    def set_macro(self, pool, index, norm):
        pool.set_macro("synth", index, norm)
        self._sync_shared(pool)

    def set_control(self, pool, name, value):
        """Set one of the module's parameters in every voice, in its own units."""
        pool.set_param("synth", name, value)
        self._sync_shared(pool)

    def apply_patch(self, pool, index):
        if not self._presets:
            return
        controls = self._presets[index][1]
        modules = pool.modules("synth")
        for name, fresh in self._defaults:
            value = controls.get(name, fresh)
            for module in modules:
                # one knob can run a handler that writes a dozen graph parameters
                if module.params[name] != value:
                    module.set_param(name, value)
        self._sync_shared(pool)

    def cables_differ(self, index):
        """True when patch ``index`` plugs other cables than the patch that is up."""
        return self._cables != self._wanted(index)

    def _wanted(self, index):
        preset = self._presets[index] if self._presets else ()
        return preset[2] if len(preset) > 2 else ()

    def plug_patch(self, pool, index):
        """Pull the cables of the patch that is up and plug those of patch ``index``."""
        wanted = self._wanted(index)
        for voice in pool.voices:
            module = voice.modules.get("synth")
            if module is None:
                continue
            for _, into in self._cables:
                pool.rack.disconnect(module.inputs[into])
            for out, into in wanted:
                # "voice.legato" is a jack of the voice's own line, not of the module
                source = (
                    getattr(voice, out[6:]) if out.startswith("voice.") else module.outputs[out]
                )
                pool.rack.connect(source, module.inputs[into])
        self._cables = wanted


def voice_patch(name):
    """The ``VoicePatch`` that ``create(voice=name)`` plays, built fresh."""
    entry = _PATCH_VOICES.get(name)
    if entry is None:
        return ModuleVoice(name)
    submodule, cls = entry
    module = __import__("audioinstruments._rack.instruments." + submodule, None, None, (cls,))
    return getattr(module, cls)()


def _positive_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("%s must be a positive integer" % name)
    return value


def _kit_voices(patch, sounds, count):
    """Refuse a voice count on a drum kit other than its number of sounds."""
    if sounds is not None and count != sounds:
        raise ValueError(
            "%s is a drum kit: its %d voices are its %d sounds, one each, so voices "
            "must be %d (a sound that isn't playing costs nothing)"
            % (patch.NAME, sounds, sounds, sounds)
        )


def _midi_value(value, name, high=127):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer from 0 through %d" % (name, high))
    if not 0 <= value <= high:
        raise ValueError("%s must be from 0 through %d" % (name, high))
    return value


def _channel(value):
    return _midi_value(value, "channel", 15)


def _note_id(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < -1:
        raise ValueError("note_id must be -1 or a non-negative integer")
    return value


def _sample_position(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("sample_position must be a non-negative integer")
    return value


def _bounded_midi(value):
    return min(127.0, max(0.0, float(value)))


class _PullSource:
    """The object audiodsp pulls on CPython: the rack renders inside the pull."""

    def __init__(self, instrument):
        self._instrument = instrument
        self.sample_rate = instrument._sample_rate
        self.channel_count = instrument._channel_count
        self.bits_per_sample = BITS_PER_SAMPLE
        self.samples_signed = True

    def _reset_buffer(self, single_channel_output=False, audio_channel=0):
        pass

    def _get_buffer(self, single_channel_output=False, audio_channel=0):
        inst = self._instrument
        if inst is None:
            return 0, memoryview(b"")
        return _MORE_DATA, inst._pull()

    def deinit(self):
        self._instrument = None


def _pull_is_native_only():
    """True on a build whose audio nodes only pull native objects (MicroPython)."""
    try:
        import audiocore
    except ImportError:
        return False

    class _Probe:
        sample_rate = 48000
        channel_count = 1
        bits_per_sample = 16
        samples_signed = True

        def _reset_buffer(self, single_channel_output=False, audio_channel=0):
            pass

        def _get_buffer(self, single_channel_output=False, audio_channel=0):
            return 0, memoryview(b"")

    try:
        audiocore.reset_buffer(_Probe())
    except (TypeError, AttributeError):
        return True
    return False


#: The pad keys a kit fills from its nearest neighbour, as ``soundfont_drums`` does.
PAD_LOW = 36
PAD_HIGH = 51


def kit_pads(patch, pad_map=None, strict_pads=False):
    """The key-to-voice table a kit's pool plays from, or None for a keyboard
    patch (one without ``PADS``). See ``Instrument`` for ``pad_map`` and
    ``strict_pads``."""
    from ._component import pad_table

    own = getattr(patch, "PADS", None)
    if own is None:
        if pad_map is not None or strict_pads:
            raise ValueError("pad_map and strict_pads are for a drum kit")
        return None
    own = dict(pad_table(own))
    override = pad_table((), pad_map, strict_pads)  # checks the pair of options
    if strict_pads:
        return own
    if pad_map is not None:
        return {key: own[target] for key, target in override.items() if target in own}
    table = dict(own)
    for key in range(PAD_LOW, PAD_HIGH + 1):
        if key in table:
            continue
        for distance in range(1, PAD_HIGH - PAD_LOW + 1):
            near = [k for k in (key - distance, key + distance) if PAD_LOW <= k <= PAD_HIGH]
            hit = [k for k in near if k in own]
            if hit:
                table[key] = own[hit[0]]
                break
    return table


class Instrument:
    """A live polyphonic instrument implementing the audio component API.

    Build it with ``create()``. The options are ``voice`` (a name in
    ``ALL`` or a ``VoicePatch``), ``voices`` (notes at once: the patch's ``VOICES``,
    8 unless it says), ``max_voices``
    (the most ``voices`` can be raised to, default ``voices``), ``unison``
    (voices per note, with ``unison_detune`` in semitones and
    ``unison_spread`` of stereo width), ``steal`` (``"oldest"``, ``"lowest"``,
    ``"highest"`` or ``"none"``), ``order`` (which voice a new note takes
    first: ``"free"``, ``"cycle"`` or ``"reuse"``), ``level`` (the voice mix, 0.5),
    ``block_size`` (rack block in frames, 128), ``buffer_frames`` (frames one
    pull hands back, 256), ``output`` (``"auto"``, ``"pull"``, ``"ring"`` or
    ``"graph"``, which needs the graph engine) and ``ring_blocks`` (how many
    buffers the ring holds, 6).

    ``engine`` says how the rack renders. ``"graph"`` compiles it to one
    ``audiograph`` graph (``audioinstruments._rack.core.graph``) and renders each block with
    one C call; ``"rack"`` runs the modules in Python; ``"auto"``, the
    default, takes the graph where the build has ``audiograph`` and every
    module in the rack has a fragment, and the rack otherwise. ``engine``
    on the instrument says which you got.

    A monophonic patch (``MONO = True``) takes ``priority`` (``"last"``,
    ``"low"``, ``"high"`` or ``"duo"``: which held key sounds, or the lowest and the
    highest together) and ``retrigger`` (a
    ``trig`` pulse on every key, not only the first), both settable on the
    instrument while it plays. It refuses ``voices`` or ``max_voices`` above
    1 and ``unison``, and the other patches refuse ``priority`` and
    ``retrigger``.

    A drum kit (a patch with ``PADS``, the ``(key, voice)`` pairs it answers)
    has one voice per sound and ``voices`` is how many sounds it has, so it
    refuses any other count, at ``create()`` and when set: fewer would silence
    the sounds past it, and a sound that isn't playing costs nothing. Each
    other pad key from 36 to 51 sounds the nearest key the kit has, the
    lower on a tie, as ``soundfont_drums`` does. ``strict_pads=True`` turns
    that off, so the kit answers only its own keys; ``pad_map=`` (a dict or
    ``(key, key)`` pairs) replaces it with your own table, each key sounding
    the kit key it names. The two cannot be combined.
    """

    def __init__(
        self,
        sample_rate,
        channel_count=2,
        transport=None,
        voice="mono_one",
        voices=None,
        max_voices=None,
        unison=1,
        unison_detune=0.1,
        unison_spread=0.5,
        steal="oldest",
        order="free",
        level=0.5,
        block_size=128,
        buffer_frames=256,
        output="auto",
        ring_blocks=6,
        priority="last",
        retrigger=False,
        engine="auto",
        pad_map=None,
        strict_pads=False,
        _ring_if_no_graph=False,
    ):
        sample_rate = _positive_int(sample_rate, "sample_rate")
        if channel_count not in (1, 2) or isinstance(channel_count, bool):
            raise ValueError("channel_count must be 1 or 2")
        if engine not in ("auto", "rack", "graph"):
            raise ValueError('engine must be "auto", "rack" or "graph"')
        block_size = _positive_int(block_size, "block_size")
        buffer_frames = _positive_int(buffer_frames, "buffer_frames")
        if buffer_frames % block_size:
            raise ValueError(
                "buffer_frames must be a whole number of blocks (block_size=%d)" % block_size
            )
        if output not in ("auto", "pull", "ring", "graph"):
            raise ValueError('output must be "auto", "pull", "ring" or "graph"')
        if output == "graph" and engine == "rack":
            raise ValueError('output="graph" needs engine="graph" or "auto"')
        self.patch = voice_patch(voice) if isinstance(voice, str) else voice
        # From audioinstruments.create(): the graph where the patch compiles,
        # else the ring with the rack already built, rather than a second
        # build when memory is short. A patch the graph would give fewer
        # voices than the ring refuses here, before anything is built.
        if (
            _ring_if_no_graph
            and output == "graph"
            and voices is None
            and getattr(self.patch, "VOICES", 8) > PUMP_VOICES
        ):
            raise ValueError("%s has more voices than the graph plays" % self.patch.NAME)
        self._pads = kit_pads(self.patch, pad_map, strict_pads)
        self._strict_pads = bool(strict_pads)
        asked = voices
        if voices is None:
            voices = getattr(self.patch, "VOICES", 8)
            if output == "graph":
                voices = min(voices, PUMP_VOICES)
        voices = _positive_int(voices, "voices")
        self._kit_sounds = getattr(self.patch, "VOICES", None) if self._pads is not None else None
        if asked is not None:
            _kit_voices(self.patch, self._kit_sounds, voices)
        mono = bool(getattr(self.patch, "MONO", False))
        if mono and (voices > 1 or (max_voices or 1) > 1 or unison > 1):
            raise ValueError(
                "%s is monophonic: voices, max_voices and unison must be 1" % self.patch.NAME
            )
        self._mono = mono
        self._sample_rate = sample_rate
        self._channel_count = channel_count
        self._deinited = False
        self.transport = transport if transport is not None else _static_transport
        self._lock = _lock()
        self._events = []
        self._event_seq = 0
        self._macro_values = [0.0] * len(self.patch.MACRO_LABELS)
        self._patch_index = None

        self.rack = Rack(sample_rate=sample_rate, block_size=block_size)
        self._pool = VoicePool(
            self.rack,
            self.patch.build,
            voices=voices,
            max_voices=max_voices,
            unison=unison,
            steal=steal,
            order=order,
            unison_detune=unison_detune,
            unison_spread=unison_spread,
            build_shared=self.patch.build_shared,
            build_global=getattr(self.patch, "build_global", None),
            mono=mono,
            priority=priority,
            retrigger=retrigger,
            buses=getattr(self.patch, "BUSES", ()),
            pads=self._pads,
            chokes=getattr(self.patch, "CHOKE", ()),
        )
        self._pool.mix.set_param("level", level)
        self._midi = self._pool.midi
        self._compiled = None
        if engine != "rack":
            self._compile(engine)

        self._block_size = block_size
        self._blocks = buffer_frames // block_size
        self._frame_bytes = 2 * channel_count
        self._buffer_frames = buffer_frames
        self._slot = 0
        self._slots = []
        self._conv = create_buffer(block_size)
        for _ in range(2):
            raw = bytearray(buffer_frames * self._frame_bytes)
            self._slots.append((raw, self._block_views(raw)))
        if output == "auto":
            output = "ring" if _pull_is_native_only() else "pull"
        self._ring = None
        self._attached = False
        self._due = False  # a patch change waits for its recompile (attached)
        if output == "graph" and self._compiled is None and _ring_if_no_graph:
            output = "ring"
        if output == "graph":
            if self._compiled is None:
                raise ValueError(
                    'output="graph" needs the patch compiled to a graph, and this one'
                    " renders on the rack"
                )
            self._output = self._compiled.attach()
            self._attached = True
        elif output == "ring":
            import audiopump

            self._ring = audiopump.Ring(
                sample_rate=sample_rate,
                channel_count=channel_count,
                frames=buffer_frames,
                capacity=_positive_int(ring_blocks, "ring_blocks"),
            )
            self._output = self._ring
        else:
            self._output = _PullSource(self)
        self.program_change(0)

    def _compile(self, engine):
        """The rack as one graph, when the build and the patch allow it."""
        if not graph_available():
            if engine == "graph":
                raise ImportError("engine='graph' needs audiograph, which this build does not have")
            return
        # A patch sets COMPILES = False when some of its sounds need a node
        # audiograph lacks; "auto" then keeps it on the rack, "graph" still compiles.
        if engine == "auto" and (
            not getattr(self.patch, "COMPILES", True)
            or any(module.fragment is None for module in self.rack.modules)
        ):
            return  # a module without a fragment: the rack renders
        from .core.graph import TooManyGroups, compile_rack

        try:
            compiled = compile_rack(
                self.rack,
                groups=[voice.members for voice in self._pool.voices],
                scale=PCM_SCALE / BRIDGE_SCALE,
                channel_count=self._channel_count,
            )
        except (MemoryError, TooManyGroups):
            if engine == "graph":
                raise
            return  # no room for the graph's tables or groups: the rack renders
        if compiled.rack_side and engine == "auto":
            compiled.deinit()  # a module without a fragment: the rack renders
            return
        self._compiled = compiled

    def _block_views(self, raw):
        """For each block of a buffer: the int16 views its left and right go into."""
        pcm = np.frombuffer(raw, dtype=np.int16)
        views = []
        step = self._channel_count
        size = self._block_size
        for k in range(self._blocks):
            block = pcm[k * size * step : (k + 1) * size * step]
            if step == 2:
                views.append((block[0::2], block[1::2]))
            else:
                views.append((block, None))
        return views

    # -- the component surface ------------------------------------------------------

    def _check_live(self):
        if self._deinited:
            raise RuntimeError("instrument has been deinitialized")

    @property
    def engine(self):
        """``"graph"`` when the rack is compiled to one ``audiograph`` graph, else ``"rack"``."""
        return "rack" if self._compiled is None else "graph"

    @property
    def awake(self):
        """How many voices are being rendered now."""
        self._check_live()
        return self._pool.awake

    @property
    def output(self):
        """What audiodsp pulls. Stable for the life of the instrument."""
        self._check_live()
        return self._output

    @property
    def sample_rate(self):
        self._check_live()
        return self._sample_rate

    @property
    def channel_count(self):
        self._check_live()
        return self._channel_count

    @property
    def latency_samples(self):
        """Frames the patch delays its sound by (a chorus adds some); 0 for most,
        and 0 for a graph, whose nodes run at the block."""
        self._check_live()
        if self._compiled is not None:
            return 0
        return getattr(self.patch, "LATENCY_SAMPLES", 0)

    @property
    def tail_samples(self):
        """None: how long a release rings depends on the patch."""
        self._check_live()
        return None

    @property
    def capabilities(self):
        self._check_live()
        return (
            "monophonic" if self._mono else "polyphonic",
            "pitch_bend",
            "control_change",
            "channel_pressure",
            "poly_pressure",
        )

    @property
    def patch_index(self):
        self._check_live()
        return self._patch_index

    @property
    def macro_labels(self):
        return tuple(self.patch.MACRO_LABELS)

    @property
    def patches(self):
        return self.patch.PATCHES

    @property
    def voices(self):
        """How many notes can sound at once. Set it while notes play."""
        self._check_live()
        return self._pool.voice_count

    @voices.setter
    def voices(self, count):
        self._check_live()
        count = _positive_int(count, "voices")
        if self._mono and count != 1:
            raise ValueError("%s is monophonic: it has one voice" % self.patch.NAME)
        _kit_voices(self.patch, self._kit_sounds, count)
        self._lock.run(setattr, self._pool, "voice_count", count)

    @property
    def filter_oversample(self):
        """How many times a sample the voices' ladder filters run: 2, as built, or 1.

        At 1 a ladder costs about half as much, which buys voices on a small
        board, and a bright, resonant patch picks up some aliasing in its top
        octave. It needs the graph engine. Set it while notes play.
        """
        self._check_live()
        factor = getattr(self.rack, "filter_oversample", None)
        return 2 if factor is None else factor

    @filter_oversample.setter
    def filter_oversample(self, factor):
        self._check_live()
        if factor not in (1, 2) or isinstance(factor, bool):
            raise ValueError("filter_oversample must be 1 or 2")
        if self._compiled is None:
            raise ValueError("filter_oversample needs the graph engine")
        self.rack.filter_oversample = factor
        self._lock.run(self._compiled.set_filter_oversample, factor)

    @property
    def priority(self):
        """Which held key sounds on a monophonic instrument (``"last"``, ``"low"``, ``"high"``, ``"duo"``)."""
        self._check_live()
        return self._pool.priority

    @priority.setter
    def priority(self, priority):
        self._check_live()
        self._lock.run(setattr, self._pool, "priority", priority)

    @property
    def retrigger(self):
        """True when every key on a monophonic instrument pulses ``trig``."""
        self._check_live()
        return self._pool.retrigger

    @retrigger.setter
    def retrigger(self, on):
        self._check_live()
        self._lock.run(setattr, self._pool, "retrigger", on)

    @property
    def pads(self):
        """A drum kit's table from each key it answers to its voice; None for a keyboard."""
        return None if self._pads is None else dict(self._pads)

    @property
    def strict_pads(self):
        """True when a kit answers only its own keys, with no nearest-pad fill."""
        return self._strict_pads

    @property
    def voice_pool(self):
        """The ``VoicePool`` this instrument plays on."""
        self._check_live()
        return self._pool

    @property
    def refused(self):
        """Notes dropped because every voice was held and ``steal`` is ``"none"``."""
        self._check_live()
        return self._pool.alloc.dropped

    @property
    def schedulable(self):
        """False: notes cannot be queued on an ``audiopump.Events`` yet, and on an
        attached graph a note lands at the block after the turn that played it."""
        self._check_live()
        return False

    def scheduled(self, q, frame, tokens=None):
        self._check_live()
        raise RuntimeError("this instrument cannot be scheduled")

    def at(self, q, frame):
        self._check_live()
        raise RuntimeError("this instrument cannot be scheduled")

    # -- MIDI -------------------------------------------------------------------------

    def _at(self, sample_position, fn, *args):
        """Run ``fn(*args)`` now, or at the block that frame ``sample_position`` falls in."""
        self._lock.run(self._at_locked, sample_position, fn, args)

    def _at_locked(self, sample_position, fn, args):
        if sample_position == 0:
            if self._attached:
                self._compiled.settle()
            fn(*args)
        else:
            self._event_seq += 1
            self._events.append([sample_position, self._event_seq, fn, args])

    def note_on(self, pitch, velocity=127, detune=0.0, channel=0, note_id=-1, sample_position=0):
        """Play ``pitch`` at ``velocity`` (0-127). A zero velocity releases."""
        self._check_live()
        pitch = _midi_value(pitch, "pitch")
        velocity = _midi_value(velocity, "velocity")
        channel = _channel(channel)
        note_id = _note_id(note_id)
        detune = float(detune)
        sample_position = _sample_position(sample_position)
        if velocity == 0:
            self._at(sample_position, self._midi.note_off, pitch, channel, note_id)
        else:
            self._at(sample_position, self._midi.note_on, pitch, velocity, detune, channel, note_id)

    def note_off(self, pitch, channel=0, note_id=-1, sample_position=0):
        self._check_live()
        pitch = _midi_value(pitch, "pitch")
        self._at(
            _sample_position(sample_position),
            self._midi.note_off,
            pitch,
            _channel(channel),
            _note_id(note_id),
        )

    def all_notes_off(self):
        self._check_live()
        with self._lock:
            self._midi.all_notes_off()

    def pitch_bend(self, value, channel=0, sample_position=0):
        self._check_live()
        value = _midi_value(value, "pitch bend", 16383)
        _channel(channel)
        self._at(
            _sample_position(sample_position), self._midi.pitch_bend, (value - 8192.0) / 8192.0
        )

    def control_change(self, controller, value, channel=0, sample_position=0):
        self._check_live()
        controller = _midi_value(controller, "controller")
        value = int(round(_bounded_midi(value)))
        _channel(channel)
        self._at(_sample_position(sample_position), self._midi.control_change, controller, value)

    def channel_pressure(self, value, channel=0, sample_position=0):
        """Pressure on the whole keyboard, 0-127. The ``press`` jacks carry it."""
        self._check_live()
        value = int(round(_bounded_midi(value)))
        _channel(channel)
        self._at(_sample_position(sample_position), self._midi.channel_pressure, value)

    def poly_pressure(self, pitch, value, channel=0, note_id=-1, sample_position=0):
        """Pressure on one held key, 0-127: that key's voice's ``press`` jack carries it."""
        self._check_live()
        pitch = _midi_value(pitch, "pitch")
        value = int(round(_bounded_midi(value)))
        channel = _channel(channel)
        note_id = _note_id(note_id)
        self._at(
            _sample_position(sample_position),
            self._midi.poly_pressure,
            pitch,
            value,
            channel,
            note_id,
        )

    # -- macros and patches ---------------------------------------------------------

    def hold(self):
        """With ``output="graph"``, start a batch: every change made until
        ``commit()`` lands on the same block. Batches nest; without an
        attached graph this does nothing. ``program_change()``, ``set_macro()``
        and ``reset()`` hold their own changes together already; hold around a
        run of knob moves from a panel so they land as one."""
        if self._attached:
            with self._lock:
                self._compiled.hold()

    def commit(self):
        """End the batch ``hold()`` started."""
        if self._attached:
            with self._lock:
                self._compiled.commit()

    def _macro_index(self, index):
        if isinstance(index, bool) or not isinstance(index, int):
            raise IndexError("macro index must be an integer")
        if not 0 <= index < len(self._macro_values):
            raise IndexError(
                "instrument has %d macros; no index %d" % (len(self._macro_values), index)
            )
        return index

    def _apply_macro(self, index, value):
        self._macro_values[index] = value
        self.patch.set_macro(self._pool, index, value / 127.0)

    def set_macro(self, index, value, channel=0, note_id=-1, sample_position=0):
        """Move macro ``index`` to ``value`` on the MIDI scale (0-127, floats welcome)."""
        self._check_live()
        index = self._macro_index(index)
        value = _bounded_midi(value) if value == value else 0.0
        _channel(channel)
        _note_id(note_id)
        self._patch_index = None
        self.hold()
        try:
            self._at(_sample_position(sample_position), self._apply_macro, index, value)
        finally:
            self.commit()

    def get_macro(self, index):
        self._check_live()
        return self._macro_values[self._macro_index(index)]

    def program_change(self, index, channel=0, note_id=-1, sample_position=0):
        self._check_live()
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError("program index must be a non-negative integer")
        _channel(channel)
        _note_id(note_id)
        sample_position = _sample_position(sample_position)
        patch = self.patch.PATCHES.get(index)
        if patch is None:
            return
        apply_patch = getattr(self.patch, "apply_patch", None)
        self.hold()
        try:
            self._at(sample_position, self._set_patch, apply_patch, index, patch[1])
            # after the knobs, so the graph is compiled once, with them where they will be
            if hasattr(self.patch, "plug_patch"):
                self._at(sample_position, self._replug, index)
                if self._due:
                    with self._lock:
                        self._recompile()
        finally:
            self.commit()
        self._patch_index = index

    def _set_patch(self, apply_patch, index, macros):
        """Set patch ``index``'s parameters and macros. On a graph, each handler they
        reach runs once, after the last of them, not once for every parameter."""
        compiled = self._compiled
        if compiled is not None:
            compiled.gather()
        try:
            if apply_patch is not None:
                apply_patch(self._pool, index)
            for macro_index, macro_value in enumerate(macros):
                self._apply_macro(macro_index, float(macro_value))
        finally:
            if compiled is not None:
                compiled.release()

    def _replug(self, index):
        """Change to patch ``index``'s cables, if they differ; that swaps in a new graph."""
        if self.patch.cables_differ(index):
            self._swap(self.patch.plug_patch, (self._pool, index))

    def transport_changed(self):
        """Nothing in the voices follows tempo yet."""
        self._check_live()

    def reset(self):
        """Every note off and parked, every module's state cleared, patch 0."""
        self._check_live()
        self.hold()
        try:
            with self._lock:
                del self._events[:]
                self._pool.reset()
                self.rack.reset()
        finally:
            self.commit()
        self.program_change(0)

    def deinit(self):
        if self._deinited:
            return
        with self._lock:
            self._deinited = True
            del self._events[:]
            if self._compiled is not None:
                self._compiled.deinit()
                self._compiled = None
            self.rack.disconnect_all()
        if self._attached:
            self._output.deinit()  # stop whatever pulls it first, or it stops on a fault
        elif isinstance(self._output, _PullSource):
            self._output.deinit()
        elif self._ring is not None:
            self._ring.deinit()
        self._output = None
        self._ring = None

    # -- changing the patch while it plays ----------------------------------------------

    def connect(self, source, dest, sample_position=0):
        """Plug a cable from ``source`` to ``dest`` (jacks, or names such as
        ``"vcf.cv"``) while the instrument plays. On a graph the patch is
        compiled again beside the running one and swapped in at the block
        ``sample_position`` falls in, with every voice, envelope and filter
        carrying on where it was. On a graph the audio pump plays, every change
        made in one turn lands together, on the block after the turn."""
        self._live(sample_position, self.rack.connect, source, dest)

    def disconnect(self, dest, sample_position=0):
        """Pull the cable into ``dest`` (the jack, its name or the cable) while
        the instrument plays, as ``connect()`` plugs one."""
        self._live(sample_position, self.rack.disconnect, dest)

    def add_module(self, module, sample_position=0):
        """Install ``module`` in the rack while the instrument plays. Patch its
        cables with ``connect()``; until then it sits unpatched. It runs in no
        voice: it is always on, as a shared effect is."""
        self._live(sample_position, self.rack.add_module, module)

    def remove_module(self, module, sample_position=0):
        """Take ``module`` and its cables out of the rack while the instrument plays."""
        self._live(sample_position, self.rack.remove_module, module)

    def _live(self, sample_position, change, *args):
        self._check_live()
        self._at(_sample_position(sample_position), self._swap, change, args)
        if self._due:
            with self._lock:
                self._recompile()

    def _swap(self, change, args):
        """Change the rack, then compile it beside the running graph and swap that in.
        On an attached graph the recompile waits for the end of the turn, so a
        turn's changes land on one block whether or not the patch changed."""
        change(*args)
        if self._compiled is not None:
            if self._attached:
                self._due = True
            else:
                self._recompile()

    def _recompile(self):
        self._due = False
        self._compiled = self._compiled.recompile(
            groups=[voice.members for voice in self._pool.voices]
        )

    # -- rendering ----------------------------------------------------------------------

    def _run_events(self, frames):
        """Apply the events that fall in the next ``frames`` frames, in time order."""
        due = [e for e in self._events if e[0] < frames]
        if due:
            due.sort(key=lambda e: (e[0], e[1]))
            self._events = [e for e in self._events if e[0] >= frames]
            for e in due:
                e[2](*e[3])
        for e in self._events:
            e[0] -= frames

    def _render(self, raw, views):
        """Render one buffer's blocks into ``raw`` (through ``views``, a pair of
        int16 views per block, when the rack renders; the graph writes ``raw``)."""
        rack = self.rack
        size = self._block_size
        if self._compiled is not None:
            for k in range(self._blocks):
                if self._events:
                    self._run_events(size)
                # read each block: an event may have swapped in a recompiled graph
                self._compiled.step(raw, k)
            return
        conv = self._conv
        mono = self._channel_count == 1
        for left_view, right_view in views:
            if self._events:
                self._run_events(size)
            rack.step()
            left = rack.output_buffer_left
            right = rack.output_buffer_right
            if mono:
                if ULAB:
                    left_view[:] = np.clip(
                        (left + right) * (PCM_SCALE * 0.5), -PCM_SCALE, PCM_SCALE
                    )
                else:
                    np.add(left, right, out=conv)
                    conv *= PCM_SCALE * 0.5
                    np.clip(conv, -PCM_SCALE, PCM_SCALE, out=conv)
                    left_view[:] = conv
            elif ULAB:
                left_view[:] = np.clip(left * PCM_SCALE, -PCM_SCALE, PCM_SCALE)
                right_view[:] = np.clip(right * PCM_SCALE, -PCM_SCALE, PCM_SCALE)
            else:
                np.multiply(left, PCM_SCALE, out=conv)
                np.clip(conv, -PCM_SCALE, PCM_SCALE, out=conv)
                left_view[:] = conv
                np.multiply(right, PCM_SCALE, out=conv)
                np.clip(conv, -PCM_SCALE, PCM_SCALE, out=conv)
                right_view[:] = conv

    def _pull(self):
        """One buffer of interleaved int16 PCM; the two buffers take turns."""
        if self._deinited:
            return memoryview(b"")
        raw, views = self._slots[self._slot]
        self._slot ^= 1
        with self._lock:
            self._render(raw, views)
        return memoryview(raw)

    def fill(self):
        """Top the ring up with rendered audio; returns the buffers written.

        It fills the room the ring has when you call it and returns, even when
        the patch renders slower than real time and the ring has drained again
        by then; the audio then underruns rather than the call never ending.
        Call it from a timer on a build whose output is a ring (MicroPython).
        On CPython the pull renders and this does nothing. With
        ``output="graph"`` it is one turn of the graph's Python side (see the
        module's docstring) and returns how many blocks the graph has moved on.
        """
        self._check_live()
        if self._lock.mine():
            # A timer's turn inside a note call on this thread: the next turn does it.
            return 0
        if self._attached:
            with self._lock:
                blocks = self._compiled.control(self._run_events if self._events else None)
                if self._due:
                    self._recompile()
                return blocks
        ring = self._ring
        if ring is None:
            return 0
        raw, views = self._slots[0]
        # Fill the room there is now, once. A patch that renders slower than
        # real time never catches a ring that drains while it renders, so
        # looping until the ring is full would never return.
        blocks = ring.space() // len(raw)
        left = blocks
        while left > 0:
            with self._lock:
                self._render(raw, views)
            ring.write(raw)
            left -= 1
        return blocks


def graph_available():
    """True when this build has ``audiograph``, so a rack can compile to a graph."""
    try:
        import audiograph  # noqa: F401
    except ImportError:
        return False
    return True


def _static_transport():
    return (False, 0.0, 120.0, 4, 4)


def create(sample_rate, channel_count=2, transport=None, **options):
    """A live polyphonic instrument. See ``Instrument`` for the options.

    ``voice="soundfont"`` and ``voice="soundfont_drums"`` build the sampler
    instruments instead, with the options of ``audioinstruments._rack.soundfont.create`` and
    ``audioinstruments._rack.soundfont_drums.create``: ``bank``, ``voices``, ``voice_pool``
    (and ``pad_map`` and ``strict_pads`` for the kit).

    ``engine`` picks how a patch is rendered: ``"rack"`` runs its modules in
    Python, ``"graph"`` compiles the rack to one ``audiograph`` graph and
    renders each block with one C call (and raises where the build has no
    ``audiograph``), and ``"auto"``, the default, takes the graph where the
    build has ``audiograph`` and every module of the patch has a graph
    fragment, the rack everywhere else. ``inst.engine`` says which you got.
    """
    engine = options.pop("engine", "auto")
    if engine not in ("auto", "rack", "graph"):
        raise ValueError('engine must be "auto", "rack" or "graph"')
    voice = options.get("voice")
    if isinstance(voice, str) and voice in SAMPLERS:
        del options["voice"]
        module = __import__("audioinstruments._rack." + voice, None, None, ("create",))
        return module.create(
            sample_rate, channel_count=channel_count, transport=transport, **options
        )
    return Instrument(
        sample_rate, channel_count=channel_count, transport=transport, engine=engine, **options
    )


__all__ = ("ALL", "Instrument", "ModuleVoice", "SAMPLERS", "VoicePatch", "create", "voice_patch")
