# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT
"""Exercise Prepare release's floor update and CI's drift check."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import tomllib
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("tools/dependency_floors.py")
METADATA = Path("pyproject.toml")
REQUIREMENTS = Path("requirements.txt")
INSTALL = Path("docs/get-started/install.md")
OUTPUTS = (REQUIREMENTS, METADATA, INSTALL)


@pytest.fixture
def checkout(tmp_path):
    for path in (SCRIPT, *OUTPUTS):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    (tmp_path / REQUIREMENTS).write_text(
        "numpy>=1.20\nomnipython>=0.10.0\nomnipython-audiodsp>=0.7.0\n", encoding="utf-8"
    )
    result = run(tmp_path, "--write")
    assert result.returncode == 0, result.stderr
    return tmp_path


def run(checkout, mode, **inputs):
    event = checkout / "event.json"
    event.write_text(json.dumps({"inputs": inputs}), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(checkout / SCRIPT), mode],
        cwd=checkout,
        env={**os.environ, "GITHUB_EVENT_PATH": str(event)},
        capture_output=True,
        text=True,
        timeout=10,
    )


def read(checkout, path):
    return (checkout / path).read_text(encoding="utf-8")


def snapshot(checkout):
    return tuple(read(checkout, path) for path in OUTPUTS)


def test_prepare_changes_the_floor_in_pip_metadata_and_docs(checkout):
    before = snapshot(checkout)
    assert run(checkout, "--prepare").returncode == 0
    assert snapshot(checkout) == before

    preview = run(checkout, "--preview", floors="omnipython-audiodsp=0.7.1")
    assert preview.returncode == 0, preview.stderr
    assert "omnipython-audiodsp>=0.7.1" in preview.stdout
    assert snapshot(checkout) == before

    result = run(checkout, "--prepare", floors="omnipython-audiodsp=0.7.1")
    assert result.returncode == 0, result.stderr
    assert preview.stdout == read(checkout, REQUIREMENTS)
    metadata = tomllib.loads(read(checkout, METADATA))
    assert "omnipython-audiodsp>=0.7.1" in metadata["project"]["dependencies"]
    assert "audiodsp 0.7.1 or later" in read(checkout, INSTALL)
    assert run(checkout, "--check").returncode == 0

    after = snapshot(checkout)
    assert run(checkout, "--prepare", floors="omnipython-audiodsp=0.7.1").returncode == 0
    assert snapshot(checkout) == after


def test_prepare_preserves_other_bounds_and_markers(checkout):
    path = checkout / REQUIREMENTS
    path.write_text(
        read(checkout, REQUIREMENTS).replace(
            "numpy>=1.20", 'numpy>=1.20,<3; python_version >= "3.12"'
        ),
        encoding="utf-8",
    )
    assert run(checkout, "--write").returncode == 0
    result = run(checkout, "--prepare", floors="numpy=2.0")
    assert result.returncode == 0, result.stderr
    assert 'numpy>=2.0,<3; python_version >= "3.12"' in read(checkout, REQUIREMENTS)
    metadata = tomllib.loads(read(checkout, METADATA))
    assert Requirement('numpy>=2.0,<3; python_version >= "3.12"') in [
        Requirement(dependency) for dependency in metadata["project"]["dependencies"]
    ]
    before = snapshot(checkout)
    result = run(checkout, "--prepare", floors="numpy=3")
    assert result.returncode == 1
    assert "conflicts with its other bounds" in result.stderr
    assert snapshot(checkout) == before


def test_check_detects_drift_and_write_repairs_it(checkout):
    source = checkout / REQUIREMENTS
    source.write_text(
        read(checkout, REQUIREMENTS).replace("omnipython>=0.10.0", "omnipython>=0.10.1"),
        encoding="utf-8",
    )
    before = snapshot(checkout)
    result = run(checkout, "--check")
    assert result.returncode == 1
    assert "Stale dependency floors in pyproject.toml, docs/get-started/install.md" in result.stderr
    assert snapshot(checkout) == before
    assert run(checkout, "--write").returncode == 0
    assert run(checkout, "--check").returncode == 0


@pytest.mark.parametrize(
    "floors",
    [
        "omnipython=0.10.1 omnipython-audiodsp=$(>planted)",
        "omnipython=0.10.1 unknown-package=1.0",
        "omnipython=0.10.1 OmniPython=0.10.2",
        {"omnipython": "0.10.1"},
    ],
)
def test_bad_input_leaves_no_partial_update(checkout, floors):
    before = snapshot(checkout)
    for mode in ("--preview", "--prepare"):
        result = run(checkout, mode, floors=floors)
        assert result.returncode == 1
        assert result.stderr
        assert not result.stdout
        assert snapshot(checkout) == before
        assert not (checkout / "planted").exists()
