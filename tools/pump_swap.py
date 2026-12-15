# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Change a patch while the audio pump plays it, and check the swap, on any interpreter.

    micropython tools/pump_swap.py      # the checks, then what a swap costs the pump
    python tools/pump_swap.py

``tests/test_graph_pump_swap.py`` and ``tests/mpy/test_graph_pump_swap.py``
run these checks on CPython and MicroPython.

``cable(fault)`` is ``tools/live_patch.py``'s cable phrase, played by the
pump. The player from ``audiodev.pump.owner()`` starts with the rack without
the cable. While it plays, the control side opens the attenuator and plugs
the cable in one held batch and recompiles. Where the
pump has a thread of its own it runs ahead of the control side, so nobody
picks the block the change lands on: the swap reports it (``since``). The
whole stream the pump played, every block of it, must then be what a rack
built with the cable renders when its attenuator opens at that block, and
the pump must have dropped nothing.

The planted faults: ``dropped`` swaps in a graph that took no state;
``late`` lets the pump render one more block of the old patch after the
batch went in, so the change lands a block after the one it belongs to;
``unparked`` carries and swaps without parking the pump. Where the pump has
a thread, ``unparked`` would carry state out of a block being rendered, and
audiograph refuses the carry, so the patch must be left as it was and the
stream must be the old patch's, whole. Where the pump runs inside
``produce()`` on the caller's own thread it renders nothing between two
calls, so a swap there cannot land inside a block, and ``unparked`` is no
fault.

``cable(busy=True)`` is no fault but the case a playing pump makes of its own
accord: it goes on rendering while the swap gets ready, right up to the park.
The batch must still land with the new patch, on the block ``since`` names.

``cost(voice)`` times a recompile of a playing instrument while the pump
pulls it: the compile, which runs while the pump plays on, and the time the
pump stood parked for the carry and the swap.
"""

import sys

if sys.argv and sys.argv[0].endswith("pump_swap.py"):
    _parts = sys.argv[0].split("/")
    _root = "/".join(_parts[:-2]) or "."
    for _p in (_root + "/lib", _root):
        if _p not in sys.path:
            sys.path.insert(0, _p)

from array import array  # noqa: E402

from audiodev import pump  # noqa: E402
from audioinstruments._rack.core import compile_rack  # noqa: E402
from audioinstruments._rack.core import graph as graph_mod  # noqa: E402

try:
    from tools import live_patch as lp  # noqa: E402
except ImportError:
    import live_patch as lp  # noqa: E402

try:
    from time import sleep_ms, ticks_diff, ticks_us

    def _now():
        return ticks_us()

    def _ms(start):
        return ticks_diff(ticks_us(), start) / 1000.0

    def _nap():
        sleep_ms(1)
except ImportError:
    from time import perf_counter, sleep

    def _now():
        return perf_counter()

    def _ms(start):
        return (perf_counter() - start) * 1000.0

    def _nap():
        sleep(0.001)


BLOCK = lp.BLOCK
BLOCK_BYTES = BLOCK * 4  # stereo int16
BLOCKS = 160
AFTER = 40  # blocks the control side hears before it changes the patch
FAULTS = ("dropped", "late", "unparked")
PER_TURN = 2  # blocks a turn takes where the pump has no thread


class _Pump:
    """The pump playing ``sample``, and everything it has played so far."""

    def __init__(self, sample, keep=True):
        self.threaded = pump.threaded()
        driver = pump.RingDriver if self.threaded else pump.ServiceDriver
        size = 4096 if self.threaded else PER_TURN * BLOCK_BYTES
        self.driver = driver(4, chunk_bytes=size, max_block=pump.block_size(sample))
        self.scratch = bytearray(size)
        self.played = bytearray()
        self.keep = keep  # False: count what it played, keep none of it
        self.count = 0
        self.player = pump.owner()
        if not self.player.play(self, sample, driver=self.driver, raises=True):
            raise RuntimeError(self.player.fault())

    def stop(self):
        self.player.stop(self)
        dropped = self.driver.dropped()
        if dropped:
            raise RuntimeError("the pump dropped %d blocks" % dropped)

    def turn(self):
        """Take one tick of audio, leaving the control side time to change the patch."""
        n = self.player.produce(self.scratch)
        self.count += n
        if self.keep:
            self.played.extend(self.scratch[:n])
        return self.count // BLOCK_BYTES

    def finish(self, blocks, control):
        start = _now()
        try:
            while self.turn() < blocks:
                control()
                if _ms(start) > 20000:
                    raise RuntimeError("the pump stopped at block %d" % (self.count // BLOCK_BYTES))
                _nap()
        finally:
            self.stop()
        return [
            bytes(self.played[i : i + BLOCK_BYTES])
            for i in range(0, blocks * BLOCK_BYTES, BLOCK_BYTES)
        ]


def reference(at, cable=True):
    """The phrase rendered by ``step()``: the cable there all along, the attenuator opening
    at block ``at`` (``cable=False``: no cable, the attenuator never opens)."""
    rack, m = lp.build(cable=cable)
    compiled = compile_rack(rack)
    out = array("h", bytes(BLOCK_BYTES))
    blocks = []
    for b in range(BLOCKS):
        if cable and b == at:
            m["att"].set_param("gain", 0.75)
        compiled.step(out, 0)
        blocks.append(bytes(out))
    compiled.deinit()
    return blocks


def _late(pump):
    """The planted ``late`` fault: one more block of the old patch before the swap."""
    hand_over = graph_mod.CompiledRack._hand_over
    seen = []

    def late(self, new, carry):
        frame = self.graph.sounding()[1]
        seen.append(frame)
        start = _now()
        while self.graph.sounding()[1] == frame:
            pump.turn()
            if _ms(start) > 5000:
                raise RuntimeError("the pump rendered nothing")
            if pump.threaded:
                _nap()
        hand_over(self, new, carry)

    graph_mod.CompiledRack._hand_over = late
    return lambda: setattr(graph_mod.CompiledRack, "_hand_over", hand_over), seen


def _busy(pump, graph, park):
    """``_park``, after the pump has rendered two more blocks: one may be under way already."""

    def busy_park():
        frame = graph.sounding()[1]
        start = _now()
        while (graph.sounding()[1] - frame) & 0xFFFFFFFF < 2 * BLOCK:
            pump.turn()
            if _ms(start) > 5000:
                raise RuntimeError("the pump rendered nothing")
            if pump.threaded:
                _nap()
        return park()

    return busy_park


def cable(fault=None, busy=False):
    """The phrase played by the pump with the cable plugged after ``AFTER`` blocks.

    Returns ``(blocks, at, refused)``: every block the pump played, the block
    the change belongs to, and the error a refused swap raised (or None).
    """
    rack, m = lp.build(cable=False)
    compiled = compile_rack(rack)
    pump = _Pump(compiled.attach())
    start = _now()
    while pump.turn() < AFTER:
        compiled.control()
        if _ms(start) > 10000:
            raise RuntimeError("the pump never played %d blocks" % AFTER)
        _nap()
    restore = None
    seen = []
    keep_park = graph_mod._park
    if fault == "late":
        restore, seen = _late(pump)
    elif fault == "unparked":
        graph_mod._park = lambda: None
    if busy:
        graph_mod._park = _busy(pump, compiled.graph, graph_mod._park)
    refused = None
    try:
        compiled.hold()
        m["att"].set_param("gain", 0.75)
        rack.connect(m["att"].out, m["vcf"].cv)
        try:
            compiled = compiled.recompile(carry=fault != "dropped")
        except RuntimeError as e:
            refused = e
            rack.disconnect(m["vcf"].cv)
        compiled.commit()
    finally:
        graph_mod._park = keep_park
        if restore is not None:
            restore()
    at = seen[0] // BLOCK if seen else compiled.since // BLOCK
    blocks = pump.finish(BLOCKS, compiled.control)
    compiled.deinit()
    return blocks, at, refused


def check(fault=None, busy=False):
    """``cable(fault, busy)`` against its reference; returns (first differing block, at, refused)."""
    blocks, at, refused = cable(fault, busy)
    if refused is not None:
        return lp.first_difference(reference(0, cable=False), blocks), at, refused
    return lp.first_difference(reference(at), blocks), at, refused


def same(voice, swap):
    """A chord on ``voice`` played by the pump, recompiled mid-note with nothing changed
    (``swap``) or not; the PCM as bytes. Deterministic only where the pump has no
    thread, so the notes land on the same blocks every time."""
    import audioinstruments._rack.adapter as adapter

    inst = adapter.create(48000, voice=voice, output="graph")
    inst.program_change(1)
    pump = _Pump(inst.output)
    for note in (48, 60, 64, 67):
        inst.note_on(note, 100)
    for t in range(40):
        if t == 20 and swap:
            with inst._lock:
                inst._recompile()
        if t == 30:
            inst.note_off(60)
        inst.fill()
        pump.turn()
    pump.stop()
    inst.deinit()
    return bytes(pump.played)


def cost(voice, swaps=8):
    """A chord on ``voice`` played by the pump, recompiled ``swaps`` times with nothing changed.

    Returns ``(nodes, compile ms, held ms, worst held ms)``. The compile
    runs while the pump plays on. Held is the time from asking the pump to
    park to letting it go, which is how long it could not render: the wait
    for the block in hand, the carry and the swap. (The pump's own parked
    count in ``status`` is no measure of it: it also counts the time the pump
    waits for room in a full ring.)
    """
    import audioinstruments._rack.adapter as adapter

    inst = adapter.create(48000, voice=voice, output="graph")
    for note in (48, 60, 64, 67):
        inst.note_on(note, 100)
    pump = _Pump(inst.output, keep=False)
    for _ in range(10):
        inst.fill()
        pump.turn()
        _nap()
    held = []
    park = graph_mod._park

    def timed_park():
        start = _now()
        resume = park()

        def timed_resume():
            if resume is not None:
                resume()
            held.append(_ms(start))

        return timed_resume

    total = 0.0
    output = inst.output
    graph_mod._park = timed_park
    try:
        for _ in range(swaps):
            start = _now()
            with inst._lock:
                inst._recompile()
            total += _ms(start)
            for _ in range(3):
                inst.fill()
                pump.turn()
                _nap()
    finally:
        graph_mod._park = park
    assert inst.output is output, "the pump's sample changed"
    nodes = sum(len(f.nodes) for f in inst._compiled.fragments)
    played = pump.count
    pump.stop()
    inst.deinit()
    if not played:
        raise RuntimeError("the pump played nothing")
    held_ms = sum(held) / swaps
    return nodes, total / swaps - held_ms, held_ms, max(held)


class _WatchedGc:
    """``gc`` as the swap sees it, counting collections."""

    def __init__(self, gc):
        self._gc = gc
        self.collections = 0

    def collect(self):
        self.collections += 1
        self._gc.collect()

    def isenabled(self):
        return self._gc.isenabled()

    def enable(self):
        self._gc.enable()

    def disable(self):
        self._gc.disable()


def collections():
    """A recompile of the Poly6 while the pump plays it. Returns ``(collections, on)``:
    how many times the swap collected, and whether automatic collection was on while
    the pump stood parked."""
    import gc

    import audioinstruments._rack.adapter as adapter

    inst = adapter.create(48000, voice="poly6", output="graph")
    pump = _Pump(inst.output, keep=False)
    inst.note_on(60, 100)
    for _ in range(4):
        inst.fill()
        pump.turn()
    watched = _WatchedGc(gc)
    park = graph_mod._park
    on = []

    def watched_park():
        on.append(gc.isenabled())
        return park()

    graph_mod.gc = watched
    graph_mod._park = watched_park
    try:
        with inst._lock:
            inst._recompile()
    finally:
        graph_mod.gc = gc
        graph_mod._park = park
    after = gc.isenabled()
    pump.stop()
    inst.deinit()
    if not after:
        raise RuntimeError("the swap left automatic collection off")
    return watched.collections, on[0]


def main():
    first, at, _ = check()
    print("cable: swap at block %d, first differing block %s" % (at, first))
    unchanged = lp.first_difference(reference(at), reference(0, cable=False))
    print("cable: the change is heard from block %s" % unchanged)
    first, at, _ = check(busy=True)
    print(
        "cable, pump rendering up to the park: swap at block %d, first differing block %s"
        % (at, first)
    )
    for fault in FAULTS:
        first, at, refused = check(fault)
        print(
            "cable fault %s: at %d, first differing block %s%s"
            % (fault, at, first, " (refused: %s)" % refused if refused else "")
        )
    for voice in lp.VOICES:
        nodes, compile_ms, held_ms, worst_ms = cost(voice)
        print(
            "cost %s: %d nodes, compile %.2f ms, pump held %.3f ms (worst %.3f)"
            % (voice, nodes, compile_ms, held_ms, worst_ms)
        )


if __name__ == "__main__":
    main()
