# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""MicroPython manifest for audioinstruments: freeze the instruments and the rack under them.

    make -C ports/unix FROZEN_MANIFEST=<this file>

or name this directory in a firmware build's module list. Everything is
Python. Include audiodev from OmniPython 0.9.1rc13 or later, ulab and
audiodsp with its audio pump and audiograph.
"""

package("audioinstruments", base_path="lib", opt=3)
