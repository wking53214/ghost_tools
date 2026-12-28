"""SQL built from runtime parts, and SQL with no bounds.

Named first in every 2026 survey of AI-written code, for a structural
reason rather than a moral one: a model reproduces the patterns in its
training data, an f-string is by far the most common way SQL appears in
that data, and "make it work" never asks for a parameterised query.

The check is unusually clean because the safe form and the unsafe form
are different AST SHAPES, not different values -- one argument built at
runtime versus two with the values bound. So there is no threshold here
and no guessing at intent, and most of these tests pin the safe forms.
"""
from __future__ import annotations

import time

import pytest

from ghost_buster.mechanical import (
    detect_destructive_sql, detect_sql_injection, run_all,
)
from ghost_buster.schema import Severity


def _write(tmp_path, text, name="db.py"):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


UNSAFE = [
    ("f-string", 'def q(cur, uid):\n    cur.execute(f"SELECT * FROM users WHERE id = {uid}")\n'),
    ("concatenation", 'def q(cur, n):\n    cur.execute("SELECT * FROM t WHERE n = \'" + n + "\'")\n'),
    ("%-formatting", 'def q(cur, uid):\n    cur.execute("DELETE FROM s WHERE id = %s" % uid)\n'),
    (".format()", 'def q(cur, t):\n    cur.execute("UPDATE t SET a = 1 WHERE b = {}".format(t))\n'),
]


@pytest.mark.parametrize("how,src", UNSAFE, ids=[u[0] for u in UNSAFE])
def test_sql_built_at_runtime_and_executed_is_critical(tmp_path, how, src):
    findings = detect_sql_injection([_write(tmp_path, src)])
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].attributes["built_by"] == how


def test_nested_concatenation_is_found(tmp_path):
    """`"SELECT ..." + a + b` parses as BinOp(BinOp(...)), so checking the
    outer node's left operand finds a BinOp and misses the statement. That
    was the first version of this detector, and it missed the single most
    common way this bug is written by hand."""
    src = 'def q(cur, a, b):\n    cur.execute("SELECT * FROM t WHERE a = " + a + " AND b = " + b)\n'
    assert len(detect_sql_injection([_write(tmp_path, src)])) == 1


SAFE = [
    ("parameterised", 'def q(cur, uid):\n    cur.execute("SELECT * FROM t WHERE id = ?", (uid,))\n'),
    ("plain literal", 'def q(cur):\n    cur.execute("SELECT count(*) FROM t")\n'),
    ("an f-string that is not SQL",
     'def log(logger, n):\n    logger.info(f"selecting the best option for {n}")\n'),
    ("SQL built but never executed",
     'def build(uid):\n    return f"SELECT * FROM t WHERE id = {uid}"\n'),
    ("a formatted string passed to something else",
     'def go(client, uid):\n    client.send(f"SELECT * FROM t WHERE id = {uid}")\n'),
]


@pytest.mark.parametrize("label,src", SAFE, ids=[s[0] for s in SAFE])
def test_the_safe_form_is_not_reported(tmp_path, label, src):
    assert detect_sql_injection([_write(tmp_path, src)]) == []


def test_a_parameterised_call_is_safe_even_with_ugly_sql(tmp_path):
    src = ('def q(cur, a, b):\n'
           '    cur.execute("SELECT * FROM t WHERE a = ? AND b = ? ORDER BY c", (a, b))\n')
    assert detect_sql_injection([_write(tmp_path, src)]) == []


@pytest.mark.parametrize("call", ["executemany", "raw", "execute_query", "exec_driver_sql"])
def test_every_executor_spelling_counts(tmp_path, call):
    """An execute()-only rule misses executemany, Django's raw(), and
    SQLAlchemy's exec_driver_sql -- three of the four most common ways this
    code is actually written."""
    src = f'def q(cur, uid):\n    cur.{call}(f"SELECT * FROM t WHERE id = {{uid}}")\n'
    assert len(detect_sql_injection([_write(tmp_path, src)])) == 1


def test_a_non_sql_execute_is_not_reported(tmp_path):
    """`execute` is not a database-only method name. A task runner, a
    command object and a workflow step all have one, and a detector that
    reports every f-string passed to any `execute` fires constantly on code
    that touches no database at all."""
    src = 'def run(task, n):\n    task.execute(f"step {n} of the pipeline")\n'
    assert detect_sql_injection([_write(tmp_path, src)]) == []


def test_test_files_are_skipped(tmp_path):
    src = 'def q(cur, uid):\n    cur.execute(f"SELECT * FROM t WHERE id = {uid}")\n'
    assert detect_sql_injection([_write(tmp_path, src, "test_db.py")]) == []


def test_run_all_actually_calls_the_injection_detector(tmp_path):
    src = 'def q(cur, uid):\n    cur.execute(f"SELECT * FROM t WHERE id = {uid}")\n'
    assert "sql_injection" in {f.detector for f in run_all([_write(tmp_path, src)])}


# --------------------------------------------------------- destructive SQL

DESTRUCTIVE = [
    ("unbounded delete", 'def w(cur):\n    cur.execute("DELETE FROM audit_log")\n'),
    ("unbounded update", 'def w(cur):\n    cur.execute("UPDATE accounts SET balance = 0")\n'),
    ("truncate", 'def w(cur):\n    cur.execute("TRUNCATE TABLE staging")\n'),
]


@pytest.mark.parametrize("kind,src", DESTRUCTIVE, ids=[d[0] for d in DESTRUCTIVE])
def test_an_unbounded_statement_is_major(tmp_path, kind, src):
    findings = detect_destructive_sql([_write(tmp_path, src)])
    assert len(findings) == 1
    assert findings[0].severity == Severity.MAJOR
    assert findings[0].attributes["kind"] == kind


BOUNDED = [
    ("delete with a where", 'def w(cur):\n    cur.execute("DELETE FROM t WHERE id = 1")\n'),
    ("update with a where", 'def w(cur):\n    cur.execute("UPDATE t SET a = 1 WHERE id = 2")\n'),
    ("a select", 'def w(cur):\n    cur.execute("SELECT * FROM t")\n'),
    ("an insert", 'def w(cur):\n    cur.execute("INSERT INTO t VALUES (1)")\n'),
    ("prose mentioning delete", 'def w(logger):\n    logger.info("delete from the queue when done")\n'),
]


@pytest.mark.parametrize("label,src", BOUNDED, ids=[b[0] for b in BOUNDED])
def test_a_bounded_statement_is_not_reported(tmp_path, label, src):
    assert detect_destructive_sql([_write(tmp_path, src)]) == []


def test_a_multiline_update_with_a_where_is_not_reported(tmp_path):
    """The WHERE may be several lines below the SET."""
    src = ('def w(cur):\n'
           '    cur.execute("""\n'
           '        UPDATE accounts\n'
           '        SET balance = 0\n'
           '        WHERE closed = 1\n'
           '    """)\n')
    assert detect_destructive_sql([_write(tmp_path, src)]) == []


def test_an_interpolated_destructive_statement_is_left_to_the_other_detector(tmp_path):
    """An interpolated statement may carry a WHERE this scan cannot see,
    and sql_injection has more urgent things to say about it. The literal
    part here matches the unbounded-delete pattern exactly, so this test
    only means something because the detector refuses interpolated text --
    the first fixture used `f"DELETE FROM {t}"`, whose literal part is
    `DELETE FROM ` with no table, and passed for the wrong reason."""
    src = 'def w(cur, sfx):\n    cur.execute(f"DELETE FROM audit_log{sfx}")\n'
    assert detect_destructive_sql([_write(tmp_path, src)]) == []
    assert len(detect_sql_injection([_write(tmp_path, src)])) == 1


def test_run_all_actually_calls_the_destructive_detector(tmp_path):
    src = 'def w(cur):\n    cur.execute("DELETE FROM audit_log")\n'
    assert "destructive_sql" in {f.detector for f in run_all([_write(tmp_path, src)])}


def test_ghost_tools_own_source_is_clean():
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "ghost_buster"
    files = sorted(src.glob("*.py"))
    assert detect_sql_injection(files) == []
    assert detect_destructive_sql(files) == []


# ---------------------------------------- one step back (SWIZZLE's four escapes)

QUERY = 'f"SELECT id FROM users WHERE id = {uid}"'

THROUGH_A_NAME = [
    ("assigned on the line above", f"    sql = {QUERY}\n    cur.execute(sql)\n"),
    ("annotated", f"    sql: str = {QUERY}\n    cur.execute(sql)\n"),
    ("a walrus", f"    if (sql := {QUERY}):\n        cur.execute(sql)\n"),
    ("added to afterwards", f"    sql = {QUERY}\n    sql += ' LIMIT 1'\n    cur.execute(sql)\n"),
    ("one branch is unsafe",
     f"    if uid:\n        sql = {QUERY}\n    else:\n        sql = 'SELECT 1'\n    cur.execute(sql)\n"),
    ("used inside a later block", f"    sql = {QUERY}\n    with cur:\n        cur.execute(sql)\n"),
    ("rebound by its own call", f"    sql = {QUERY}\n    sql = cur.execute(sql)\n"),
]


@pytest.mark.parametrize("label,body", THROUGH_A_NAME, ids=[t[0] for t in THROUGH_A_NAME])
def test_a_statement_held_in_a_local_name_is_still_the_statement(tmp_path, label, body):
    findings = detect_sql_injection([_write(tmp_path, "def q(cur, uid):\n" + body)])
    assert [f.attributes["built_by"] for f in findings] == ["f-string"]


NOT_THROUGH_A_NAME = [
    ("the name holds a literal", "    sql = 'SELECT 1 WHERE a = ?'\n    cur.execute(sql, (uid,))\n"),
    ("replaced before the call", f"    sql = {QUERY}\n    sql = 'SELECT 1'\n    cur.execute(sql)\n"),
    ("built after the call", f"    sql = 'SELECT 1'\n    cur.execute(sql)\n    sql = {QUERY}\n    return sql\n"),
    ("built in a nested function",
     f"    sql = 'SELECT 1'\n\n    def other():\n        sql = {QUERY}\n        return sql\n    cur.execute(sql)\n"),
    ("a parameter", "    cur.execute(uid)\n"),
    ("not SQL", "    sql = f'step {uid}'\n    cur.execute(sql)\n"),
]


@pytest.mark.parametrize("label,body", NOT_THROUGH_A_NAME, ids=[t[0] for t in NOT_THROUGH_A_NAME])
def test_a_name_that_does_not_hold_the_built_statement_is_silent(tmp_path, label, body):
    assert detect_sql_injection([_write(tmp_path, "def q(cur, uid):\n" + body)]) == []


def _wrapped(tmp_path, wrapper, call):
    return detect_sql_injection([
        _write(tmp_path, wrapper, "db.py"),
        _write(tmp_path, f"def find(db, uid):\n    return {call}\n", "accounts.py")])


METHOD = "class Database:\n    def run(self, sql, values=()):\n        self.cur.execute(sql, values)\n"

WRAPPED = [
    ("a method", METHOD, f"db.run({QUERY})"),
    ("by keyword", METHOD, f"db.run(sql={QUERY})"),
    ("a function", "def run(cur, sql):\n    cur.execute(sql)\n", f"run(db, {QUERY})"),
    ("a staticmethod", "class D:\n    @staticmethod\n    def run(sql):\n        CUR.execute(sql)\n",
     f"db.run({QUERY})"),
    ("a wrapper around a wrapper",
     "def outer(sql):\n    inner(sql)\n\n\ndef inner(sql):\n    CUR.execute(sql)\n", f"outer({QUERY})"),
]


@pytest.mark.parametrize("label,wrapper,call", WRAPPED, ids=[w[0] for w in WRAPPED])
def test_a_projects_own_wrapper_is_an_executor(tmp_path, label, wrapper, call):
    findings = _wrapped(tmp_path, wrapper, call)
    assert [f.evidence.file.rsplit("/", 1)[-1] for f in findings] == ["accounts.py"]


NOT_WRAPPED = [
    ("it never executes", "def run(sql):\n    return sql.upper()\n", f"run({QUERY})"),
    ("the string is a bound value", METHOD, f"db.run('SELECT 1 WHERE a = ?', {QUERY})"),
    ("only forwards it as a value", "def run(v):\n    CUR.execute('SELECT ?', v)\n", f"run({QUERY})"),
    ("it replaces the parameter", "def run(sql):\n    sql = clean(sql)\n    CUR.execute(sql)\n", f"run({QUERY})"),
    ("the position is not known", "def run(cur, sql):\n    cur.execute(sql)\n", f"run(*uid, {QUERY})"),
    ("the statement is a literal", METHOD, "db.run('SELECT 1 WHERE a = ?', (uid,))"),
]


@pytest.mark.parametrize("label,wrapper,call", NOT_WRAPPED, ids=[w[0] for w in NOT_WRAPPED])
def test_a_function_that_does_not_execute_the_argument_is_not_a_wrapper(tmp_path, label, wrapper, call):
    assert _wrapped(tmp_path, wrapper, call) == []


@pytest.mark.parametrize("lead", ["-- audit: lookup\\n", "/* why */ ", "\\n  -- a\\n  -- b\\n"])
def test_a_leading_comment_does_not_hide_the_statement(tmp_path, lead):
    src = ('def q(cur, uid):\n'
           f'    cur.execute(f"{lead}SELECT * FROM t WHERE id = {{uid}}")\n'
           f'    cur.execute("{lead}DELETE FROM audit_log")\n')
    path = _write(tmp_path, src)
    found = detect_sql_injection([path])
    assert len(found) == 1
    assert found[0].attributes["statement"].startswith("SELECT")
    assert len(detect_destructive_sql([path])) == 1


def test_a_run_of_comments_does_not_stall_the_scan(tmp_path):
    """The first spelling of the comment pattern doubled its time with every
    two comments: 28 of them, ~5 seconds. A scanned file is untrusted input."""
    path = _write(tmp_path, "def q(cur):\n    cur.execute('" + "/*a*/" * 28 + "x')\n")
    started = time.perf_counter()
    assert detect_destructive_sql([path]) == []
    assert time.perf_counter() - started < 1


def test_a_comment_that_only_mentions_sql_is_not_a_statement(tmp_path):
    src = 'def q(task, uid):\n    task.execute(f"-- select one of {uid}")\n'
    assert detect_sql_injection([_write(tmp_path, src)]) == []


UNSAFE_FILE = f"def find(cur, uid):\n    cur.execute({QUERY})\n"


def _service(tmp_path, importer, name="service/testing/lookup.py", caller="service/api.py"):
    return detect_sql_injection([_write(tmp_path, UNSAFE_FILE, name), _write(tmp_path, importer, caller)])


@pytest.mark.parametrize("importer", [
    "from service.testing.lookup import find\n", "from service.testing import lookup\n",
    "import service.testing.lookup\n", "from .testing.lookup import find\n", "from .testing import lookup\n",
])
def test_a_folder_named_like_tests_does_not_hide_live_code(tmp_path, importer):
    assert len(_service(tmp_path, importer)) == 1


def test_liveness_passes_through_a_helper(tmp_path):
    files = [_write(tmp_path, UNSAFE_FILE, "service/testing/lookup.py"),
             _write(tmp_path, "from .lookup import find\n", "service/testing/helper.py"),
             _write(tmp_path, "from service.testing.helper import find\n", "service/api.py")]
    assert len(detect_sql_injection(files)) == 1


@pytest.mark.parametrize("importer,name,caller", [
    ("import os\n", "service/testing/lookup.py", "service/api.py"),
    ("import lookup\n", "service/testing/lookup.py", "service/api.py"),
    ("from other.testing.lookup import find\n", "service/testing/lookup.py", "service/api.py"),
    ("from .testing.lookup import find\n", "service/testing/lookup.py", "elsewhere/api.py"),
    ("from service.testing.lookup import find\n", "service/testing/lookup.py", "tests/test_api.py"),
    ("from service.testing.test_db import find\n", "service/testing/test_db.py", "service/api.py"),
], ids=["not imported", "another lookup", "another package", "another folder", "imported by a test", "a test file"])
def test_a_real_test_folder_stays_exempt(tmp_path, importer, name, caller):
    assert _service(tmp_path, importer, name, caller) == []
