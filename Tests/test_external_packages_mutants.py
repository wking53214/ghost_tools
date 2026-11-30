"""The proof that Tests/test_external_packages.py is not vacuous: with --external ignored, excusing everything, or
dropped by the CLI, those tests fail. The working tree is never modified."""

import pytest

from mutant_harness import assert_killed, run_tests_with_mutation

_THIS = "Tests/test_external_packages.py"
MUTANTS = [
    ("--external is ignored", "ghost_buster/boundary.py",
     '        reaches = [f for f in reaches if f.package.split(".")[0] not in set(external)]\n', ""),
    ("--external excuses every package", "ghost_buster/boundary.py",
     '        reaches = [f for f in reaches if f.package.split(".")[0] not in set(external)]\n',
     "        reaches = [] if external else reaches\n"),
    ("the CLI drops --external", "ghost_buster/pipeline.py",
     '        external = tuple(getattr(args, "external", None) or ())\n', "        external = ()\n"),
]


@pytest.mark.parametrize("label,rel,old,new", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_external_mutant_is_killed(label, rel, old, new):
    assert_killed(label, _THIS, run_tests_with_mutation(_THIS, rel, old, new))
