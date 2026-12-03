# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Find the person's Documents folder on a computer, where the system keeps it.

==========  ==============================================================
Windows     the Documents known folder (``FOLDERID_Documents``), so one
            moved to another drive or into OneDrive is found where it is
Linux       ``XDG_DOCUMENTS_DIR`` from ``user-dirs.dirs``; ``~/Documents``
            when it names none
macOS       ``~/Documents``
Android     ``Documents`` in shared storage, ``$EXTERNAL_STORAGE``
            (``/storage/emulated/0``)
==========  ==============================================================

The path comes back with ``/`` between folders on every system. Only
`soundfont.bank_folders` uses this, and only on a computer, so a board
needn't carry it.
"""

import os
import struct
import sys

# FOLDERID_Documents, {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
_GUID = (0xFDD39AD0, 0x238F, 0x46AF, b"\xad\xb4\x6c\x85\x48\x03\x69\xc7")


def _getenv(name):
    getenv = getattr(os, "getenv", None)
    return (getenv(name) or None) if getenv is not None else None


def _slashes(path):
    path = path.replace("\\", "/")
    while len(path) > 1 and path.endswith("/") and not path.endswith(":/"):
        path = path[:-1]
    return path


def _read_text(path):
    with open(path) as f:
        return f.read()


def documents(platform=None, getenv=None, read_text=None):
    """Where the person's Documents folder is. It may not exist yet.

    Args:
        platform: stands in for ``sys.platform``.
        getenv: stands in for ``os.getenv``.
        read_text: stands in for reading ``user-dirs.dirs`` whole; it raises
            OSError when the file isn't there.

    Returns:
        The folder, with ``/`` separators.

    Raises:
        OSError: Windows wouldn't say where the folder is, or there's no home
            folder to start from.
    """
    platform = platform or sys.platform
    getenv = getenv or _getenv
    if platform == "win32":
        return _slashes(_windows())
    if platform == "android":
        return _slashes((getenv("EXTERNAL_STORAGE") or "/storage/emulated/0") + "/Documents")
    home = getenv("HOME")
    if not home:
        raise OSError("no HOME, so no Documents folder")
    if platform == "darwin":
        return _slashes(home + "/Documents")
    return _slashes(_xdg(home, getenv, read_text or _read_text))


def _xdg(home, getenv, read_text):
    key = "XDG_DOCUMENTS_DIR="
    config = getenv("XDG_CONFIG_HOME") or home + "/.config"
    try:
        text = read_text(config + "/user-dirs.dirs")
    except OSError:
        text = ""
    for line in text.split("\n"):
        line = line.strip()
        if not line.startswith(key):
            continue
        value = line[len(key) :].strip().strip('"')
        if value.startswith("$HOME"):
            value = home + value[5:]
        value = _slashes(value)
        # A key set to the home folder itself turns the folder off.
        if value.startswith("/") and value != _slashes(home):
            return value
    return home + "/Documents"


def _windows():
    d1, d2, d3, d4 = _GUID
    guid = bytearray(struct.pack("<IHH", d1, d2, d3) + d4)
    if sys.implementation.name == "cpython":
        import ctypes

        out = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.c_char_p(bytes(guid)), 0, None, ctypes.byref(out)
        )
        try:
            if hr != 0:
                raise OSError(
                    "Windows has no Documents folder (SHGetKnownFolderPath: 0x%08x)"
                    % (hr & 0xFFFFFFFF)
                )
            return out.value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(out)
    # MicroPython and CircuitPython for Windows reach it through ffi.
    import ffi
    import uctypes

    wide = sys.maxsize > 2**32
    out = bytearray(8 if wide else 4)
    get = ffi.open("shell32.dll").func("i", "SHGetKnownFolderPath", "pIPp")
    free = ffi.open("ole32.dll").func("v", "CoTaskMemFree", "P")
    hr = get(guid, 0, None, out)
    ptr = struct.unpack("<Q" if wide else "<I", out)[0]
    try:
        if hr != 0:
            raise OSError(
                "Windows has no Documents folder (SHGetKnownFolderPath: 0x%08x)" % (hr & 0xFFFFFFFF)
            )
        chars = []
        while True:
            pair = uctypes.bytearray_at(ptr + 2 * len(chars), 2)
            code = pair[0] | (pair[1] << 8)
            if not code:
                return "".join(chars)
            chars.append(chr(code))
    finally:
        if ptr:
            free(ptr)
