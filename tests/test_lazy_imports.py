# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""A synth is imported when it is used, not when the rack is.

The single-threaded checks also run on MicroPython in ``tests/mpy/test_lazy.py``.
Here each check needs a fresh interpreter: pytest has already imported every synth
the other tests use, so ``sys.modules`` in this process proves nothing.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(os.path.dirname(HERE), "lib")


def _run_fresh(script, tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([LIB] + [p for p in [env.get("PYTHONPATH")] if p])
    result = subprocess.run(
        [sys.executable, script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_lazy_imports_in_a_fresh_interpreter(tmp_path):
    output = _run_fresh(os.path.join(HERE, "mpy", "test_lazy.py"), tmp_path)
    assert "ok   test_naming_one_class_loads_only_it" in output


def test_threads_can_build_different_instruments_on_first_use(tmp_path):
    # Only the first build races the DSP package's import against its submodules.
    for _ in range(5):
        _run_fresh(__file__, tmp_path)


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import audioinstruments

    names = ("rhythm808", "acid303", "poly106", "mono_synth")
    start = Barrier(len(names))

    def build(name):
        start.wait(timeout=10)
        return audioinstruments.create(name, 48000)

    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        for instrument in pool.map(build, names):
            instrument.deinit()
