# Changelog

All notable changes to `audioinstruments` are recorded here.

## v0.6.0 (2026-12-28)

- Floors: omnipython 0.10.0 and audiodsp 0.7.0 (#240)
- CI: a Release pull request runs the release check, not the full suite (#238)

## v0.5.6rc9 (2026-12-25)

- packaging: omnipython-audioinstruments names its repository, so About lists it (#236)
- CI: omnipython and audiodsp are floors, not exact pins (#234)
- Docs: get_buffer takes the output alone (#233)

## v0.5.6rc8 (2026-12-18)

- Drums: a bass drum struck again while it rings stacks on the hit, as the rack's does (#231)

## v0.5.6rc7 (2026-12-18)

- Drums: 909 hats run their own metal bank, stopped while silent (#228)
- Drums: 909 and electronic_drums5 kicks restart their sine on each strike (#227)
- Rhythm808: every bass drum hit sounds the same, and reset() starts over (#224)
- Roadmap: Tonewheel3 with Rhythm808 on an ESP32-S31 over Bluetooth (#222)

## v0.5.6rc6 (2026-12-16)

- audioinstruments: build and test against audiodsp 0.6.21rc7 (#220)
- tests: four threads build different instruments on first use (#219)
- audioinstruments: build and test against audiodsp 0.6.21rc6 (#218)
- Tonewheel3: mute the percussion oscillator at its source (#217)
- rack: read complete audio blocks with one argument (#216)
- rack: take the component contract from audiocomponent (#210)
- PolyA6: render on CircuitPython (#213)
- rack: use audiodev.pump for playback and offline rendering (#211)
- rack: Spring, two-pole, ladder and overdrive cores run on the graph's nodes (#209)
- Drum machines: reduce the compiled size of all four kits (#208)

## v0.5.6rc5 (2026-12-14)

- instruments: run on audiodsp's five new modules (#206)
- Pianos: share the electric and reed output stage (#205)
- Drum machines: share the voice jack declarations (#204)
- Drum machines: share graph velocity callbacks (#203)
- Synth voices: share the stereo DC output stage (#202)
- Synth voices: share seed and time-slider helpers (#201)
- Presets: share patch table construction across 26 voices (#200)
- DSP: load rack cores when a voice needs them (#199)
- MicroPython: measure the compiled instrument package (#198)

## v0.5.6rc4 (2026-12-11)

- panel_view: the instrument panel is applibs.ui.controls.instrument_panel now (#196)

## v0.5.6rc3 (2026-12-10)

- panel_view: Panel checks its imports first and names what is missing (#194)

## v0.5.6rc2 (2026-12-10)

- panel_view: take the shared controls from applibs.ui.controls (#191)
- Roadmap: a smaller library, one import path per module (#192)
- examples: start LVGL with appdev.lvgl.start() (#190)

## v0.5.6rc1 (2026-12-09)


## v0.5.6.dev1 (2026-12-09)

- SoundFont: a note-on does less work in the interpreter (#187)
- Release workflows: wait until the library index records each release (#186)

## v0.5.6.dev0 (2026-12-07)

- SoundFont: zero a sample's unread part without copying the zeros (#184)
- soundfont: a note costs less interpreter time and sounds the same (#183)
- soundfont: closing a bank whose card was remounted closes all of it (#180)
- soundfont, graph: a park that timed out no longer leaves the pump parked (#181)
- soundfont: banks keep playing after the card is mounted again (#179)

## v0.5.5 (2026-12-04)

- CI: test against audiodsp 0.6.19 (#177)
- soundfont: find banks in the folders the apps keep SoundFonts in (#176)

## v0.5.4 (2026-12-02)

- CI: test against audiodsp 0.6.18 (#174)

## v0.5.4.dev2 (2026-11-30)

- Instrument.filter_oversample: run the ladder filters at 1x to hold more notes on a board (#172)
- ROADMAP: every play_audio movement live on a board (#171)

## v0.5.4.dev1 (2026-11-30)

- hmi_board: the panels' level meters move while the pump plays the rack (#169)
- examples: play_audio and hmi_board play live on a board's audio pump (#166)
- examples: summaries under 72 characters, poly_render docstring complete (#165)
- examples: board runs for hmi_instrument and the LVGL panel (#164)
- examples: the demos run on MicroPython, and the vocoder demo speaks (#162)
- examples: one style across the examples, and a simpletest that writes a WAV (#161)

## v0.5.4.dev0 (2026-11-30)

- SoundFont: a chord of new notes no longer stalls its step on a board (#157)

## v0.5.3 (2026-11-26)

- CI: test against audiodsp 0.6.17 (#155)

## v0.5.3rc1 (2026-11-25)

- CI: test against audiodsp 0.6.17rc1 (#153)

## v0.5.3.dev6 (2026-11-25)

- SoundFont: a bank frozen into the firmware plays in place from flash (#151)
- SoundFont: the sample arena takes smaller buffers when the heap has no big block (#150)
- Roadmap: a SoundFont frozen into the firmware, played in place from flash
- SoundFont: a new note doesn't wait for a slow card, and reads go to sounding notes first (#147)
- Roadmap: notes queued ahead and played on their audio frame
- rhythm909: the hats, crash and ride ring from one metal bank (#146)
- Drum kits: a voice's click, noise and bell stop running once they end (#145)
- create(): a kit whose graph doesn't fit is built once, on the ring (#143)
- Rhythm909: crash and ride tails fade out whole instead of breaking up (#142)
- SoundFont: on a board a slow card no longer holds a note-on for seconds
- Rhythm909: the hats reduce before their envelope, so tails stay whole
- vocoder330: drop a note about a filter bug that is fixed
- pump_swap: the overflow check reads the low half of the status word
- Drum kits: a kit builds with about 60% fewer heap blocks

## v0.5.3.dev5 (2026-11-23)

- Instruments: parked kits cost nothing on the pump, and pads park with no note-off (#135)

## v0.5.3.dev4 (2026-11-22)

- SoundFont: no collection while the pump is parked for a voice flush (#132)

## v0.5.3.dev3 (2026-11-18)

- Live patch change: a held batch lands with the new patch (#128)
- BiquadFilter: stacked stages work on CircuitPython (#127)
- Vocoder330: the band filters no longer have an offset tracker (#125)

## v0.5.3.dev2 (2026-11-17)

- SoundFont: a preset is worked out when it is selected, not by its first note (#123)

## v0.5.3.dev1 (2026-11-17)

- Drum machines: a pad struck again is heard when two fill() turns have no block between (#120)
- CI: audiodsp 0.6.16, the final release on PyPI (#118)

## v0.5.2 (2026-11-17)

- Install: audiodsp comes from PyPI (#116)

## v0.5.2.dev7 (2026-11-17)

- Publishing: pre-releases reach PyPI as well as finals (#114)
- CI: the tests run on every core, a full run in about ten minutes (#113)
- Prepare release: the release PR carries the regenerated faces (#112)

## 0.5.2.dev6

- The package ships type stubs, so editors and type checkers see real types for every instrument and the rack.
- The docs have a page per instrument and an index to find them.
- The distribution is named `omnipython-audioinstruments`, and the `PYDEVICES_*` settings are now `OMNIPYTHON_*`, with no fallback to the old names. 0.5.2.dev5 carried this rename, its docs and the two fixes below, and its changelog entry was never written.
- A note played outside a callback no longer hangs with `fill()` on MicroPython: a scheduled `fill()` or voice-count change that lands between two steps of a note call now waits its turn instead of waiting for itself forever.
- An arpeggiator, and PolyA6 patch changes that set only what differs.

## 0.5.2.dev4

- A patch change on a graph instrument is faster: each graph handler runs once per change instead of once a knob, each fragment compiles once, and no collection runs while the pump is parked. On an ESP32-P4 a cable change on the Patch2600 drops from about 880 ms to 380 ms, on the Duo20 from 460 to 180 ms and on the Acid303 from 180 to 20 ms. Renders are byte-equal to before.
- Every wheel carries `audioinstruments/catalog.json`: each instrument's names, kind, categories, macros, patches and kit keys, for a DAW or MIDI host. `tools/make_faces.py` writes it beside the faces.
- The docs say which instrument plays on which chip, with timings from one board of each family.

## 0.5.2.dev3

- The SoundFont instruments have `bend_range` (semitones, 2.0 by default) and `tuning` (semitones, 0.0 by default): a host can set how far the pitch bend moves a note, or tune every note, while it sounds. `reset()` puts them back.

## 0.5.2.dev2

- The SoundFont instruments play Control Change 7 (Volume) and 11 (Expression), on the square law General MIDI modules use: a value of 64 is 12 dB down, and the two multiply. Both used to be dropped, so a part's volume had no effect except through the Volume macro. They start at 127, and `reset()` puts them back.
- The SoundFont instruments no longer need ulab: `create("soundfont", ...)` goes straight to the sampler, and `audioinstruments._rack` loads its core names on first use. A board without ulab, such as a classic ESP32 build, can now play a General MIDI bank.

## 0.5.2.dev1

The same changes as 0.5.2.dev0, whose packages never published.

## 0.5.2.dev0

- Patch2600: the reverb knob works when the patch is played as a voice, on the shared spring.
- Drum kits refuse a voice count other than their number of sounds.

## 0.5.1

The final of the 0.5.1 pre-releases below. It requires audiodsp 0.6.13.

## 0.5.1.dev4

- Acid303 has twelve patches, from Squelch and Screamer to Sub Thump and Zap, and
  `examples/acid303_demo.py` plays them. They accent a note struck hard and slide a note
  played over another. Init is as it was, except that a key now sounds at its own pitch:
  the `tuning` knob comes up at 261.6 Hz rather than 65.41, two octaves higher. A rack that
  relies on the old pitch sets `tuning` itself, as a sequencer line would.
- Duo20 has twelve patches, from Screaming Lead and Resonant Bass to Ring Bell and
  Wind, and `examples/duo20_demo.py` plays them. Patch 0 is the Init patch as it was.
- HybridMono has twelve patches, from Buzz Bass and Fifth Lead to Wah Bass and Slow Pad,
  and `examples/hybrid_mono_demo.py` plays them. Patch 0 is the Init patch as it was.
- Patch2600 has twelve patches, from Fat Bass and Sync Lead to Ring Bell and Laser Zap, two of
  them with a cable plugged, and `examples/patch2600_demo.py` plays them. Patch 0 is the Init
  patch as it was.
- StateVariableMono has twelve patches, from Fat Bass and Brass Stab to Notch Pad and
  Squelch Zap, and `examples/state_variable_mono_demo.py` plays them. Patch 0 is the Init
  patch as it was.
- StateVariableMono's eleven patches after Init are about 5 dB louder, to sit with the other
  module voices.
- StateVariableMono's fast filter sweeps open as fast on the graph as on the rack, by setting
  audiodsp's new `BIQUAD_RAMP` to one frame on its filters. Every patch's sound moves a little on
  the graph, Init included, and most on the fast sweeps of Fat Bass, Brass Stab, Nasal Reed, Wobble Bass
  and Squelch Zap. An audiodsp without the option plays as before.
- MonoOne has twelve patches, from Fat Bass and Sync Lead to Metal Bell and Wind,
  and `examples/mono_one_demo.py` plays them. Patch 0 is the Init patch as it was.
- WestCoastSynth has twelve patches, from Soft Ping and Water Drops to Glass Chime and Wandering Fold,
  and `examples/west_coast_synth_demo.py` plays them. Patch 0 is the Init patch as it was. A cable
  from its random voltage to the timbre now compiles on the graph.
- A module played as a voice can declare its patches in `PRESETS`: the parameters
  each sets, on both engines, and any cables it plugs. Only a change of cables
  compiles the graph again, once, and a held note plays on through it.

## 0.5.1.dev3

- The drum kits play at one level: Rhythm808, Rhythm909, Rhythm606 and Rhythm78 come up to
  where ElectronicDrums5 already was, a hard kick about 6 dB under full scale at velocity 100.
- ElectronicDrums5 has a closed hi-hat, an open hi-hat and a cymbal on keys 42, 46 and 49,
  which brings it to eight voices. The two hats cut each other. The five drum channels
  sound as they did.
- Rhythm78 has a metal beat on key 55, with a `mb_level` knob, which brings it to fifteen
  voices. Its sound table in the docs now matches the keys and knobs it has.

## 0.5.1.dev2

- A PolyA6 voice on a plain patch costs less than half as much on the graph: the parts
  the patch leaves off stop running, and the pink noise stops while no voice reads it.
- On `output="graph"` an instrument's pool stops at 24 voices unless you ask for
  more. The 49-key organs and strings shared groups, so a key ran a neighbour's
  nodes too and one note cost a third more; String Ensemble on an ESP32-P4 now
  plays with its idle cost down 40%, where it starved the speaker before.
- Poly106 compiles to a graph at up to 16 voices, from 10: its sub and noise share
  one switch, and a graph has 32 to share out.
- Vocoder330's mic is off when fresh, so a board's audio pump can play the
  instrument. Before, the built-in talker rendered in Python on the app's core
  and the sound stuttered with no note held. The vocoder patches are silent
  until they have a voice: set `mic_source` to `"test"` or call `attach_mic()`,
  on an instrument made with `output="ring"`. On `output="graph"` both raise
  `ValueError`.
- Vocoder330 skips the choir, the vibrato and the direct mic while nothing plays
  them, about 45% of its cost with no key down on the fresh patch.

## 0.5.1.dev1

- `audioinstruments.panel_view` lays out the control panel for an instrument
  from the shared controls. Without them it still loads, and `build()` raises
  `ImportError`.
- The Python that runs around a compiled graph each block is 60-72% smaller on
  the Poly106, CompactOrgan, StringEnsemble and Tonewheel3, and allocates nothing
  in `PolyMidiCV` and the voice mix. Renders are byte-identical.
- A held note's Python on a compiled graph is smaller again: at six notes the
  PolyA6 hook takes 88% less time, the Poly80's 76%, the Poly8's 50%, the
  StateVariableMono's 89%, and a WestCoastSynth with its generators at rest
  almost none. Renders are byte-identical.
- Every instrument on the rack now compiles to one `audiograph` graph:
  `create(name, 48000).engine` is `"graph"` for all of them. The drum
  machines, the pianos and organs, the Poly80, the StringEnsemble, the
  Vocoder330 and the rest join the synths that already did. The SoundFont
  players are not racks.
- A pool of more than 32 voices shares graph groups, two or three voices to a
  group, so the StringEnsemble's 49 keys fit.
- A pool's buses compile to `MIX` chains.
- `Fragment.fed(jack)`: a module can render an output in Python each block and
  feed it into the graph, as the Vocoder330's mic does. An attached graph
  refuses such a module.
- `docs/how-it-works/performance.md` has block times for six instruments on an ESP32-P4.

## 0.5.1.dev0

- `audioinstruments.panel`: wrap an instrument in the adapter a control panel
  edits through, with macros, patches, bypass, reload and MIDI changes that
  reach the panel. See [docs/guides/panel.md](https://github.com/PyDevices/audioinstruments/blob/main/docs/guides/panel.md).
- `Semi32`: the sustain switch now holds at 0.9 instead of 0.70, which the
  exponential VCA put 15 dB under the attack. With the switch off nothing changes.
- `mono_one`: the Init patch now holds a note at full level. Its amplifier
  sustain was 0.5, which the exponential VCA puts 30 dB under the attack, so a
  held note all but vanished. A patch that sets `amp_sustain` itself sounds as
  before.
- `duo20`, `hybrid_mono`, `state_variable_mono`, `patch2600` and the rack's
  `ParaphonicSynth` had the same fault at 14 to 29 dB: their amplifier
  envelope's sustain now defaults to 0.9 (0.8 on `hybrid_mono`), so a held note
  stays close to its attack. On `hybrid_mono` the same envelope drives the
  filter, so a held note is brighter too. A patch that sets its sustain sounds
  as before.

## 0.5.0

The first release from this repository. It replaces the `audioinstruments`
that was published from PyDevices/audiocomponents up to 0.4.x: a new set of
instruments, not an update of the old ones.

- Every instrument is a patch of modules on a virtual rack, rendered a block
  at a time on [audiodsp](https://github.com/PyDevices/audiodsp), on CPython
  and on MicroPython-compatible firmware.
- Create one by name: `audioinstruments.create("poly106", 48000)`.
  `audioinstruments.ALL`, `MELODIC`, `DRUM_MACHINES` and `SAMPLERS` list them,
  and each instrument's module holds its macros and patches.
- Drum machines list their pads in `NOTE_MAP`.
- The rack is `audioinstruments._rack`, private: instruments are the public
  surface, and the rack's modules and jacks may change between releases.
- Published as `omnipython-audioinstruments`; the import name is still
  `audioinstruments`, and the MIP package is still `audioinstruments`.
