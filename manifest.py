# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""MicroPython manifest for audioinstruments: freeze the instruments and the rack under them.

    make -C ports/unix FROZEN_MANIFEST=<this file>

or name this directory in a firmware build's module list. Everything is
Python. Include audiodev from OmniPython, ulab and audiodsp with
audiocomponent and audiograph. See requirements.txt for the minimum versions.
"""

package("audioinstruments", base_path="lib", opt=3)  # noqa: F821 - provided by MicroPython
