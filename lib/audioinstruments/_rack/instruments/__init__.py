# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Instruments: voice patches with their presets, ready for ``audioinstruments._rack.adapter.create()``.

Each submodule is one instrument, named like the modules it is built from,
and is imported only when you ask for it by name:
``adapter.create(48000, voice="poly106")``.
"""


def _patches(presets, macros, settings, macro_value):
    """Build ``{index: (name, macro_values)}`` from ``PRESETS`` and ``MACROS``."""
    out = {}
    for i in range(len(presets)):
        values = settings(i)
        row = []
        for name in macros:
            row.append(macro_value(name, values))
        out[i] = (presets[i][0], tuple(row))
    return out
