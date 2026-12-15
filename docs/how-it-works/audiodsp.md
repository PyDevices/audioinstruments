# The rack and audiodsp

The rack depends on [audiodsp](https://github.com/PyDevices/audiodsp), a
port of CircuitPython's audio nodes plus nodes of its own, and on nothing
else beyond numpy or ulab. This page says what the rack runs on audiodsp, what
it keeps in Python and why, and what it would still like audiodsp to have.

## How the two fit together

audiodsp nodes pull signed 16-bit PCM from a source and hand out a block of
their own. The rack's jacks carry blocks of floats, because control voltage,
gates and audio share one scale and get added and multiplied freely. The
`NodeBridge` in `core/bridge.py` joins the two: a looping
`audiocore.RawSample` over an int16 array the size of one block, a
passthrough `audiofilters.Filter` so no node sees the RawSample's
end-of-sample flag, then the nodes. Per block it converts the float input
in, pulls one block from the last node and converts back. With every node's
buffer set to one block, each pull consumes exactly the block written
before it, so the chain is in lockstep with the rack. On MicroPython the
pull goes through `audiopump.pull` and `drain` and allocates nothing.
audiopump has one context, so a `pull()` while a player has the pump running
would replace it and stop the player: while `audiopump.running()`, the bridge
takes `audiocore.get_buffer()` instead, which allocates a buffer per pull.

For nodes that live in `audiograph`, the rack uses `GraphBridge` in the same
file. It writes the inputs, runs a single node and reads back one or two
outputs. The rack needs the graph's spring and two-pole nodes for the instruments
that use them. If either is missing, the import error names it. Overdrive
uses the graph node when available. On builds without it, including
CircuitPython, the rack chains `audiofilters.Distortion` and a high shelf.

Two things decide what can live on audiodsp:

- **Block size.** The CircuitPython-ported effects take a `buffer_size`, so
  they run at the rack's 64 frames. The ladder and oscillator have supported
  that size since audiodsp 0.6.8 and now live at `audiotone.Ladder` and
  `audiovoices.Oscillator`. synthio and the rest of
  audiodsp's own nodes (`audiotone.Waveshaper`, `audiospace.Tank`,
  `audiovoices.Bank`, `audioutility.Multiply`, `audiospace.FeedbackDelay`)
  always hand out 256 frames. `ChunkedBridge` runs those by
  gathering four blocks and pulling once, which costs 256 frames of latency
  and limits their parameters to one move per 256 frames.
- **Control rate.** A node's parameters move once per block; synthio's
  block inputs are evaluated once per block too, never per sample. Anything
  that needs a voltage inside the block (hard sync, linear FM, PWM, a cutoff
  riding a 5 ms envelope) has to be computed where the samples are.

## What runs on audiodsp

| Rack core | audiodsp | Used by |
| --- | --- | --- |
| `OscillatorCore`, the PolyBLEP VCO (saw, pulse, triangle, sine) | `audiovoices.Oscillator` through `OscillatorBridge`: pitch, linear FM, PWM and sync go in as audio and are read per sample; one stereo node gives two waveforms from one phase | Patch2600, Modular100 VCO, Modular55 VCO, StateVariableMono, Duo20, WestCoastSynth, PinMatrix3, MonoOne, HybridMono, Semi32, DrumSynth, PolyrhythmSynth, Acid303 |
| `LadderCore` (transistor, clean, Curtis, diode) | `audiotone.Ladder` reads cutoff CV every sample. The clean preset can put a high-pass biquad in front. With `render(poles=2)` the 12 dB slope still self-oscillates. | Semi32, DrumSynth, PolyrhythmSynth, Modular55 low-pass, Patch2600, Modular100, PinMatrix3, MonoOne and the polyphonic ladder voices |
| Sallen-Key and CMOS filters | `audiograph.TWOPOLE` clips inside the feedback loop | Duo20 and HybridMono |
| `BiquadFilter`, `MultimodeFilter` (LP, HP, notch, BP, and an LP-notch-HP morph) | `synthio.Biquad` inside `audiofilters.Filter`; cutoff and Q move per block | StateVariableMono, ParaphonicSynth, Modular55 high-pass (two in series), the low-pass gates, MacroOscillator's gate, WestCoast0's dynamics |
| `BBDDelayCore` | `audiodelays.Echo` with a low-pass biquad in the feedback path and `freq_shift=True` | ParaphonicSynth |
| `BBDChorusCore` | two `audiospace.FeedbackDelay` lines, one a side, swept per sample by a triangle table in antiphase (256-frame, so 256 frames of latency); optional `audiotone.Biquad` filters in front share that bridge | Poly106 output |
| `EnsembleCore` | three `audiospace.FeedbackDelay` lines in `ChunkedBridge`s (256-frame, so 256 frames of latency), wet only, each swept per sample from a table of a slow and a fast sweep 120 degrees apart; two more bridges (a wire each) carry the dry source, which the on and off switch cross-fades with, and a bypass input, both as late as the lines. The number of lines and each line's rates, phase, side, level and mix are parameters | the string ensemble |
| `ReverbCore` | `audiofreeverb.Freeverb` | PinMatrix3 and GranularProcessor |
| Spring reverb | `audiograph.SPRING` takes a mono send and returns two Freeverb tanks with different room sizes | Patch2600 and its shared stereo return |
| Overdrive | `audiograph.OVERDRIVE` applies soft clipping followed by a high shelf | ParaphonicSynth and PolyA6 |
| `ModalResonatorCore` | `audiovoices.Bank` (256-frame) | ModalResonator models 0 and 2 |
| `StringResonatorCore` | `audiospace.FeedbackDelay` as a tuned, damped loop (256-frame) | ModalResonator model 1 |
| MacroOscillator's chord and virtual-analog models | `synthio.Synthesizer` with four `Note`s (256-frame) | MacroOscillator |

## What stays in Python, and why

| Rack core | Why not a node |
| --- | --- |
| The wave blender (`dsp/oscillator.py`) | Its morph between shapes has no node. |
| The rack's acid filter (`dsp/ladder.py`) | The compiled voice uses `audiograph.ACID`. Its 16-bit wire changes quiet harmonics beyond the accepted tolerances on patches 2 and 5 in the rack. |
| Envelope, function generators, LFO | CV generators that have to land in a float block; synthio's envelope is linear and lives inside a Note. All three are vector code, not loops. |
| Sample and hold, glide, sequencers, RandomSequencer | audiodsp has no clocked sample-and-hold, slew limiter or clock logic (`audiotone.SampleHold` is a rational decimator). Vector code. |
| Wavefolder | `audiotone.Waveshaper` takes an arbitrary curve but is a 256-frame node; `audiofilters.Distortion`'s WAVESHAPE mode is one fixed curve. The fold is three `sin` calls with `out=` (two in the WestCoast0). |
| VCA, mixers, ring modulator | A multiply or a weighted sum of float blocks is cheaper in place than two casts and a node (`audioutility.Multiply` is also 256-frame). |
| Pink noise | No pinking node; Kellet's filter runs per sample. White noise is one `random(out=)` call. |
| Granular engine | `audiodelays.GranularPitchShift` shifts live input; it has no buffer position, size or freeze. |
| MacroOscillator's other six models, the WestCoast0 triangle core | Per-sample phase arithmetic (FM, folding, formants, a kick's pitch drop). |

## What the rack still lacks in audiodsp

The oscillator can still use `PythonOscillatorCore` on an older build or
a block larger than 256 frames. The ladder and graph bridge split larger
blocks into equal parts and keep the same node for every part.

In the order it would help:

1. **A clocked sample-and-hold and a slew limiter** as nodes, so stepped
   and glided CV could be made in C when the CV is audio.
2. **A pull for Python callers that does not copy on CPython.**
   `audiocore.get_buffer` returns fresh bytes per block; `audiocore._borrow`
   does not but is private. MicroPython already has the copy-free
   `audiopump.pull`.
3. **Raw biquad coefficients** on `synthio.Biquad` or `audiotone.Biquad`, so a
   pinking filter or any designed section can run as a node instead of per
   sample.

One more belongs to ulab rather than audiodsp: `clip`, `minimum` and
`maximum` with `out=`. ulab has no cast with `out=` either (`i16[:] = f`
copies through a temporary), but audiodsp's `audioutility.cast_into` does the
float-to-int16 cast in C from 0.6.9.dev2, so the bridge no longer allocates
for it.

## Prior art

The archived [audiocomponents](https://github.com/PyDevices/audiocomponents)
built instruments and effects on the same nodes and was read for technique, not
imported: its West Coast instrument drove a vactrol-style gate from a synthio
envelope and a one-shot LFO; its chorus and vibrato model a clocked
bucket-brigade line, which is where `BBDDelayCore`'s use of `Echo`'s
`freq_shift` comes from; `acoustickit` is a modal synthesizer like ModalResonator's
model 0. The rack depends on audiodsp alone.
