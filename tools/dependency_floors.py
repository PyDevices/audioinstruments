# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Sync the package metadata and install guide with requirements.txt."""

import argparse
import json
import os
import re
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("requirements.txt")
INSTALL = Path("docs/get-started/install.md")


def requirements(source: str) -> dict:
    """Index each PEP 508 requirement by its normalized package name."""
    by_name = {}
    for line in source.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        requirement = Requirement(line)
        name = canonicalize_name(requirement.name)
        if name in by_name:
            raise ValueError(f"{SOURCE} lists {name} twice")
        by_name[name] = requirement
    return by_name


def floor(requirement: Requirement) -> str:
    versions = [spec.version for spec in requirement.specifier if spec.operator == ">="]
    if len(versions) != 1:
        raise ValueError(f"{requirement.name} needs one >= floor in {SOURCE}")
    return versions[0]


def apply_overrides(source: str, overrides: str) -> str:
    by_name = requirements(source)
    replacements = {}
    for override in overrides.split():
        name, separator, value = override.partition("=")
        name = canonicalize_name(name, validate=True)
        if not separator or name not in by_name or name in replacements:
            raise ValueError(f"Expected one package=version override for a package in {SOURCE}")

        version = Version(value)
        if str(version) != value or version.local is not None:
            raise ValueError(f"Use a normalized public version for {name}")
        floor(by_name[name])
        replacements[name] = value

    lines = []
    for line in source.splitlines(keepends=True):
        if line.strip() and not line.lstrip().startswith("#"):
            name = canonicalize_name(Requirement(line.strip()).name)
            if name in replacements:
                value = replacements[name]
                specifiers, separator, marker = line.partition(";")
                line = re.sub(r"(>=\s*)[^,;\s)]+", rf"\g<1>{value}", specifiers)
                line += separator + marker
                if not Requirement(line.strip()).specifier.contains(value, prereleases=True):
                    raise ValueError(f"The floor for {name} conflicts with its other bounds")
        lines.append(line)
    return "".join(lines)


def replace_block(path: Path, original: str, start: str, end: str, block: str) -> str:
    before, _, rest = original.partition(start + "\n")
    _, close, after = rest.partition(end + "\n")
    if not close or original.count(start) != 1 or original.count(end) != 1:
        raise ValueError(f"{path} needs one dependency floor block")
    return f"{before}{start}\n{block}\n{end}\n{after}"


def generated(root: Path, source: str) -> dict[Path, str]:
    by_name = requirements(source)
    if missing := {"omnipython", "omnipython-audiodsp"} - by_name.keys():
        raise ValueError(f"{SOURCE} is missing {', '.join(sorted(missing))}")

    metadata = "dependencies = [\n"
    for requirement in by_name.values():
        metadata += f"    {json.dumps(str(requirement))},\n"
    metadata += "]"

    omni = floor(by_name["omnipython"])
    dsp = floor(by_name["omnipython-audiodsp"])
    firmware = (
        f"Use OmniPython {omni} or later for `audiodev.pump`. The firmware needs\n"
        f"ulab and audiodsp {dsp} or later, with `audiocomponent` and\n"
        "`audiograph`."
    )
    return {
        Path("pyproject.toml"): replace_block(
            Path("pyproject.toml"),
            (root / "pyproject.toml").read_text(encoding="utf-8"),
            "# Begin generated runtime requirements",
            "# End generated runtime requirements",
            metadata,
        ),
        INSTALL: replace_block(
            INSTALL,
            (root / INSTALL).read_text(encoding="utf-8"),
            "<!-- Begin generated firmware floors -->",
            "<!-- End generated firmware floors -->",
            firmware,
        ),
    }


def check(root: Path, outputs: dict[Path, str]) -> None:
    stale = [
        str(path)
        for path, content in outputs.items()
        if (root / path).read_text(encoding="utf-8") != content
    ]
    if stale:
        raise ValueError(
            f"Stale dependency floors in {', '.join(stale)}. "
            "Run python tools/dependency_floors.py --write."
        )


def event_overrides() -> str:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    overrides = event.get("inputs", {}).get("floors", "")
    if not isinstance(overrides, str):
        raise ValueError("The floors input must be a string")
    return overrides


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="check generated files")
    mode.add_argument("--write", action="store_true", help="sync generated files")
    mode.add_argument("--preview", action="store_true", help="print the proposed requirements")
    mode.add_argument("--prepare", action="store_true", help="apply the workflow's floors input")
    args = parser.parse_args()

    try:
        source = (ROOT / SOURCE).read_text(encoding="utf-8")
        outputs = generated(ROOT, source)
        if args.check or args.prepare or args.preview:
            check(ROOT, outputs)
        if args.prepare or args.preview:
            updated = apply_overrides(source, event_overrides())
            if args.preview:
                print(updated, end="")
                return
            outputs = generated(ROOT, updated)
            outputs[SOURCE] = updated
        if not args.check:
            for path, content in outputs.items():
                target = ROOT / path
                if target.read_text(encoding="utf-8") != content:
                    target.write_text(content, encoding="utf-8")
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print("Dependency floors are in sync.")


if __name__ == "__main__":
    main()
