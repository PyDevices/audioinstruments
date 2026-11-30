# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Open a modular rack's front panels over Wi-Fi and on the board's screen.

Builds a Modular55 patch (two VCOs, the ladder low-pass, the envelope and the
VCA), plays it, and loops the pattern. It serves panels on a TCP port, so a
phone opens `http://<board>:9000/`, and opens the LVGL panel on the board's own
display over the in-process transport. The screen and the phone follow each
other through the device: turn a knob on one and the other moves.

On a board with the audio pump the rack is compiled to one graph that the pump
renders on its own thread, and the loop only fires the notes and serves the
panels; a cable or module change compiles the graph again. Every five seconds
it prints what the pump spends on a block and how many blocks the output
starved. The panels' level meters read the graph's peaks there, between
turns, so metering adds nothing to the pump's blocks. A patch with a module
that has no graph form can't go on the pump: the program says which module,
and the rack then renders in Python, which a board may not keep up with. On a
desktop the rack renders in Python into `board_config.pcm_out`, and the
five-second line gives the cost of a block.

Needs: a board with audio output and a display, set up in board_config, and
firmware built with audioinstruments, audiograph, the audio pump, hmilink and
lvgl. Copy the `rackview` folder from `examples/` to the board's `/lib`. On a
desktop it needs the unix MicroPython port built with those modules.

Run it:

    mcuctl run examples/hmi_board.py

Add `-d <port>` when more than one board is attached. The program runs until
you stop it.

Tested on: the unix MicroPython port, v1.30.0-preview built 2026-11-30, with
SDL's dummy video and audio drivers; and on a Waveshare
ESP32-P4-WIFI6-Touch-LCD-4B, OmniPython firmware v1.30.0-preview.322 with
audioinstruments from this repository, on the audio pump with the LVGL panel
open.
"""

import gc
import struct
import sys
import time

if "/lib" not in sys.path:
    sys.path.append("/lib")

import hmilink  # noqa: E402
from audioinstruments._rack import (  # noqa: E402
    MidiCVModule,
    Modular55Envelope,
    Modular55LowPass,
    Modular55VCA,
    Modular55VCO,
    Rack,
)
from audioinstruments._rack.core.signal import INT16_DTYPE, np  # noqa: E402
from audioinstruments._rack.hmi import RackModel  # noqa: E402
from hmilink import local, tcp  # noqa: E402

# Change these to match your setup.
PORT = 9000  # the TCP port the panels connect to
PAGE = "/lib/rackview/index.html"  # the panel page served to a browser
SCREEN = True  # also open the panel on the board's own display
TITLE = "Modular55"  # the name in the on-board panel's title
SAMPLE_RATE = 48000
BLOCK_SIZE = 64
VOLUME = 90  # live output volume, 0 to 100

BLOCKS_PER_SECOND = SAMPLE_RATE / BLOCK_SIZE
US_PER_BLOCK = BLOCK_SIZE * 1000000 // SAMPLE_RATE


def set_params(module, **params):
    for name, value in params.items():
        module.set_param(name, value)


def note_events(midi, pattern, step_blocks, hold, velocity):
    events = []
    for idx, pitch in enumerate(pattern):
        t_on = idx * step_blocks
        t_off = t_on + int(step_blocks * hold)
        events.append((t_on, lambda p=pitch: midi.note_on(p, velocity)))
        events.append((t_off, lambda p=pitch: midi.note_off(p)))
    return events


def movement_04():
    """Modular55: two VCOs into the low-pass ladder and the VCA (play_audio's movement 4)."""
    rack = Rack(sample_rate=SAMPLE_RATE, block_size=BLOCK_SIZE)
    midi = rack.add_module(MidiCVModule("midi_cv"))
    vco1 = rack.add_module(Modular55VCO("vco1"))
    vco2 = rack.add_module(Modular55VCO("vco2"))
    lpf = rack.add_module(Modular55LowPass("lpf"))
    env = rack.add_module(Modular55Envelope("env"))
    vca = rack.add_module(Modular55VCA("vca"))
    rack.connect(midi.pitch_out, vco1.freq_cv1, color="#9b59b6")
    rack.connect(midi.pitch_out, vco2.freq_cv1, color="#9b59b6")
    rack.connect(midi.gate_out, env.trigger_in, color="#3498db")
    set_params(vco1, range=1.0, fine=0.0)
    set_params(vco2, range=0.0, pw=0.40, fine=0.02)
    rack.connect(vco1.saw_out, lpf.audio_in, color="#e74c3c")
    rack.connect(lpf.audio_out, vca.audio_in_pos, color="#2ecc71")
    rack.connect(vco2.rect_out, vca.audio_in_neg, color="#3498db")
    rack.connect(env.env_out, lpf.cv1_in, color="#f1c40f")
    set_params(lpf, fixed_cv=-0.4, regen=0.65, drive=1.6)
    rack.connect(env.env_out, vca.cv1_in, color="#f39c12")
    set_params(vca, mode=1.0, fixed_cv=0.0)
    set_params(env, t1=0.006, t2=0.22, es=0.18, t3=0.15)
    rack.connect(vca.audio_out_pos, rack.master_left_in, color="#2ecc71")
    rack.connect(vca.audio_out_pos, rack.master_right_in, color="#2ecc71")
    pattern = [43, 43, 46, 48, 43, 41, 43, 55, 53, 50, 48, 46]
    seconds = (len(pattern) * 85) / BLOCKS_PER_SECOND + 0.6
    return rack, note_events(midi, pattern, 85, 0.72, 125), seconds


def open_pcm():
    try:
        import board_config
        from audiodev import AudioFormat
    except ImportError as e:
        print("no live output:", e)
        return None
    pcm = board_config.pcm_out(AudioFormat(SAMPLE_RATE, 2, 16), latency="low")
    pcm.open()
    pcm.set_volume(VOLUME)
    pcm.mute(False)
    print("Live output: %s" % (pcm.format,))
    return pcm


def can_pump():
    """True when this build plays a sample on the audio pump and has ``audiograph``."""
    try:
        import audiograph  # noqa: F401
        from audiodev import pump

        return pump.on_board()
    except Exception:  # noqa: BLE001
        return False


def compile_for_pump(rack):
    """The rack compiled to one graph, or None, saying why, when the pump can't play it."""
    from audioinstruments._rack.core.graph import UNIT, compile_rack

    compiled = compile_rack(rack, scale=27000.0 / UNIT, meters=True)
    if compiled.rack_side:
        print(
            "audio pump: not used: %s %s no graph form in this patch. The rack plays in Python, which"
            " a board may not keep up with: watch the step time below."
            % (
                ", ".join(m.NAME for m in compiled.rack_side),
                "has" if len(compiled.rack_side) == 1 else "have",
            )
        )
        compiled.deinit()
        return None
    return compiled


class PumpPlayer:
    """The compiled rack on the board's audio output, played by the audio pump."""

    def __init__(self, graph):
        from audiodev import AudioFormat, pump
        from boarddev import pcm_out

        fmt = AudioFormat(SAMPLE_RATE, 2, 16)
        transport = pcm_out(fmt)
        while transport is not None and getattr(transport, "wire", None) is None:
            transport = getattr(transport, "_inner", None)
        if transport is None:
            raise RuntimeError("no I2S output for the audio pump on this board")
        self._pump = pump
        self.driver = pump.BusioDriver(
            transport.wire,
            fmt,
            power=getattr(transport, "audio_power", None),
            volume=VOLUME,
            transport=transport,
        )
        pump.owner().play(self, graph, driver=self.driver, raises=True)
        self._status = self.driver.status()
        print("Live output: the rack's graph on the audio pump, %s" % (fmt,))

    def words(self, *index):
        """Words of the pump's status block (``BLOCKS`` is 0, ``PULL_US`` 12)."""
        st = self._status
        if st is None:
            return (0,) * len(index)
        return tuple(struct.unpack_from("<Q", st, 8 * i)[0] for i in index)

    def close(self):
        self._pump.owner().stop(self)


class PumpRackModel(RackModel):
    """``RackModel`` for a rack the pump plays: a cable or module change, or a loaded
    patch, marks the graph for a recompile at the end of the turn."""

    patched = False

    def _after_patch(self):
        RackModel._after_patch(self)
        self.patched = True

    def refresh(self):
        RackModel.refresh(self)
        self.patched = True


def open_panels(model):
    device = hmilink.Device(model)
    device.add(tcp.serve(PORT, page=PAGE))
    try:
        import network

        print("hmilink: http://%s:%d/" % (network.WLAN(network.STA_IF).ifconfig()[0], PORT))
    except Exception as e:  # noqa: BLE001
        print("hmilink: port %d (%s)" % (PORT, e))

    screen = None
    if SCREEN:
        try:
            from rackview.lvgl_panel import open_local_panel

            lst = device.add(local.serve())
            screen = open_local_panel(local.connect(lst), title=TITLE)
            print("screen: LVGL panel on the board's display")
        except Exception as e:  # noqa: BLE001
            print("screen: not opened:", repr(e))
    return device, screen


def run_pump(rack, compiled, queue, loop_blocks):
    """The loop with the rack's graph on the pump: notes and panels, a turn at a time."""
    model = PumpRackModel(rack, name="movement 4: modular55")
    model.graph = compiled
    device, screen = open_panels(model)
    player = PumpPlayer(compiled.attach())
    state = [0, 0]  # the block the next events are for, the next event

    def fire(frames):
        for _ in range(frames // BLOCK_SIZE):
            pos = state[0]
            if pos == 0:
                state[1] = 0
            k = state[1]
            while k < len(queue) and queue[k][0] <= pos:
                queue[k][1]()
                k += 1
            state[1] = k
            state[0] = (pos + 1) % loop_blocks

    starved = player.driver.starved()
    last_blocks = last_pull = 0
    report_at = time.ticks_us()
    turns = turn_max = 0
    try:
        while True:
            t0 = time.ticks_us()
            blocks = compiled.control(fire)
            compiled.hold()  # a panel's moves land together
            try:
                device.poll()
                if screen is not None:
                    screen.poll()
            finally:
                compiled.commit()
            if model.patched:
                model.patched = False
                try:
                    compiled = model.graph = compiled.recompile()
                except Exception as e:  # noqa: BLE001
                    print("audio pump: the new patch can't play, the last one goes on:", e)
            spent = time.ticks_diff(time.ticks_us(), t0)
            turns += 1
            if spent > turn_max:
                turn_max = spent
            if not blocks:
                time.sleep_ms(1)
            now = time.ticks_us()
            if time.ticks_diff(now, report_at) >= 5000000:
                report_at = now
                pulled, pull_us = player.words(0, 12)
                n = pulled - last_blocks
                print(
                    "blocks %d: pull %d us (of %d), starved %d; turns %d, worst %d us;"
                    " links %d, ops %d, tele %d sent %d dropped, free %d"
                    % (
                        pulled,
                        (pull_us - last_pull) // n if n else 0,
                        US_PER_BLOCK,
                        player.driver.starved() - starved,
                        turns,
                        turn_max,
                        len(device.links),
                        device.stats["ops"],
                        device.stats["tele"],
                        device.stats["tele_dropped"],
                        gc.mem_free(),
                    )
                )
                last_blocks, last_pull = pulled, pull_us
                turns = turn_max = 0
    finally:
        player.close()
        device.close()
        compiled.deinit()


def main():
    rack, events, seconds = movement_04()
    loop_blocks = int(seconds * BLOCKS_PER_SECOND)
    queue = sorted(events, key=lambda e: e[0])
    compiled = compile_for_pump(rack) if can_pump() else None
    if compiled is not None:
        run_pump(rack, compiled, queue, loop_blocks)
        return
    pcm = open_pcm()
    channels = pcm.format.channels if pcm is not None else 2
    ba = bytearray(BLOCK_SIZE * channels * 2)
    interleaved = np.frombuffer(ba, dtype=INT16_DTYPE)
    view_l = interleaved[0::2]
    view_r = interleaved[1::2]

    model = RackModel(rack, name="movement 4: modular55")
    device, screen = open_panels(model)

    block = 0
    next_event = 0
    step_us = poll_us = n = 0
    report_at = time.ticks_us()
    pace = time.ticks_us()
    while True:
        pos = block % loop_blocks
        if pos == 0:
            next_event = 0
        while next_event < len(queue) and queue[next_event][0] <= pos:
            queue[next_event][1]()
            next_event += 1
        t0 = time.ticks_us()
        rack.step()
        t1 = time.ticks_us()
        view_l[:] = np.clip(rack.output_buffer_left * 27000.0, -27000.0, 27000.0)
        view_r[:] = np.clip(rack.output_buffer_right * 27000.0, -27000.0, 27000.0)
        if pcm is not None:
            pcm.write(ba)
        t2 = time.ticks_us()
        device.poll()
        if screen is not None:
            screen.poll()
        t3 = time.ticks_us()
        step_us += time.ticks_diff(t1, t0)
        poll_us += time.ticks_diff(t3, t2)
        n += 1
        block += 1
        if block % 128 == 0:
            gc.collect()
        if pcm is None:
            pace += US_PER_BLOCK
            ahead = time.ticks_diff(pace, time.ticks_us())
            if ahead > 2000:
                time.sleep_ms(ahead // 1000)
        now = time.ticks_us()
        if time.ticks_diff(now, report_at) >= 5000000:
            report_at = now
            print(
                "block %d: step %d us, poll %d us (of %d); links %d, ops %d, tele %d sent %d dropped, free %d"
                % (
                    block,
                    step_us // n,
                    poll_us // n,
                    US_PER_BLOCK,
                    len(device.links),
                    device.stats["ops"],
                    device.stats["tele"],
                    device.stats["tele_dropped"],
                    gc.mem_free(),
                )
            )
            step_us = poll_us = n = 0


main()
