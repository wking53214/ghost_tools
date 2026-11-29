"""--external: a package the caller declares third-party is not an unchecked seam (1.11.0).

From the CIRCUIT benchmark of 2026-11-29: almost every real library guards an import of an optional package it does not
ship (tqdm: pandas, numpy, keras), so a single-repository scan reported the boundary check as not run on all of them,
and every change judged downstream was held for it. Joining pandas's source is not what the check is for: it exists for
the seams between repositories of one system. The caller may now say which packages are third-party. A guarded import of
a declared package no longer counts; anything else, and dormant tests, still do; the names are printed.
"""
import json
import subprocess
import sys

from test_boundary import _collect_files

from ghost_buster.boundary import render_single_repo_notice


def _optional_dep(tmp_path, packages=("pandas",)):
    root = tmp_path / "lib"
    (root / "lib").mkdir(parents=True)
    (root / "lib" / "__init__.py").write_text("")
    body = "".join(f"try:\n    import {p}\nexcept ImportError:\n    {p.split('.')[0]} = None\n" for p in packages)
    (root / "lib" / "opt.py").write_text(body)
    return root


def test_an_undeclared_optional_import_is_still_a_seam(tmp_path):
    root = _optional_dep(tmp_path)
    notice = render_single_repo_notice(root, _collect_files(root))
    assert notice is not None and "pandas" in notice


def test_a_declared_package_is_not_a_seam(tmp_path):
    root = _optional_dep(tmp_path)
    assert render_single_repo_notice(root, _collect_files(root), ("pandas",)) is None


def test_a_submodule_import_is_declared_by_its_top_level_name(tmp_path):
    root = _optional_dep(tmp_path, ("keras.models",))
    assert render_single_repo_notice(root, _collect_files(root), ("keras",)) is None


def test_only_the_declared_package_is_excused(tmp_path):
    root = _optional_dep(tmp_path, ("pandas", "sibling_repo"))
    notice = render_single_repo_notice(root, _collect_files(root), ("pandas",))
    assert notice is not None and "sibling_repo" in notice and "pandas" not in notice


def test_dormant_tests_still_count_with_every_package_declared(tmp_path):
    root = _optional_dep(tmp_path)
    (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text(
        "import pytest\n\n\ndef test_x():\n    pytest.skip('sibling not available')\n")
    notice = render_single_repo_notice(root, _collect_files(root), ("pandas",))
    assert notice is not None and "dormant" in notice


def _scan(root, *extra):
    out = subprocess.run([sys.executable, "-m", "ghost_buster.cli", str(root), "--json", "--single-repo", *extra],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return json.loads(out.stdout), out.stderr


def test_the_cli_turns_the_gap_into_not_applicable_and_says_why(tmp_path):
    root = _optional_dep(tmp_path)
    data, _ = _scan(root)
    assert any(u["check"] == "boundary" and not u["by_request"] for u in data["unmeasured"])
    data, said = _scan(root, "--external", "pandas")
    assert not any(u["check"] == "boundary" for u in data["unmeasured"])
    assert "declared third-party by --external, not joined: pandas" in said

