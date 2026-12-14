# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Measure the standalone .mpy payload selected by the shipping manifest."""

import argparse
import importlib.util
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def measure(tree: Path, compiler: Path, manifestfile: ModuleType) -> dict[str, int]:
    manifest = manifestfile.ManifestFile(manifestfile.MODE_FREEZE)
    manifest.execute(str(tree / "manifest.py"))
    if not manifest.files():
        raise ValueError(f"{tree / 'manifest.py'} selects no files")
    if hasattr(manifest, "c_modules") and manifest.c_modules():
        raise ValueError(f"{tree / 'manifest.py'} selects native modules")

    sizes = {}
    with TemporaryDirectory(prefix="mpy-size-") as temp:
        mpy = Path(temp) / "module.mpy"
        for entry in sorted(manifest.files(), key=lambda entry: entry.target_path):
            # The compiler stores this name in the bytecode.
            name = Path(entry.target_path).as_posix()
            if name in sizes:
                raise ValueError(f"duplicate manifest path {name}")
            if entry.kind != manifestfile.KIND_FREEZE_AS_MPY:
                raise ValueError(f"{name} is not a Python source compiled by the manifest")
            flags = [] if entry.opt is None else [f"-O{entry.opt}"]
            with manifestfile.tagged_py_file(entry.full_path, entry.metadata) as source:
                try:
                    subprocess.run(
                        [compiler, *flags, "-s", name, "-o", mpy, source],
                        check=True,
                        timeout=30,
                    )
                except subprocess.CalledProcessError as error:
                    raise ValueError(
                        f"{name} failed to compile (exit {error.returncode})"
                    ) from error
                except subprocess.TimeoutExpired as error:
                    raise ValueError(
                        f"{name} took more than {error.timeout}s to compile"
                    ) from error
            sizes[name] = mpy.stat().st_size
            mpy.unlink()
    return sizes


def report(sizes: dict[str, int], base: dict[str, int], show_files: bool) -> None:
    if show_files:
        if base:
            print(f"{'base bytes':>10} {'tree bytes':>10} {'delta':>10}  source")
            for name in sorted(base.keys() | sizes.keys()):
                before = base.get(name, 0)
                after = sizes.get(name, 0)
                print(f"{before:10} {after:10} {after - before:+10}  {name}")
        else:
            print(f"{'bytes':>10}  source")
            for name, size in sizes.items():
                print(f"{size:10}  {name}")
    total = sum(sizes.values())
    if base:
        base_total = sum(base.values())
        print(f"Base  {len(base):,} files, {base_total:,} bytes")
        print(f"Delta {len(sizes) - len(base):+,} files, {total - base_total:+,} bytes")
    print(f"Tree  {len(sizes):,} files, {total:,} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mpy-cross", required=True, type=Path, help="compiler matching your firmware"
    )
    parser.add_argument("--micropython", required=True, type=Path, help="MicroPython source tree")
    parser.add_argument(
        "--tree", type=Path, default=REPO, help="source tree to measure (default: this repo)"
    )
    parser.add_argument("--base", type=Path, help="compare against this source tree")
    parser.add_argument("--files", action="store_true", help="show a per-file breakdown")
    args = parser.parse_args()

    loader_path = args.micropython / "tools" / "manifestfile.py"
    spec = importlib.util.spec_from_file_location("manifestfile", loader_path)
    manifestfile = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(manifestfile)
        compiler = args.mpy_cross.resolve()
        version = subprocess.check_output([compiler, "--version"], text=True, timeout=10).strip()
    except (OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"error: {error}\n")

    try:
        base = measure(args.base.resolve(), compiler, manifestfile) if args.base else {}
        sizes = measure(args.tree.resolve(), compiler, manifestfile)
    except (manifestfile.ManifestFileError, OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")

    print(version)
    if args.base:
        print(f"Base  {args.base.resolve()}")
    print(f"Tree  {args.tree.resolve()}")
    report(sizes, base, args.files)


if __name__ == "__main__":
    main()
