"""What the publish workflow uploads is something PyPI accepts.

Three releases (v0.10.0, v1.10.14, v1.11.0) were tagged, built and refused:
"400 Can't have direct dependency". The metadata named a git URL in an optional
extra. Nothing here failed, because nothing here looked, and people installing
by name kept getting 1.6.0.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "drop-direct-references.sh"
PUBLISH = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")


def _drop(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)


def _published(tmp_path: Path) -> dict:
    copy = tmp_path / "pyproject.toml"
    shutil.copy(ROOT / "pyproject.toml", copy)
    done = _drop(copy)
    assert done.returncode == 0, done.stdout + done.stderr
    return tomllib.loads(copy.read_text(encoding="utf-8"))


def test_the_published_metadata_has_no_direct_reference(tmp_path):
    project = _published(tmp_path)["project"]
    declared = [*project["dependencies"],
                *(d for extra in project["optional-dependencies"].values() for d in extra)]
    assert declared
    assert [d for d in declared if "@" in d or "://" in d] == []


def test_nothing_else_changes(tmp_path):
    before = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    after = _published(tmp_path)
    del before["project"]["optional-dependencies"]["cns"]
    assert after == before


def test_a_direct_reference_it_cannot_remove_stops_the_publish(tmp_path):
    copy = tmp_path / "pyproject.toml"
    copy.write_text('[project.optional-dependencies]\nx = [\n    "a @ git+https://example.invalid/a.git@v1",\n]\n')
    done = _drop(copy)
    assert done.returncode == 1
    assert "PyPI will refuse" in done.stderr


def test_the_publish_workflow_drops_them_before_it_builds():
    drop = PUBLISH.index("run: .github/scripts/drop-direct-references.sh pyproject.toml")
    assert drop < PUBLISH.index("python -m build")
    assert re.search(r"uses: pypa/gh-action-pypi-publish@", PUBLISH[drop:])
