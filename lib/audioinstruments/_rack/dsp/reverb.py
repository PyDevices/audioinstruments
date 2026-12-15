# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Mono reverb on audiodsp's Freeverb."""

import audiofreeverb

from ..core.bridge import NodeBridge, effect_kwargs


class ReverbCore:
    """One mono Freeverb; ``decay`` 0..1 is the room size, ``mix`` the wet amount."""

    def __init__(self, sample_rate, block_size, roomsize=0.75, damp=0.5):
        self.verb = audiofreeverb.Freeverb(
            roomsize=roomsize, damp=damp, mix=1.0, **effect_kwargs(block_size, sample_rate)
        )
        self.bridge = NodeBridge(block_size, sample_rate).chain(self.verb)
        self._roomsize = roomsize
        self._damp = damp

    def reset(self):
        self.bridge.reset()

    def set(self, decay=None, damp=None):
        if decay is not None:
            r = max(0.1, min(0.98, decay))
            if r != self._roomsize:
                self._roomsize = r
                self.verb.roomsize = r
        if damp is not None and damp != self._damp:
            self._damp = damp
            self.verb.damp = damp

    def render_wet(self, src, dst):
        """dst = the wet signal only."""
        self.bridge.process(src, dst)
