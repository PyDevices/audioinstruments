# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Play a short phrase on a SoundFont bank.

Drums come first, then a piano comes in. The bank is the one
`audioinstruments._rack.soundfont.find_bank()` finds: the file named by
`$SOUNDFONT`, or the first `.sf2` in `Documents/OmniPython/soundfonts` (or
the older `~/soundfonts/`). A bank is never part of
this repository; with none found the script says so and exits.

The piano and the kit are two instruments made with
`audioinstruments._rack.adapter.create()` on one shared pool of voices, and a
`MidiDispatcher` plays them: channel 10 goes to the kit, every other channel
to the piano. The first two bars are drums alone, so any sound there came
through channel 10. The script checks that the drums sound, that the piano
sounds once it comes in, and that nothing clips. The WAV in `wav_exports/` is
the result: listen to it.

Needs: audioinstruments and audiodsp, on a desktop interpreter (CPython or the
unix MicroPython port), and a General MIDI SoundFont bank (`.sf2`) that you
supply. Run it from the repository root.

Run it:

    python examples/soundfont_demo.py
    python examples/soundfont_demo.py bank.sf2 out.wav   # a bank of your choosing, and where to write
    micropython examples/soundfont_demo.py

Tested on: CPython 3.12.3 (audiodsp 0.6.17), and the unix MicroPython port,
v1.30.0-preview built 2026-11-30.
"""

import sys

if "lib" not in sys.path:
    sys.path.insert(0, "lib")
if "examples" not in sys.path:
    sys.path.insert(0, "examples")

import audiocore
import audioinstruments._rack.adapter as adapter
from audioinstruments._rack.midi_dispatch import MidiDispatcher
from audioinstruments._rack.soundfont import Voices, find_bank
from demo_check import Section, feed_sections, in_order, open_wav

# Change these to match your setup.
WAV_PATH = "wav_exports/soundfont_demo.wav"
RATE = 48000
BUFFER = 256
BEAT = 0.5  # 120 bpm
BARS = 8
DRUM_BARS = 2  # drums alone, then the piano joins

KICK, SNARE, HAT = 36, 38, 42
CHORDS = ((48, 64, 67, 72), (45, 60, 64, 69), (41, 60, 65, 69), (43, 59, 62, 67))


def score():
    """(seconds, status, data1, data2) for the phrase, in order."""
    events = []
    for bar in range(BARS):
        t0 = bar * 4 * BEAT
        for beat in range(4):
            t = t0 + beat * BEAT
            if beat in (0, 2):
                events += [(t, 0x99, KICK, 110), (t + 0.1, 0x89, KICK, 0)]
            if beat in (1, 3):
                events += [(t, 0x99, SNARE, 100), (t + 0.1, 0x89, SNARE, 0)]
            for half in (0, 1):
                th = t + half * BEAT / 2
                events += [(th, 0x99, HAT, 70 if half else 90), (th + 0.05, 0x89, HAT, 0)]
        if bar >= DRUM_BARS:
            chord = CHORDS[(bar - DRUM_BARS) % len(CHORDS)]
            for k, note in enumerate(chord * 2):
                t = t0 + k * BEAT / 2
                events += [(t, 0x90, note, 80 + 10 * (k % 2)), (t + BEAT * 0.45, 0x80, note, 0)]
    events = in_order(events, lambda e: e[0])
    return events


def render(bank, wav_path):
    """Stream the phrase to ``wav_path``; meter the drums alone and then the piano."""
    pool = Voices(RATE, 2, voice_count=48)
    piano = adapter.create(RATE, voice="soundfont", bank=bank, voice_pool=pool)
    kit = adapter.create(RATE, voice="soundfont_drums", bank=bank, voice_pool=pool)
    midi = MidiDispatcher(piano, drums=kit)
    events = score()
    seconds = BARS * 4 * BEAT + 1.0
    frames = int(seconds * RATE) // BUFFER * BUFFER
    bounds = [0, int(DRUM_BARS * 4 * BEAT * RATE), frames]
    meters = [Section(RATE), Section(RATE)]
    wav = open_wav(wav_path, RATE, frames * 4)
    k = 0
    for start in range(0, frames, BUFFER):
        while k < len(events) and int(events[k][0] * RATE) < start + BUFFER:
            when, status, data1, data2 = events[k]
            midi.send(status, data1, data2, max(0, int(when * RATE) - start))
            k += 1
        _, data = audiocore.get_buffer(pool.output)
        data = bytes(data)
        if wav is not None:
            wav.write(data)
        feed_sections(data, start, bounds, meters)
    name = piano.preset_name
    piano.deinit()
    kit.deinit()
    pool.deinit()
    if wav is not None:
        wav.close()
        print("wrote %s (%.1f s) from %s" % (wav_path, frames / RATE, bank))
    return meters, name


def main(argv):
    try:
        bank = find_bank(argv[1] if len(argv) > 1 else None)
    except OSError as exc:
        print(exc)
        return 2
    out = argv[2] if len(argv) > 2 else WAV_PATH
    (drums, piano), name = render(bank, out)
    drums_peak, drums_rms = drums.peak, drums.rms()
    piano_peak, piano_rms = piano.peak, piano.rms()
    print("piano preset: %s" % (name,))
    print("drums alone (channel 10): peak %d rms %.0f" % (drums_peak, drums_rms))
    print("with the piano: peak %d rms %.0f" % (piano_peak, piano_rms))
    ok = drums_rms > 300 and piano_rms > drums_rms * 0.8 and piano_peak < 32767
    print("result:", "ok" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
