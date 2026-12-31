"""--orphan-files: what counts as used, and what is reported."""

import json

from ghost_buster.cli import main
from ghost_buster.orphans import scan


def _tree(tmp_path, files):
    for name, body in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return [tmp_path / n for n in files if n.endswith((".py", ".md"))]


def _orphans(tmp_path, files):
    findings, _ = scan(tmp_path, _tree(tmp_path, files))
    return sorted(f.summary.rsplit(" ", 1)[1] for f in findings)


SCRIPT = "def run():\n    pass\n\nif __name__ == '__main__':\n    run()\n"


def test_a_module_nothing_refers_to_is_reported(tmp_path):
    assert _orphans(tmp_path, {"pkg/__init__.py": "", "pkg/stale.py": "X = 1\n"}) == ["pkg/stale.py"]


def test_every_way_of_importing_counts(tmp_path):
    files = {
        "pkg/__init__.py": "from . import relative\nfrom pkg import named\nimport pkg.dotted\n",
        "pkg/relative.py": "", "pkg/named.py": "", "pkg/dotted.py": "",
        "src/lib/deep.py": "", "tool/helper.py": "", "tool/use.py": "import helper\nfrom lib.deep import x\n",
        "tests/test_use.py": "from tool import use\n", "pkg/only_tested.py": "",
        "tests/test_pkg.py": "from pkg import only_tested\n",
    }
    assert _orphans(tmp_path, files) == []


def test_a_mention_in_config_counts_and_a_mention_in_a_document_does_not(tmp_path):
    files = {
        "a.py": "", "b.py": "", "c.py": "",
        ".github/workflows/ci.yml": "run: python a.py\n",
        "Dockerfile": "CMD python -m b\n",
        "NOTES.md": "c.py was added last year.\n",
    }
    assert _orphans(tmp_path, files) == ["c.py"]


def test_a_script_a_document_names_is_left_alone(tmp_path):
    files = {"named.py": SCRIPT, "unnamed.py": SCRIPT, "README.md": "Run `python named.py`.\n"}
    assert _orphans(tmp_path, files) == ["unnamed.py"]


def test_a_baseline_naming_the_file_does_not_hide_it(tmp_path):
    files = {"stale.py": "X = 1\n", ".ghost_baseline.json": json.dumps(["stale.py"])}
    assert _orphans(tmp_path, files) == ["stale.py"]


def test_a_scanner_that_globs_python_files_silences_nothing(tmp_path):
    files = {"walk.py": "from pathlib import Path\nlist(Path('.').rglob('*.py'))\n" + SCRIPT, "stale.py": "",
             "ci.sh": "python walk.py\n"}
    assert _orphans(tmp_path, files) == ["stale.py"]


def test_a_name_held_in_a_variable_and_a_prefixed_import_count(tmp_path):
    files = {
        "run.sh": "python load.py\n",
        "load.py": "import importlib\nfor n in ['one']:\n    importlib.import_module(n)\n"
                   "    importlib.import_module(f'plugins.{n}')\n",
        "one.py": "", "plugins/__init__.py": "", "plugins/two.py": "", "stale.py": "",
    }
    assert _orphans(tmp_path, files) == ["stale.py"]


def test_a_folder_a_plugin_loader_reads_is_not_judged(tmp_path):
    files = {
        "plugins/__init__.py": "import pkgutil\nfor m in pkgutil.iter_modules(__path__):\n    pass\n",
        "plugins/one.py": "", "loose.py": "",
    }
    findings, report = scan(tmp_path, _tree(tmp_path, files))
    assert [f.summary.rsplit(" ", 1)[1] for f in findings] == ["loose.py"]
    assert report.unjudged_folders == ["plugins"]


def test_the_check_is_off_unless_asked_for_and_fails_the_run_when_on(tmp_path, capsys):
    _tree(tmp_path, {"stale.py": '"""Nothing uses this."""\nX = 1\n'})
    quiet = ["--json", "--no-tests", "--no-secrets", "--no-branches", "--no-project", "--no-structure",
             str(tmp_path)]
    assert main(quiet) == 0
    off = json.loads(capsys.readouterr().out)
    assert [r["by_request"] for r in off["unmeasured"] if r["check"] == "orphan_files"] == [True]
    assert main(["--orphan-files"] + quiet) == 1
    on = json.loads(capsys.readouterr().out)
    assert [f["detector"] for f in on["findings"]] == ["orphan_file"]
    assert main(["--orphan-files", "--accept"] + quiet) == 0
    capsys.readouterr()
    assert main(["--orphan-files"] + quiet) == 0
