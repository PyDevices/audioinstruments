# Install

audioinstruments runs on CPython 3.12 or later and on MicroPython-compatible
firmware that carries audiodsp and ulab. It is used from a checkout of this
repository for now.

## On a desktop (CPython)

The rack uses numpy, OmniPython's `audiodev.pump` and the audio modules
from `omnipython-audiodsp`.

```sh
git clone https://github.com/PyDevices/audioinstruments && cd audioinstruments
uv venv --seed --python 3.12 .venv
uv pip install --python .venv/bin/python "omnipython>=0.9.1rc13" "omnipython-audiodsp>=0.6.21rc10" numpy
```

Run your programs from the checkout with `PYTHONPATH=lib`, so
`import audioinstruments` finds the package.

## On a MicroPython-compatible board

Use OmniPython 0.9.1rc13 or later for `audiodev.pump`. The firmware needs
ulab and audiodsp 0.6.21rc10 or later, with `audiocomponent` and
`audiograph`. `manifest.py` in the repository root freezes the instruments and the rack under them: name it as
`FROZEN_MANIFEST` in a unix-port build, or add this directory to a firmware
build's module list. [How it works](../how-it-works/index.md) says what each
module is for.

Next, [play a note](first-program.md).
