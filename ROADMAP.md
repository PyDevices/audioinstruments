# Roadmap

audioinstruments is a set of playable instruments, each a patch of modules
on a virtual rack, rendered a block at a time on audiodsp.

## Size

- A much smaller library with every instrument kept: shared voice code for each
  family, tables as data files read in place, and a core that every build
  carries, with the instruments installed by family.
- A minimum audiodsp version, so the per-sample Python paths kept for older
  firmware go. Firmware below that minimum no longer runs the instruments.

## On a board

- More notes before stealing: PolyA6, Vocoder330, String Ensemble and Compact
  Organ hold one to three on an ESP32-P4. Lower each voice's cost, and give
  back what a board lost, such as Vocoder330's patches with no mic.
- Tonewheel3 and Rhythm808 together on an ESP32-S31 over Bluetooth. Four
  organ voices fit there; the drums on top need about 1.5 times the speed,
  from 256-frame graph runs that sound the same and less per-block overhead.
- Patch changes short enough to use mid-phrase. One that plugs other cables
  still takes 115 to 380 ms on an ESP32-P4 for most monosynths and the
  Patch2600, while the screen and MIDI input wait.
- Live output with the block deadline measured: the conversion to PCM and the
  device write in `examples/play_audio.py`, timed against the block budget
  and written up in `docs/how-it-works/performance.md`.
- Every movement of `examples/play_audio.py` live on a board. Twelve of its
  twenty use modules with no graph form yet (the Modular100 set, Semi32,
  DrumSynth, GranularProcessor and others), so they render only to a WAV.

## Sound

- Fast filter sweeps on the Poly80, Poly106 and Poly6, using audiodsp's
  `BIQUAD_RAMP`, which closes the gap on the StateVariableMono.
- Feedback cables without the block delay, where a loop is short: modules in
  a loop run at a smaller sub-block when all of them are Python cores, and
  `rack.late_cables` says so.

## Playing and sequencing

- More polyphony: a pool that grows past the voices it was built with, and
  one pool shared by several instruments.
- A tempo that follows the host's transport in `audioinstruments._rack.adapter`.
- Notes queued ahead and played on their audio frame, so a sequencer's timing
  holds while the app is busy (a screen redraw, a view change) instead of
  landing up to a redraw late.

## Library

- A few short examples; the 34 `*_demo.py` renders move to the tests.
- `arpeggiator`, `midi_cc`, `midi_dispatch` and `sequencer` each import from one
  place, and the second path goes.
- One component contract, shared with audioeffects, with a typed stub to write
  against.
