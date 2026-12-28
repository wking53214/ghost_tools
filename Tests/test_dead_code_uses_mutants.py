"""The proof that the help-text tests in Tests/test_dead_code_uses.py are not vacuous.

`registry["name"]` counts as a use because it may hand back the function. The
exception made for a help text has to stay an exception: each mutant either
closes it again or widens it to a lookup that could be dispatch.

The working tree is never modified.
"""
from __future__ import annotations

import pytest

from mutant_harness import assert_killed, run_tests_with_mutation

TESTS = "Tests/test_dead_code_uses.py"
_M = "ghost_buster/mechanical.py"

MUTANTS = [
    ("a help text keeps a dead function alive again", _M,
     "    return {name: keys for name, keys in tables.items() if uses[name] == reads[name] + 1}\n", "    return {}\n"),
    ("the second place that counts string keys forgets the exception", _M,
     "        elif isinstance(node, ast.Subscript) and not _reads_prose(node, prose):\n",
     "        elif isinstance(node, ast.Subscript):\n"),
    ("a table that is changed or handed over is trusted", _M,
     " if uses[name] == reads[name] + 1}\n", "}\n"),
    ("a dotted name counts as prose", _M,
     '                and " " in v.value.strip()}\n', "                }\n"),
    ("a table holding the function counts as prose", _M,
     "                and isinstance(v, ast.Constant) and isinstance(v.value, str)\n"
     '                and " " in v.value.strip()}\n', "                }\n"),
    ("a key of any table is looked up in every table", _M,
     "            and node.slice.value in prose.get(node.value.id, ()))\n",
     "            and any(node.slice.value in keys for keys in prose.values()))\n"),
]


@pytest.mark.parametrize("label,rel,old,new", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_dead_code_uses_mutant_is_killed(label, rel, old, new):
    assert_killed(label, TESTS, run_tests_with_mutation(TESTS, rel, old, new))


def test_dead_code_uses_tests_pass_unmutated():
    """A mutant is only judged against a suite that passes as written."""
    result = run_tests_with_mutation(TESTS, _M, "def _reads_prose(", "def _reads_prose(")
    assert result.returncode == 0, result.stdout[-2000:]
