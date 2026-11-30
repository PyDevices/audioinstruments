# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Serve front panels for a rack over hmilink.

This folder holds the panels the hmi examples use:

- `index.html`: the panel a phone's browser gets from the device.
- `lvgl_panel.py`: the same panel in LVGL, for the device's own screen
  (in-process) or over TCP on a desktop.
- `layout.py` and `lvgl_view.py`: an earlier tap-to-patch LVGL view, kept for
  reference; nothing imports them.

Needs: hmilink, and lvgl for the LVGL panel.

Run it:

    from rackview.lvgl_panel import open_local_panel

Tested on: the runs of `hmi_board.py` and `hmi_instrument.py --screen`, on the unix MicroPython port, v1.30.0-preview built 2026-11-30.
"""
