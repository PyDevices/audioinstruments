# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Play a chord on the Poly106 and save it as a WAV file.

Creates the Poly106 polyphonic synthesizer, holds a C major chord for one
second, lets it ring out, and writes what it rendered to a WAV file you can
play. The program prints the loudest sample it rendered and the file's size.

Needs: audioinstruments and audiodsp, on a desktop interpreter: CPython with
numpy installed, or the unix MicroPython port built with audiodsp. Run it from
the repository root, where `lib` sits.

Run it:

    python examples/audioinstruments_simpletest.py
    micropython examples/audioinstruments_simpletest.py

Tested on: not yet run.
"""

import array
import struct
import sys

if "lib" not in sys.path:
    sys.path.insert(0, "lib")

import audiocore
import audioinstruments

# Change these to match your setup.
INSTRUMENT = "poly106"  # any name audioinstruments.create() knows
CHORD = (60, 64, 67)  # MIDI note numbers held together
HOLD_BLOCKS = 188  # blocks of 256 frames the chord is held (about 1 s)
RELEASE_BLOCKS = 47  # blocks rendered after the keys are released (about 0.25 s)
FILENAME = "audioinstruments_simpletest.wav"
RATE = 48000

# Press the keys on a new instrument, then render a block at a time, letting
# the keys go after a second so the release is part of the file.
inst = audioinstruments.create(INSTRUMENT, RATE, block_size=256)
pcm = bytearray()
for block in range(HOLD_BLOCKS + RELEASE_BLOCKS):
    if block == 0:
        for note in CHORD:
            inst.note_on(note, 100)
    elif block == HOLD_BLOCKS:
        for note in CHORD:
            inst.note_off(note)
    inst.fill()
    _, data = audiocore.get_buffer(inst.output, False, 0)
    pcm += bytes(data)
inst.deinit()

# Write a 16-bit stereo WAV: a 44-byte header, then the samples.
header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
header += struct.pack("<IHHIIHH", 16, 1, 2, RATE, RATE * 4, 4, 16)
header += b"data" + struct.pack("<I", len(pcm))
with open(FILENAME, "wb") as f:
    f.write(header + pcm)

# Report what was rendered.
loudest = max(abs(s) for s in array.array("h", pcm))
print("%s: %d bytes, loudest sample %d" % (FILENAME, len(header) + len(pcm), loudest))
