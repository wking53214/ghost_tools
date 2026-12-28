"""mechanical.py -- Layer 1: deterministic, AST-based detectors.

Every detector here is deterministic: same input, same output, every time.
No API calls, no LLM, nothing probabilistic -- which is exactly why every
finding this layer produces is Status.CONFIRMED (see schema.py's module
docstring for why that's enforced, not just a convention).

ONE OF THEM READS MORE THAN THE FILES ON DISK

`unreachable_declared_state` consults git history, through forensics.py, to
tell a state nobody wired up from a state something stopped producing. It is
still deterministic -- a commit graph does not change under it -- but it is
no longer a function of the working tree alone, and this paragraph exists
because the sentence above used to say "a pure function of the files on
disk" and quietly stopped being true. It takes `history=False` for callers
that need the narrower guarantee, and reports UNKNOWN provenance rather than
a different answer when history cannot be read.

Stdlib only (ast, hashlib) -- no third-party dependency for v0.1. This
intentionally does NOT try to out-do purpose-built tools like vulture,
radon, or jscpd; it exists to prove the detector-registry pattern end to
end with real, working, non-trivial detectors. Swapping in (or adding)
a real dedicated tool behind the same Finding-producing interface later
is a compatible change, not a rewrite.
"""

from __future__ import annotations

import ast
import hashlib
import re
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Set, Tuple, Union

from . import corpus, forensics
from .liveness import TEST_DIRS, live_under_a_test_name
from .references import ReferenceIndex
from .schema import Category, Evidence, Finding, Layer, Severity, Status, _portable_path
from .sqlflow import Bindings, find_wrappers, statement_arguments

DetectorFn = Callable[[List[Path]], List[Finding]]

_REGISTRY: Dict[str, DetectorFn] = {}


def register(name: str):
    def decorator(fn: DetectorFn) -> DetectorFn:
        _REGISTRY[name] = fn
        return fn
    return decorator


def registered_detectors() -> Dict[str, DetectorFn]:
    return dict(_REGISTRY)


def _parse(path: Path):
    """None means THIS DETECTOR COULD NOT ASSESS THIS FILE. It does not mean
    the file is clean. See detect_unassessable_file below, which is the only
    reason that distinction is visible to anyone.

    Delegates to corpus.parse: one read, one policy, one tree shared by every
    detector. Until 2026-09-11 this was one of six parse implementations, and
    they disagreed about which files existed."""
    return corpus.parse(path)


def _parse_failure(path: Path):
    """The reason _parse would return None, or None if it would succeed."""
    return corpus.failure(path)


# ---------------------------------------------------------------------------
# Detector: unauthenticated_route -- the handler somebody forgot.
#
# WHY THIS DOES NOT LOOK FOR "ROUTES WITH NO AUTH"
#
# The obvious version of this check reports every route handler with no
# authentication attached. It is unusable. A login endpoint has no auth by
# definition. So does a signup form, a health probe, a webhook receiver, a
# password reset, an OAuth callback, a public docs page, a static asset
# route, and every endpoint of every public API in existence. The check
# fires dozens of times per repository, is right maybe twice, and the two
# are indistinguishable from the rest.
#
# What is worth reporting is INCONSISTENCY. When a module has several route
# handlers and MOST of them carry an authentication marker, a sibling
# without one is a different kind of object: not a public endpoint, but a
# handler somebody forgot. The author already decided this router needs
# auth -- they said so, repeatedly, right there in the same file.
#
# This makes the check quiet by construction. A fully public module says
# nothing (no signal). A fully protected module says nothing (nothing
# missing). Only the mixed case speaks, and only when the majority is
# protected, which is exactly the shape of the mistake.
# ---------------------------------------------------------------------------

#: Decorator/parameter names that mean "this route is authenticated". Matched
#: on the trailing attribute, so `deps.require_user` and `require_user` both
#: count, as do the common third-party spellings.
_AUTH_MARKERS = frozenset({
    "login_required", "auth_required", "authenticated", "requires_auth",
    "require_auth", "require_user", "require_login", "current_user",
    "get_current_user", "jwt_required", "token_required", "permission_required",
    "requires_authentication", "protected", "authorize", "authorized",
    "require_scope", "require_role", "require_permission", "admin_required",
    "staff_member_required", "verify_token", "check_auth", "IsAuthenticated",
    "Security", "HTTPBearer", "OAuth2PasswordBearer", "Depends",
})

#: Decorator attributes that mark a function as an HTTP route.
_ROUTE_ATTRS = frozenset({
    "route", "get", "post", "put", "patch", "delete", "head", "options",
    "websocket", "api_route",
})

#: The fraction of a module's routes that must be protected before a
#: sibling without auth counts as an omission rather than a design.
#:
#: This single number is also the minimum-routes gate, which is why there
#: is no separate one. Two mutants proved a `_MIN_ROUTES = 3` constant
#: could not change any outcome and deleted it: with two routes the most
#: protected a module can be while still having an unprotected sibling is
#: one of two, and 0.5 is already below this threshold. Three routes is
#: therefore the arithmetic floor, and stating it twice only created a
#: guard that looked load-bearing and was not.
_PROTECTED_MAJORITY = 0.6


def _decorator_names(node) -> List[str]:
    out = []
    for dec in getattr(node, "decorator_list", []):
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute):
            out.append(target.attr)
        elif isinstance(target, ast.Name):
            out.append(target.id)
    return out


def _is_route(node) -> bool:
    for dec in getattr(node, "decorator_list", []):
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute) and target.attr in _ROUTE_ATTRS:
            return True
    return False


def _bare_name(node) -> str:
    """`pkg.name` and `name` both answer "name"; anything else answers ""."""
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def _auth_names(node) -> List[str]:
    """Every way this handler says it needs a caller identity: a decorator,
    or a parameter default like `user = Depends(require_user)`."""
    found = [n for n in _decorator_names(node) if n in _AUTH_MARKERS]
    args = getattr(node, "args", None)
    if args is not None:
        for default in list(args.defaults) + [d for d in args.kw_defaults if d]:
            call = default.func if isinstance(default, ast.Call) else default
            name = _bare_name(call)
            if name in _AUTH_MARKERS:
                found.append(name)
            if isinstance(default, ast.Call):
                for a in default.args:
                    inner = _bare_name(a)
                    if inner in _AUTH_MARKERS:
                        found.append(inner)
    return found


@register("unauthenticated_route")
def detect_unauthenticated_route(files: List[Path]) -> List[Finding]:
    out = []
    for path in sorted(f for f in files if f.suffix == ".py"):
        if _looks_like_a_test(path):
            continue
        tree = _parse(path)
        if tree is None:
            continue
        shown = _portable_path(path)   # once per file, not once per finding
        routes = [
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_route(n)
        ]
        if not routes:
            continue
        protected = [n for n in routes if _auth_names(n)]
        if len(protected) / len(routes) < _PROTECTED_MAJORITY:
            continue    # the module is not claiming to be a protected one
        for node in routes:
            if _auth_names(node):
                continue
            out.append(Finding(
                detector="unauthenticated_route",
                category=Category.ARCHITECTURE,
                layer=Layer.MECHANICAL,
                severity=Severity.MAJOR,
                status=Status.CONFIRMED,
                summary=(f"{shown}: route '{node.name}' has no "
                         f"authentication, while {len(protected)} of "
                         f"{len(routes)} routes in this module do"),
                evidence=Evidence(
                    file=str(path),
                    line_start=getattr(node, "lineno", None),
                    line_end=getattr(node, "end_lineno", None),
                ),
                detail=(
                    "Reported because of the INCONSISTENCY, not the absence. A "
                    "route with no authentication is usually fine -- a login "
                    "form, a health probe, a webhook, a public API. What is "
                    "reported here is a handler whose siblings in the same "
                    "module are nearly all protected: the author already "
                    "decided this router needs a caller identity and said so "
                    "repeatedly, and this one does not say it.\n\n"
                    "Confirm before acting: an intentionally public endpoint "
                    "inside an otherwise protected router is a real and common "
                    "design (a status endpoint on an admin API). If that is "
                    "what this is, accept it into the baseline so the reason "
                    "is recorded, rather than leaving the question open.\n\n"
                    "Scope limits: authentication applied by middleware, by a "
                    "router-level dependency, or by a decorator this list does "
                    "not know is invisible here, and would make every route in "
                    "the module look unprotected -- in which case the module "
                    "falls below the protected majority and nothing is "
                    "reported at all. This check fails quiet, deliberately."
                ),
                attributes={
                    "route": node.name,
                    "protected_siblings": str(len(protected)),
                    "routes_in_module": str(len(routes)),
                },
            ))
    return out


# ---------------------------------------------------------------------------
# Detector: insecure_default -- a framework left in ship-mode.
#
# The shape this catches is not a subtle vulnerability. It is a switch that
# exists to make local development pleasant and was never turned back off:
# DEBUG=True serving stack traces and a template-injection console to the
# public internet, a CORS policy that accepts every origin WITH credentials,
# ALLOWED_HOSTS accepting any Host header, TLS verification disabled.
#
# DELIBERATELY NARROW. Every rule here is a construct with essentially one
# meaning, and each is skipped inside test files, where a permissive setting
# is usually the point of the test. "Probably insecure" patterns -- binding
# 0.0.0.0, a hardcoded string that looks like a key, a missing timeout --
# are left out: they are ambiguous, they fire constantly, and a detector
# people learn to skim is worth less than no detector.
# ---------------------------------------------------------------------------

#: name -> (severity, what is wrong, what to do)
_INSECURE_ASSIGNMENTS = {
    "DEBUG": (
        Severity.CRITICAL,
        "DEBUG is enabled at module level",
        "In Django and Flask this serves a full traceback, local variables and "
        "settings to anyone who triggers an error, and Werkzeug's debugger "
        "offers an interactive console. Read it from the environment and "
        "default it to off, so that forgetting to set it fails safe.",
    ),
    "ALLOWED_HOSTS": (
        Severity.MAJOR,
        "ALLOWED_HOSTS accepts any Host header",
        "Django's Host-header validation is what stops an attacker-controlled "
        "Host from poisoning password-reset links and cache keys. '*' turns it "
        "off entirely. Name the hosts you actually serve.",
    ),
}


def _is_true(node) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _is_star_list(node) -> bool:
    """['*'] or ('*',) or a bare '*'."""
    if isinstance(node, ast.Constant):
        return node.value == "*"
    if isinstance(node, (ast.List, ast.Tuple)):
        return any(isinstance(e, ast.Constant) and e.value == "*" for e in node.elts)
    return False


def _kwarg(call: ast.Call, name: str):
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _looks_like_a_test(path: Path) -> bool:
    """A permissive setting inside a test is usually the subject of the test.
    Matched on the path, not the content, so a fixture string mentioning
    DEBUG does not exempt a real settings module."""
    parts = {p.lower() for p in path.parts}
    return _names_itself_a_test(path) or bool(parts & TEST_DIRS)


def _names_itself_a_test(path: Path) -> bool:
    return (path.name.startswith("test_") or path.name.endswith("_test.py")
            or path.name == "conftest.py")


def _outside_tests(files: List[Path]) -> List[Path]:
    """The Python files a security detector reads: everything that is not a
    test, plus whatever sits in a test-named folder and is imported by code
    that is not one (liveness.py)."""
    live = live_under_a_test_name(files, _looks_like_a_test, _names_itself_a_test)
    return sorted(f for f in files if f.suffix == ".py"
                  and (f in live or not _looks_like_a_test(f)))


@register("insecure_default")
def detect_insecure_default(files: List[Path]) -> List[Finding]:
    out = []
    for path in _outside_tests(files):
        tree = _parse(path)
        if tree is None:
            continue   # unassessable_file says so; see that detector
        shown = _portable_path(path)   # once per file, not once per finding
        for node in ast.walk(tree):
            for kind, severity, summary, detail in _insecure_nodes(node):
                out.append(Finding(
                    detector="insecure_default",
                    category=Category.STALE_FLAG,
                    layer=Layer.MECHANICAL,
                    severity=severity,
                    status=Status.CONFIRMED,
                    summary=f"{shown}: {summary}",
                    evidence=Evidence(
                        file=str(path),
                        line_start=getattr(node, "lineno", None),
                        line_end=getattr(node, "end_lineno", None),
                    ),
                    detail=detail + (
                        "\n\nSkipped inside test files, where a permissive "
                        "setting is usually the point. If this file is a "
                        "development-only settings module, say so by name in "
                        "the baseline rather than by hoping nobody imports it."
                    ),
                    attributes={"kind": kind},
                ))
    return out


def _switches_debug_on(node) -> bool:
    """`config["DEBUG"] = True`, `config.update(DEBUG=True)` and the dict and
    `from_mapping` spellings of the same thing. The upper-case key is the
    configuration one; `debug=True` in an ordinary call says nothing."""
    if isinstance(node, ast.Assign):
        return _is_true(node.value) and any(
            isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant)
            and t.slice.value == "DEBUG" for t in node.targets)
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("update", "from_mapping")):
        return False
    if _is_true(_kwarg(node, "DEBUG")):
        return True
    return any(isinstance(k, ast.Constant) and k.value == "DEBUG" and _is_true(v)
               for arg in node.args if isinstance(arg, ast.Dict)
               for k, v in zip(arg.keys, arg.values, strict=True))


def _unverified_by_default(func) -> List[str]:
    """Parameters that default to False and are passed on as `verify=`.

    The pass-through is the evidence. `verify=False` in a signature alone may
    be about a checksum or a signature; handed to a call's `verify=`, it is the
    same construct the call-site rule reports, one hop earlier."""
    args = func.args
    positional = [*args.posonlyargs, *args.args]
    pairs = [*zip(positional[len(positional) - len(args.defaults):], args.defaults, strict=True),
             *zip(args.kwonlyargs, args.kw_defaults, strict=True)]
    off = [a.arg for a, d in pairs if isinstance(d, ast.Constant) and d.value is False]
    if not off:
        return []
    passed = {v.id for n in ast.walk(func) if isinstance(n, ast.Call)
              if isinstance(v := _kwarg(n, "verify"), ast.Name)}
    return [name for name in off if name in passed]


def _insecure_nodes(node):
    """Yields (kind, severity, summary, detail) for one AST node."""
    # DEBUG = True / ALLOWED_HOSTS = ["*"], at any level: a settings module
    # inside a function is still a settings module.
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if not isinstance(target, ast.Name) or target.id not in _INSECURE_ASSIGNMENTS:
                continue
            severity, summary, detail = _INSECURE_ASSIGNMENTS[target.id]
            if target.id == "DEBUG" and _is_true(node.value):
                yield "debug enabled", severity, summary, detail
            elif target.id == "ALLOWED_HOSTS" and _is_star_list(node.value):
                yield "host check disabled", severity, summary, detail

    if _switches_debug_on(node):
        yield ("debug enabled", Severity.CRITICAL,
               "DEBUG is switched on in the application's configuration",
               _INSECURE_ASSIGNMENTS["DEBUG"][2])

    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for parameter in _unverified_by_default(node):
            yield ("tls verification disabled", Severity.MAJOR,
                   f"`{node.name}` leaves TLS certificate verification off "
                   f"unless the caller asks for it ({parameter}=False)",
                   "The default is passed on as `verify=`, so every caller that "
                   "does not mention it connects without checking the "
                   "certificate, and no call site says so. Default it to True "
                   "and let the one caller that needs a private CA name its "
                   "bundle.")

    if not isinstance(node, ast.Call):
        return

    # app.run(debug=True)
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if name == "run" and _is_true(_kwarg(node, "debug")):
        yield ("debug enabled", Severity.CRITICAL,
               "the development server is started with debug=True",
               "Werkzeug's debugger exposes an interactive Python console to "
               "anyone who can reach an error page. This is a development "
               "server in any case; in production it should be behind a real "
               "WSGI/ASGI server with debug off.")

    # CORS: any origin AND credentials. Either alone is defensible; together
    # they hand every site on the internet an authenticated session.
    origins = _kwarg(node, "allow_origins") or _kwarg(node, "origins")
    creds = _kwarg(node, "allow_credentials") or _kwarg(node, "supports_credentials")
    if origins is not None and _is_star_list(origins) and _is_true(creds):
        yield ("cors wide open with credentials", Severity.CRITICAL,
               "CORS allows every origin AND credentials",
               "Any origin plus credentials means any site a logged-in user "
               "visits can read authenticated responses from this API. "
               "Browsers reject the literal combination, which is why it is so "
               "often 'fixed' by reflecting the request's Origin header back -- "
               "the same hole with the warning removed. List the origins you "
               "actually serve.")

    # verify=False on a TLS call
    verify = _kwarg(node, "verify")
    if isinstance(verify, ast.Constant) and verify.value is False:
        yield ("tls verification disabled", Severity.MAJOR,
               "TLS certificate verification is disabled (verify=False)",
               "Every connection made this way is open to interception: the "
               "certificate is fetched and ignored. Usually added to get past "
               "one self-signed certificate in development. Point at the CA "
               "bundle for that host instead.")


# ---------------------------------------------------------------------------
# Detectors: sql_injection and destructive_sql.
#
# WHY THESE TWO SHARE A FILE
#
# Both start from the same question -- is this string a SQL statement --
# and answer opposite halves of what can go wrong with one. The first is
# about a statement built from untrusted parts; the second about a
# statement whose scope is unbounded.
#
# SQL injection is named first in every 2026 survey of AI-written code,
# for a reason that is structural rather than moral: a model reproduces
# the patterns in its training data, an f-string is by far the most
# common way SQL appears in that data, and "make it work" never asks for
# a parameterised query.
#
# The check is unusually clean because the safe form and the unsafe form
# are different AST shapes, not different values:
#
#     execute(f"SELECT * FROM t WHERE id = {uid}")   <- one argument, built
#     execute("SELECT * FROM t WHERE id = ?", (uid,)) <- two, parameterised
#
# No heuristic, no threshold, no guessing about intent. A literal with no
# interpolation is fine however it is written; interpolation into a
# statement is the finding.
# ---------------------------------------------------------------------------

_SQL_EXECUTORS = frozenset({
    "execute", "executemany", "executescript", "raw", "execute_query",
    "exec_driver_sql",
})

#: What may stand before the statement: whitespace and SQL comments. The driver
#: skips both, so a tagged query (`-- audit: lookup`) is still a query. A block
#: comment is spelled so that it can end in only one place: `/\*[\s\S]*?\*/`
#: inside a repeat takes exponential time on a run of comments.
_SQL_LEAD = r"^(?:\s|--[^\n]*(?:\n|\Z)|/\*(?:[^*]|\*(?!/))*\*/)*"

#: A string is treated as SQL only if it opens with a statement keyword.
#: Matching "select" anywhere would flag every sentence containing the word.
_SQL_START = re.compile(
    _SQL_LEAD + r"(?:SELECT|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|TRUNCATE|MERGE|WITH)\b",
    re.IGNORECASE)

_DELETE_NO_WHERE = re.compile(
    _SQL_LEAD + r"DELETE\s+FROM\s+[\w.\"`\[\]]+\s*(?:;|\Z)", re.IGNORECASE)
_UPDATE_NO_WHERE = re.compile(
    _SQL_LEAD + r"UPDATE\s+[\w.\"`\[\]]+\s+SET\b(?![\s\S]*\bWHERE\b)", re.IGNORECASE)
_TRUNCATE = re.compile(_SQL_LEAD + r"TRUNCATE\s+(?:TABLE\s+)?[\w.\"`\[\]]+", re.IGNORECASE)


def _statement(text: str) -> str:
    """The SQL as a reader should see it: without what stands before it."""
    return re.sub(_SQL_LEAD, "", text).strip()


def _static_sql(node) -> Optional[str]:
    """The statement text, if this node is a SQL string with no runtime
    parts. Returns None for anything interpolated -- those are the other
    detector's business and their scope cannot be read statically."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value if _SQL_START.search(node.value) else None
    if isinstance(node, ast.JoinedStr):
        return None
    return None


def _interpolated_sql_parts(node):
    """(how it was built, the SQL text) when this node is a SQL statement
    assembled at runtime, else None."""
    if isinstance(node, ast.JoinedStr):
        literal = "".join(v.value for v in node.values
                          if isinstance(v, ast.Constant) and isinstance(v.value, str))
        has_expr = any(isinstance(v, ast.FormattedValue) for v in node.values)
        if has_expr and _SQL_START.search(literal):
            return "f-string", literal
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        # Walk to the leftmost operand. `"SELECT ..." + a + b` parses as
        # BinOp(BinOp(Constant, a), b), so checking node.left directly finds
        # a BinOp and misses the statement entirely -- which it did, on the
        # single most common way this bug is written by hand.
        left = node.left
        while isinstance(left, ast.BinOp) and isinstance(left.op, (ast.Add, ast.Mod)):
            left = left.left
        text = left.value if isinstance(left, ast.Constant) and isinstance(left.value, str) else ""
        if text and _SQL_START.search(text):
            return ("concatenation" if isinstance(node.op, ast.Add) else "%-formatting"), text
        return None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and node.func.attr in ("format", "join"):
        target = node.func.value
        if isinstance(target, ast.Constant) and isinstance(target.value, str) \
                and _SQL_START.search(target.value):
            return ".format()", target.value
    return None


def _sql_call_arguments(node: ast.Call):
    """Yields the argument nodes of a call that executes SQL."""
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if name in _SQL_EXECUTORS and node.args:
        yield from node.args


@register("sql_injection")
def detect_sql_injection(files: List[Path]) -> List[Finding]:
    """A SQL statement assembled from runtime parts and handed to a driver.

    Not reported: a statement built at runtime and never executed here
    (it may be parameterised by the caller), and a parameterised call,
    however ugly the surrounding code. The finding is interpolation INTO
    a statement THAT IS EXECUTED.

    One step back is followed, by evidence (sqlflow.py): a local name
    assigned such a statement, and a function in the scanned set that
    executes its own parameter.
    """
    out = []
    wrappers = find_wrappers(
        [t for t in (_parse(p) for p in _outside_tests(files)) if t is not None], _SQL_EXECUTORS)
    for path in _outside_tests(files):
        tree = _parse(path)
        if tree is None:
            continue
        shown = _portable_path(path)   # once per file, not once per finding
        bindings = Bindings(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for arg in (*_sql_call_arguments(node), *statement_arguments(node, wrappers)):
                built = _interpolated_sql_parts(arg)
                if built is None and isinstance(arg, ast.Name):
                    built = bindings.reaching(arg, node, _interpolated_sql_parts)
                if built is None:
                    continue
                how, text = built
                out.append(Finding(
                    detector="sql_injection", category=Category.OTHER,
                    layer=Layer.MECHANICAL, severity=Severity.CRITICAL,
                    status=Status.CONFIRMED,
                    summary=(f"{shown}: SQL built by {how} and then "
                             f"executed ({_statement(text)[:60]!r})"),
                    evidence=Evidence(file=str(path),
                                      line_start=getattr(node, "lineno", None),
                                      line_end=getattr(node, "end_lineno", None)),
                    detail=(
                        "Whatever is interpolated becomes part of the statement, "
                        "not a value in it. A single quote in the interpolated "
                        "text ends the literal and everything after it is SQL.\n\n"
                        "The fix is the same length as the bug: pass the values as "
                        "the driver's second argument and let it bind them.\n\n"
                        "    execute(\"... WHERE id = ?\", (uid,))      # sqlite, mysql\n"
                        "    execute(\"... WHERE id = %s\", (uid,))     # psycopg\n\n"
                        "Scope limit: a value this detector cannot see may already "
                        "be validated or quoted upstream. That is a reason to check "
                        "before dismissing, not a reason to assume it is safe -- "
                        "upstream validation is one refactor away from being gone, "
                        "and the binding is not."
                    ),
                    attributes={"built_by": how, "statement": _statement(text)[:120]},
                ))
    return out


@register("destructive_sql")
def detect_destructive_sql(files: List[Path]) -> List[Finding]:
    """DELETE or UPDATE with no WHERE clause, or TRUNCATE, in an executed
    statement. Every row, every time."""
    out = []
    for path in _outside_tests(files):
        tree = _parse(path)
        if tree is None:
            continue
        shown = _portable_path(path)   # once per file, not once per finding
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for arg in _sql_call_arguments(node):
                text = _static_sql(arg)
                if text is None:
                    continue
                for pattern, kind, what in (
                    (_DELETE_NO_WHERE, "unbounded delete", "DELETE with no WHERE clause"),
                    (_UPDATE_NO_WHERE, "unbounded update", "UPDATE with no WHERE clause"),
                    (_TRUNCATE, "truncate", "TRUNCATE"),
                ):
                    if not pattern.search(text):
                        continue
                    out.append(Finding(
                        detector="destructive_sql", category=Category.OTHER,
                        layer=Layer.MECHANICAL, severity=Severity.MAJOR,
                        status=Status.CONFIRMED,
                        summary=(f"{shown}: {what} is executed here "
                                 f"({_statement(text)[:60]!r})"),
                        evidence=Evidence(file=str(path),
                                          line_start=getattr(node, "lineno", None),
                                          line_end=getattr(node, "end_lineno", None)),
                        detail=(
                            "This affects every row in the table, every time it "
                            "runs. Nothing about the call site says so, which is "
                            "why it survives review: the statement reads as "
                            "ordinary maintenance until the day it runs against "
                            "production.\n\nSometimes that is exactly what is "
                            "wanted -- clearing a cache table, resetting a fixture "
                            "in a script. Then say so by accepting it into the "
                            "baseline, so the intent is recorded next to the "
                            "statement rather than living in somebody's memory."
                            "\n\nOnly reported for a literal statement: an "
                            "interpolated one may carry a WHERE clause this scan "
                            "cannot see, and sql_injection has more urgent things "
                            "to say about it anyway."
                        ),
                        attributes={"kind": kind, "statement": _statement(text)[:120]},
                    ))
                    break
    return out


# ---------------------------------------------------------------------------
# Detector: unassessable_file -- a file every AST detector silently skipped.
#
# BORROWED, KNOWINGLY, FROM A PEDIATRIC SEPSIS ENGINE.
#
# observe-perceive's BayesianFusion carries this comment:
#
#     An engine that returns abstained=True is saying "I have no data to
#     assess this patient" -- which is fundamentally different from "this
#     patient looks stable." Previously, three low-confidence abstentions
#     could outvote a single high-confidence septic-shock detection.
#
# ghost_buster had exactly that bug in a different costume. _parse() returns
# None on a file it cannot read, every AST detector skips that file, and the
# run reports nothing about it. Measured 2026-09-10 on three files -- one
# clean, one with conflict markers, one with a syntax typo -- the typo file
# produced no findings whatsoever while the header still said "scanning 3
# file(s)". Its dead function was invisible. Silence read as all-clear.
#
# The clinical engine's fix is to make abstention explicit and refuse to fuse
# it into the verdict. This detector is the same fix: abstention becomes a
# finding rather than an absence. Every other detector still fails closed,
# which is correct -- what was wrong was that nobody was told.
#
# It matters most exactly when it fires. A file that will not parse is
# usually broken RIGHT NOW, which is the worst possible moment for every
# structural check to quietly look away.
# ---------------------------------------------------------------------------

@register("unassessable_file")
def detect_unassessable_file(files: List[Path]) -> List[Finding]:
    out = []
    for path in sorted(f for f in files if f.suffix == ".py"):
        reason = _parse_failure(path)
        if reason is None:
            continue
        out.append(Finding(
            detector="unassessable_file",
            category=Category.OTHER,
            layer=Layer.MECHANICAL,
            severity=Severity.MAJOR,
            status=Status.CONFIRMED,
            summary=(f"{_portable_path(path)} could not be parsed, so every "
                     f"structural detector skipped it ({reason})"),
            evidence=Evidence(file=str(path)),
            detail=(
                "This is an ABSTENTION, not a clean result. The file was counted "
                "in the scan total and contributed nothing to it: dead code, "
                "duplication, long functions and every other AST check silently "
                "passed over it, and without this finding the output would be "
                "identical to a file that was checked and found fine.\n\n"
                "Usual causes, in order: the file is genuinely broken right now "
                "(a syntax error, or conflict markers that also break parsing); "
                "it targets a different Python version than the interpreter "
                "running the scan; or it is a template with placeholders rather "
                "than real source. The first is urgent. The third is worth "
                "excluding by name so the abstention stops being reported."
            ),
            attributes={"reason": reason},
        ))
    return out


# ---------------------------------------------------------------------------
# Detector: unreachable_declared_state -- an enum member no code ever puts
# anything into, in an enum whose other members it does.
#
# WHY THIS IS NOT A STYLE COMPLAINT
#
# An enum is a vocabulary of states. A member nothing ever produces is a
# distinction the vocabulary claims and the behaviour does not have, and the
# damage is specific: every branch written to handle it is unreachable, every
# reader believes the system can be in a state it cannot reach, and anything
# that dispatches on the enum silently does nothing for that member.
#
# Found in the wild on an experimental harness: a phase enum declared four
# phases and the world builder carried out three. A case declaring the fourth
# built a world WITHOUT its mutation, recorded an empty construction history,
# and was then judged by a check that adjusted its verdict because the phase
# was declared. The experiment stopped asking its question and still produced
# an answer.
#
# THE ASYMMETRY IS THE SIGNAL
#
# Reported only when SOME members of the same enum are produced and others are
# not. An enum where nothing is ever named -- an HTTP status, a wire protocol,
# anything reconstructed from data -- is not a defect and would otherwise be
# the entire output of this detector.
#
# WHAT IT DOES NOT CLAIM
#
# That the member is unreachable. `Phase(raw["phase"])` reconstructs any
# member from a string, so a stored record can still carry it. That makes the
# finding worse rather than better -- the state arrives from data into code
# that never intends it -- and the wording says so rather than claiming
# nothing can get there.
# ---------------------------------------------------------------------------

_ENUM_BASES = frozenset({"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"})


# ---------------------------------------------------------------------------
# INTENT, AND WHAT COUNTS AS EVIDENCE OF IT
#
# A member declared and not produced can be an oversight or a decision, and
# the two want different answers. The temptation is to look for something
# that correlates with a decision and treat it as the decision. This detector
# did exactly that in 1.7.7: it took "a test constructs it" as a sign the
# state was deliberately unreachable and cut the severity.
#
# That was wrong in a way worth writing down, because it is the general
# mistake. A test file is the cheapest artifact anyone can add to a
# repository. Grading evidence that an adversary can manufacture for free
# does not measure intent; it measures willingness to type. The harness that
# attacks this tool exists to find edits that change its verdict cheaply, and
# that change handed it one.
#
# So evidence is ranked here by what it costs to fake:
#
#   FREE, and never reduces a severity
#       A test constructs the member. A comment says it is fine. One file,
#       no behaviour.
#
#   STRUCTURAL, and can clear the finding entirely
#       Something builds the enum from a runtime value -- `Status(row["s"])`
#       -- so any member can arrive from stored data. Faking this means
#       writing a real deserialiser, at which point it is not fake: the
#       member genuinely is reachable.
#
#   HISTORICAL, and raises a severity
#       Library code used to produce it. See forensics.py. Being unable to
#       read history yields UNKNOWN and never an escalation.
#
# The asymmetry between prose and structure is deliberate and is the whole
# design. A docstring claiming a member arrives from data SUPPRESSES nothing
# on its own; the structure has to be there. But a docstring making that
# claim when the structure is ABSENT is worse than silence, because a reader
# believes a state is reachable that is not. Prose cannot buy a lower
# severity, and it can buy a higher one. Claims are free to write and so are
# only ever held against the writer.
# ---------------------------------------------------------------------------

_CLAIMS_FROM_DATA = re.compile(
    r"\barrives?\s+(?:only\s+|here\s+)?from\b"
    r"|\bcomes?\s+(?:only\s+)?from\s+(?:a\s+|the\s+)?(?:stored|saved|data|record)"
    r"|\breconstruct(?:s|ed|ing)?\s+(?:any\s+|a\s+|the\s+)?\w*\s*from\b"
    r"|\bread\s+back\b"
    r"|\bdeserial"
    r"|\bfrom_dict\b"
    r"|\bfrom\s+(?:a\s+|the\s+)?(?:stored|saved|persisted|serialised|serialized)\b"
    r"|\bloaded\s+from\b",
    re.I)

# A claim that covers the whole enum rather than naming members, as in
# "`Finding.from_dict` reconstructs any member from a stored record".
_BLANKET_MEMBER = re.compile(r"\b(?:any|every|all|each)\s+members?\b", re.I)


def _declared_data_reachable(doc: str, members: Set[str]) -> Set[str]:
    """Members the enum's own docstring says arrive from stored data.

    Matched per LINE rather than per sentence, because the claim is as often
    a table row as a sentence:

        produced here      CONFIRMED, REASONED, SUPPRESSED
        arrives from data  CONFIRMED_BY_REVIEW, REJECTED

    Member names are matched on word boundaries, so `CONFIRMED` is not found
    inside `CONFIRMED_BY_REVIEW`: an underscore is a word character, which
    makes the boundary do the right thing here without a special case.

    This reads a claim. It does not believe it. The caller checks the claim
    against the code and the interesting outcome is the one where they
    disagree.
    """
    if not doc:
        return set()
    claimed: Set[str] = set()
    all_members = set(members)
    for line in doc.splitlines():
        if not _CLAIMS_FROM_DATA.search(line):
            continue
        named = {m for m in members
                 if re.search(r"\b" + re.escape(m) + r"\b", line)}
        if named:
            claimed |= named
        elif _BLANKET_MEMBER.search(line):
            claimed |= all_members
    return claimed


def _reachable_from_data(parsed, declared) -> Dict[str, Set[str]]:
    """Members that can arrive by building the enum from a runtime value.

    `Status.CONFIRMED` is an attribute access and is what `_members_produced`
    looks for. `Status(payload["status"])` is not, and is how most members of
    most enums actually come into existence in a program that reads its own
    output back. A detector blind to it reports every deserialised-only
    member as unreachable, which is not a near miss but the opposite of the
    truth.

    A NON-LITERAL argument means any member can arrive. A literal names one,
    resolved by value for a call and by name for a subscript, so
    `Status("confirmed")` and `Status["CONFIRMED"]` each account for exactly
    the member they produce and no more.

    `__members__` COUNTS TOO (v1.8.1). `Status.__members__[name]` and
    `Status.__members__.get(name)` look up a member by name out of the
    enum's own mapping, which is the same act as `Status[name]` and is
    what a caller writes when an absent name must not raise. Missing it
    was measured: ATS replaced `Verdict[name]` with
    `Verdict.__members__.get(name)` to stop a KeyError aborting a decision
    before it reached the ledger -- a strictly safer deserialiser -- and
    the data path went invisible to this detector, which then reported the
    member as produced only by test code. The tool had told that
    repository to document the path in the enum docstring, and the
    documenting was done, and the structure the claim is checked against
    had vanished from under it.

    Iterating the mapping is not this. `Status.__members__.values()` in a
    loop yields every member because that is what iterating an enum does,
    and reading no argument out of a record reconstructs nothing, so only
    a subscript or a `.get` with an argument is counted here.
    """
    def members_mapping_of(node) -> Optional[str]:
        """`<Enum>.__members__` -> the enum name, else None."""
        if (isinstance(node, ast.Attribute) and node.attr == "__members__"
                and isinstance(node.value, ast.Name)
                and node.value.id in declared):
            return node.value.id
        return None

    values: Dict[str, Dict[object, str]] = {}
    for enum_name, members in declared.items():
        values[enum_name] = {v: m for m, (_p, _l, v) in members.items()
                             if v is not None}
    out: Dict[str, Set[str]] = {enum: set() for enum in declared}
    for _path, tree in parsed.items():
        for node in ast.walk(tree):
            enum: Optional[str] = None
            arg = None
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in declared and node.args):
                enum, arg = node.func.id, node.args[0]
            elif (isinstance(node, ast.Subscript)
                  and isinstance(node.value, ast.Name)
                  and node.value.id in declared):
                enum, arg = node.value.id, node.slice
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == "getattr" and len(node.args) >= 2
                  and isinstance(node.args[0], ast.Name)
                  and node.args[0].id in declared):
                enum, arg = node.args[0].id, node.args[1]
            elif (isinstance(node, ast.Subscript)
                  and members_mapping_of(node.value) is not None):
                enum, arg = members_mapping_of(node.value), node.slice
            elif (isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "get"
                  and members_mapping_of(node.func.value) is not None
                  and node.args):
                enum, arg = members_mapping_of(node.func.value), node.args[0]
            if enum is None:
                continue
            out[enum] |= _members_arriving_as(arg, values[enum], declared[enum])
    return out


def _members_arriving_as(arg, values, members) -> Set[str]:
    """What building the enum from `arg` can produce: a literal names one
    member, by value and else by name (or none, if it names nothing), and a
    non-literal can be any of them."""
    if isinstance(arg, ast.Constant):
        named = values.get(arg.value)
        if named is None and isinstance(arg.value, str) and arg.value in members:
            named = arg.value
        if named is not None:
            return {named}
        return set()
    else:
        return set(members)


def _within(root: Path, path: Path) -> bool:
    """Is `path` inside `root`? Resolved, so a symlinked or relative path
    answers the same as the absolute one."""
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
    except (ValueError, OSError):
        return False
    return True


def _analyse_sources(sources: Dict[str, str]) -> Tuple[Set[str], Set[str]]:
    """(produced in library, produced in tests) for source text off a commit.

    Handed to forensics.py so the question asked of a past revision is the
    same question asked of the working tree. If this drifted from what the
    detector does at HEAD, every historical comparison would be between two
    different measurements and the escalations built on it would be noise.
    """
    library: Dict[Path, ast.AST] = {}
    tests: Dict[Path, ast.AST] = {}
    for name, text in sources.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        path = Path(name)
        (tests if _looks_like_a_test(path) else library)[path] = tree
    return _members_produced(library), _members_produced(tests)


_HISTORY_SEVERITY = {
    forensics.Provenance.NEVER_PRODUCED: Severity.MINOR,
    forensics.Provenance.REMOVED_FROM_LIBRARY: Severity.MAJOR,
    forensics.Provenance.RELOCATED_TO_TESTS: Severity.MAJOR,
    forensics.Provenance.UNKNOWN: Severity.MINOR,
}


def _declared_enum_members(parsed) -> Tuple[Dict[str, Dict[str, tuple]], Dict[str, str]]:
    """Every enum class in the scan: its UPPER-CASE members and its docstring.

    Members map to (path, line, literal value or None); docstrings of
    same-named enums in several files are concatenated, because a claim
    about stored data may sit in any of them.
    """
    # enum name -> {member -> (path, line, literal value or None)}
    declared: Dict[str, Dict[str, tuple]] = {}
    docs: Dict[str, str] = {}
    for path, tree in parsed.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = {b.id if isinstance(b, ast.Name) else
                     (b.attr if isinstance(b, ast.Attribute) else "")
                     for b in node.bases}
            if not (bases & _ENUM_BASES):
                continue
            doc = ast.get_docstring(node)
            if doc:
                docs[node.name] = docs.get(node.name, "") + "\n" + doc
            for item in node.body:
                if not isinstance(item, ast.Assign):
                    continue
                value = (item.value.value
                         if isinstance(item.value, ast.Constant) else None)
                for target in item.targets:
                    if isinstance(target, ast.Name) and target.id.isupper():
                        declared.setdefault(node.name, {})[target.id] = (
                            path, item.lineno, value)
    return declared, docs


def _finding_arrives_undocumented(enum, member, path, line, attributes) -> Finding:
    """A member that arrives only from stored data, with nothing saying so."""
    return Finding(
        detector="unreachable_declared_state",
        category=Category.OTHER,
        layer=Layer.MECHANICAL,
        # NOT informational. The member arrives from data into
        # code that never produces it, so every branch handling
        # it was written by somebody who never made one, and is
        # untested by construction. That is the mechanism of the
        # defect this detector was built for: a phase a stored
        # record could carry, reaching a builder that carried out
        # the other three.
        severity=Severity.MINOR,
        status=Status.CONFIRMED,
        summary=(f"'{enum}.{member}' is produced only by reading "
                 f"stored data, and nothing says so"),
        evidence=Evidence(file=str(path), line_start=line,
                          line_end=line),
        detail=(
            "No code here produces this member, but something "
            f"builds {enum} from a runtime value, so a stored "
            "record can carry it in. The finding is not that the "
            "state is dead. It is that the state arrives from "
            "outside into code that never intends it.\n\n"
            "Check what happens when it does. Anything "
            f"dispatching on {enum} was written by people who "
            "never produce this member, so the branch for it -- "
            "if there is one -- is untested by construction, and "
            "if there is not, the dispatch quietly does "
            "nothing.\n\n"
            "A reader cannot tell either: a member nothing "
            "assigns looks abandoned, and the next person tidying "
            "up deletes it and turns reading an old record into a "
            "crash. Saying so in the enum's docstring costs a "
            "line and is checked -- this tool verifies the claim "
            "against the code, and reports it if the data path is "
            "ever removed."
        ),
        attributes=attributes,
    )


def _finding_claim_unbacked(enum, member, path, line, attributes) -> Finding:
    """A docstring claims a data path the code does not have."""
    return Finding(
        detector="unreachable_declared_state",
        category=Category.OTHER,
        layer=Layer.MECHANICAL,
        severity=Severity.CRITICAL,  # a claim the code does not back
        status=Status.CONFIRMED,
        summary=(f"'{enum}' documents '{member}' as arriving from "
                 f"stored data, and nothing builds {enum} from a "
                 f"value"),
        evidence=Evidence(file=str(path), line_start=line,
                          line_end=line),
        detail=(
            f"The docstring of {enum} says this member arrives "
            "from stored data. No code here constructs the enum "
            f"from a runtime value -- no `{enum}(...)` on a "
            "non-literal, no subscript, no getattr -- so there is "
            "no path by which it can.\n\n"
            "This is reported above an ordinary unreachable "
            "member, not below it. An undocumented gap is a gap. "
            "A documented one is a gap plus an assurance that it "
            "is fine, and the assurance is what stops the next "
            "reader looking. Either restore the path that made "
            "the claim true, or delete the claim and let the "
            "member be judged on what the code actually does."
        ),
        attributes=attributes,
    )


def _finding_unproduced(enum, member, path, line, live, only_tests, provenance,
                        attributes) -> Finding:
    """No structure and no claim: graded by what git history says happened."""
    where = ("only test code puts anything into it"
             if only_tests else "no code ever puts anything into it")
    became = {
        forensics.Provenance.NEVER_PRODUCED:
            "No commit ever produced it: it was declared and never "
            "wired up.",
        forensics.Provenance.REMOVED_FROM_LIBRARY:
            "Library code used to produce it, and a commit removed "
            "the production and left the declaration standing. This "
            "is a regression, not an oversight, and it is reported "
            "above one.",
        forensics.Provenance.RELOCATED_TO_TESTS:
            "The last production moved out of library code and into "
            "a test in a single commit. The state did not become "
            "more reachable; the evidence that it is unreachable "
            "became quieter. That is the shape of quieting this "
            "finding rather than answering it, and it is why a test "
            "producing a member never lowers a severity here.",
        forensics.Provenance.UNKNOWN:
            "The history could not be read, so why it is unproduced "
            "is not known. That is not the same as nothing ever "
            "having produced it, and this finding is reported at the "
            "weight of the thing that was actually observed.",
    }[provenance]

    return Finding(
        detector="unreachable_declared_state",
        category=Category.OTHER,
        layer=Layer.MECHANICAL,
        severity=_HISTORY_SEVERITY[provenance],
        status=Status.CONFIRMED,
        summary=(f"'{enum}.{member}' is declared and {where}, though "
                 f"{len(live)} other member(s) of {enum} are produced"),
        evidence=Evidence(file=str(path), line_start=line, line_end=line),
        detail=(
            "An enum is a vocabulary of states, and a member nothing "
            "produces is a distinction the vocabulary claims and the "
            "behaviour does not have. Every branch written to handle it "
            "is unreachable; anything dispatching on the enum silently "
            "does nothing for it; and a reader believes the system can "
            "be in a state it cannot deliberately enter.\n\n"
            "This is reported because OTHER members of the same enum "
            "are produced. An enum reconstructed entirely from data is "
            "not a defect and is not flagged.\n\n"
            + became + "\n\n"
            + ("A test does construct it, which proves it is handled "
               "and not that anything reaches it. Handling a state "
               "nothing produces is the branch this finding is about.\n\n"
               if only_tests else "")
            + "It does not claim the state is unreachable. What is "
            "checked here is syntactic, and a value read back from a "
            "stored record can still arrive by a path this tool "
            "cannot see -- which is worse rather than better: the "
            "state enters from data into code that never intends "
            "it.\n\n"
            "Either produce it, give it a documented path in from "
            "stored data, or remove it -- and if something dispatches "
            "on this enum, check what that dispatch does when this "
            "member arrives, because today it may do nothing at all."
        ),
        attributes=attributes,
    )


def _parsed_python(files: List[Path]) -> Dict[Path, ast.AST]:
    """Every .py file in `files` that parses, keyed by its path."""
    parsed = {}
    for path in files:
        if path.suffix != ".py":
            continue
        tree = _parse(path)
        if tree is not None:
            parsed[path] = tree
    return parsed


def _how_members_arrive(parsed, declared):
    """(named anywhere, named by library code, reachable from data in
    library code) -- the three ways a member can be shown to arrive."""
    # Two corpora, deliberately. A state only a TEST can create is still a
    # state the library cannot reach: the test constructs it artificially to
    # prove it is handled, which is not the same as something producing it.
    #
    # This is not a refinement, it is the difference between finding the
    # defect and missing it. The harness defect that motivated this detector
    # -- a phase declared and never carried out -- would have gone unreported
    # if a single test had named the phase, and a test naming it is the most
    # likely thing in the world.
    produced = _members_produced(parsed)
    library = {path: tree for path, tree in parsed.items()
               if not _looks_like_a_test(path)}
    in_library = _members_produced(library)
    # LIBRARY ONLY, for the same reason productions are counted library only.
    # A deserialiser in a test does not make the running system able to
    # produce the state, and counting one would hand back the free lever this
    # version exists to remove: `Phase(record["x"])` in a test file is barely
    # more typing than naming the member, and would clear the finding
    # outright rather than merely discount it.
    from_data = _reachable_from_data(library, declared)
    return produced, in_library, from_data


def _member_provenance(root, path, enum, member) -> "forensics.Provenance":
    """Ask history why `enum.member` is never produced.

    Only for a declaration that actually lives in the repository being
    read. A scan can be handed files from more than one place -- `--join`
    reads two repositories -- and asking THIS repository about a member
    declared in another one gets a confident NEVER_PRODUCED off a search of
    the wrong history. Not knowing is the correct answer there.
    """
    provenance = forensics.Provenance.UNKNOWN
    if root is not None and _within(root, path):
        provenance = forensics.provenance(
            root, enum, member, analyse=_analyse_sources)
    return provenance


@register("unreachable_declared_state")
def detect_unreachable_declared_state(
        files: List[Path], *, history: bool = True) -> List[Finding]:
    """Enum members declared as states the code cannot reach.

    `history` consults git to tell an oversight from a removal. It is a
    parameter rather than an assumption so a caller that needs a pure
    function of the files -- a test, a reproducible calibration run -- can
    have one, and gets UNKNOWN provenance rather than a silently different
    answer.
    """
    parsed = _parsed_python(files)

    declared, docs = _declared_enum_members(parsed)

    if not declared:
        return []

    produced, in_library, from_data = _how_members_arrive(parsed, declared)

    root = forensics.repo_root(files) if history else None

    out: List[Finding] = []
    for enum, members in sorted(declared.items()):
        live = {m for m in members if m in in_library}
        # The asymmetry, and only the asymmetry. An enum where NOTHING is
        # named is reconstructed from data and is not a defect.
        #
        # There is deliberately no "and not all of them" clause beside this:
        # the set difference below is already empty when every member is
        # produced, so such a clause is a guard no test can fail on. A mutant
        # deleting it survived, which is how it was found.
        if not live:
            continue
        claimed = _declared_data_reachable(docs.get(enum, ""), set(members))
        for member in sorted(set(members) - live):
            path, line, _value = members[member]
            reachable = member in from_data.get(enum, set())
            claims = member in claimed
            only_tests = member in produced
            attributes = {
                "enum": enum, "member": member,
                "produced_members": str(len(live)),
                "declared_members": str(len(members)),
                "produced_by_tests_only": "yes" if only_tests else "no",
                "reachable_from_data": "yes" if reachable else "no",
                "documented_as_from_data": "yes" if claims else "no",
            }

            # Structure present, and the enum says so. The member is
            # reachable and the reader is told. Nothing to report.
            if reachable and claims:
                continue

            if reachable and not claims:
                out.append(_finding_arrives_undocumented(enum, member, path, line, attributes))
                continue

            if claims:
                # A claim the code does not back. Worse than saying nothing,
                # because a reader who acts on it writes a handler for a
                # state that cannot arrive, or keeps a member alive on the
                # strength of a deserialiser that no longer exists.
                out.append(_finding_claim_unbacked(enum, member, path, line, attributes))
                continue

            # No structure, no claim. Ask history why.
            provenance = _member_provenance(root, path, enum, member)
            attributes["provenance"] = provenance.value

            out.append(_finding_unproduced(enum, member, path, line, live,
                                           only_tests, provenance, attributes))
    return out


def _attribute_ids(node) -> Set[int]:
    """The id() of every attribute access anywhere under `node`."""
    return {id(sub) for sub in ast.walk(node) if isinstance(sub, ast.Attribute)}


def _members_produced(parsed) -> Set[str]:
    """Member names used as a VALUE rather than merely compared against.

    `status = Status.DONE` produces one. `if status is Status.DONE` does not:
    something else had to produce it for the comparison to ever be true, and
    counting comparisons would make every member look produced by the code
    that checks for it.

    A LOOKUP TABLE IS A COMPARISON IN DISGUISE (v1.7.6)

    `AUTHORITATIVE = frozenset({Status.CONFIRMED, Status.CONFIRMED_BY_REVIEW,
    Status.SUPPRESSED})` names three members and produces none of them. The
    set exists to be tested against, exactly like the `in` it is written for,
    and counting membership as production made this detector miss a state of
    precisely the shape it was built to find.

    Measured on this repository: it reported `Status.REJECTED` and stayed
    quiet about `Status.CONFIRMED_BY_REVIEW`, which is never assigned either.
    A detector with a blind spot the shape of its own subject is worth saying
    out loud.

    A module-level CONSTANT holding a COLLECTION is treated as a table. A
    constant holding a single member -- `DEFAULT_PHASE = Phase.BUILD` -- is
    still a production, because something reads that name and uses the value.

    Attribute access is matched by member name alone rather than by resolving
    the enum. This is an AST-only tool, and the cost is the safe direction: a
    name shared by two enums is treated as produced for both, which loses a
    finding rather than inventing one.
    """
    out: Set[str] = set()
    for _path, tree in parsed.items():
        compared: Set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for side in [node.left, *node.comparators]:
                    compared |= _attribute_ids(side)
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            if not any(isinstance(target, ast.Name) and target.id.isupper()
                       for target in node.targets):
                continue
            if not _is_collection(node.value):
                continue
            compared |= _attribute_ids(node.value)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and id(node) not in compared:
                out.add(node.attr)
    return out


# ---------------------------------------------------------------------------
# Detector: dead_code -- module-level functions/classes defined but never
# referenced anywhere else in the scanned file set.
# ---------------------------------------------------------------------------

def _is_collection(value) -> bool:
    """A literal collection, including one wrapped in frozenset()/set()/tuple().

    Deliberately syntactic. Deciding whether a name is "really" a lookup table
    needs dataflow this tool does not have, and the shape it can see -- an
    upper-case module constant holding a collection of enum members -- is the
    shape the pattern actually takes.
    """
    if isinstance(value, (ast.Set, ast.List, ast.Tuple, ast.Dict)):
        return True
    if isinstance(value, ast.Call) and value.args:
        name = getattr(value.func, "id", getattr(value.func, "attr", ""))
        if name in ("frozenset", "set", "tuple", "list"):
            return _is_collection(value.args[0]) or isinstance(
                value.args[0], (ast.Set, ast.List, ast.Tuple))
    return False


_ANNOTATION_STRING_CALLS = frozenset({"cast", "TypeVar", "NewType", "NamedTuple", "TypedDict"})


def _names_in_string(text: str) -> Set[str]:
    """Identifiers inside a string used as a type: `"Foo"`, `"list[Foo] | None"`,
    `"pkg.Foo"`. Anything that is not an expression is not a type and yields
    nothing."""
    if not isinstance(text, str) or len(text) > 2000:
        return set()
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return set()
    out: Set[str] = set()
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Name):
            out.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            out.add(sub.attr)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            out |= _names_in_string(sub.value)      # "Optional['Foo']"
    return out


def _strings_in(node) -> Set[str]:
    """Names found in every string constant under `node`, read as a type."""
    out: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            out |= _names_in_string(sub.value)
    return out


def _all_exports(tree) -> Set[str]:
    """Names listed in `__all__`, however it is built: `__all__ = [...]`,
    `__all__: list[str] = [...]`, `__all__ += [...]`, `__all__ = a + b`,
    `__all__.extend([...])` / `.append("x")`."""
    out: Set[str] = set()

    def strings(value) -> None:
        for sub in ast.walk(value):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                out.add(sub.value)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                strings(node.value)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            t = node.target
            if isinstance(t, ast.Name) and t.id == "__all__" and node.value is not None:
                strings(node.value)
        elif isinstance(node, ast.Call):
            fn = node.func
            if (isinstance(fn, ast.Attribute) and fn.attr in ("extend", "append", "update", "add")
                    and isinstance(fn.value, ast.Name) and fn.value.id == "__all__"):
                for a in node.args:
                    strings(a)
    return out


def _uses_beyond_identifiers(tree, stars: Set[str]) -> Set[str]:
    """Names this tree USES in ways a scan for identifiers misses:

      * `from x import y` uses `y` (this is also how a re-export in an
        `__init__.py` reaches the name it re-exports, and what an
        `if TYPE_CHECKING:` import is). `from x import *` uses everything
        public in `x`: the module's last name goes into `stars`.
      * a string annotation or forward reference (`def f(a: "Foo")`,
        `x: "list[Foo]"`, `Optional["Foo"]`, `Dict[str, "Foo"]`,
        `cast("Foo", v)`, `TypeVar("T", bound="Foo")`).
    """
    out: Set[str] = set()
    prose = _prose_tables(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    if node.module:
                        stars.add(node.module.split(".")[-1])
                else:
                    out.add(alias.name)
        elif isinstance(node, ast.arg) and node.annotation is not None:
            out |= _strings_in(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            out |= _strings_in(node.returns)
        elif isinstance(node, ast.AnnAssign):
            out |= _strings_in(node.annotation)
        elif isinstance(node, ast.Subscript) and not _reads_prose(node, prose):
            out |= _strings_in(node.slice)
        elif isinstance(node, ast.Call):
            fn = node.func
            fname = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", None)
            if fname in _ANNOTATION_STRING_CALLS:
                for a in node.args:
                    out |= _strings_in(a)
                for kw in node.keywords:
                    if kw.arg in ("bound", "default") or kw.arg is None:
                        out |= _strings_in(kw.value)
    return out


def _stub_uses(parsed: Dict[Path, ast.AST]) -> Set[str]:
    """Names appearing in `.pyi` stub files that sit beside the scanned
    modules. A stub is the module's declared public surface: a name in it is
    used by definition, even when no Python file ever calls it."""
    out: Set[str] = set()
    stars: Set[str] = set()
    seen: Set[Path] = set()
    for directory in sorted({Path(p).parent for p in parsed}):
        try:
            stubs = sorted(directory.glob("*.pyi"))
        except OSError:
            continue
        for stub in stubs[:500]:
            if stub in seen:
                continue
            seen.add(stub)
            tree = corpus.parse(stub)
            if tree is None:
                continue
            out.add(stub.stem)
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    out.add(node.id)
                elif isinstance(node, ast.Attribute):
                    out.add(node.attr)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    out.add(node.name)
            out |= _uses_beyond_identifiers(tree, stars) | _all_exports(tree)
    return out


@register("dead_code")
def detect_dead_code(files: List[Path]) -> List[Finding]:
    """Flags a module-level def/class whose name never appears as an
    identifier anywhere else in the scanned set.

    DELIBERATELY CONSERVATIVE, false-negatives over false-positives:
    - dunder methods, test_* functions, and anything starting with
      leading underscore-free public names re-exported via __all__ are
      excluded from consideration as "never referenced" even if a
      naive scan would miss the reference (dynamic dispatch, string-based
      lookup, decorators, __all__ export).
    - CLASSES DECLARING Protocol OR ABC AS A BASE ARE EXCLUDED ENTIRELY
      (v0.1.1, added after a real false-positive run against ANVIL): an
      interface/Protocol class's whole purpose is often to have ZERO
      references within the file that defines it -- external implementers
      are the intended consumers, and this detector has no visibility
      into other repos. Flagging every Protocol/ABC as "dead" produced
      pure noise on real code (GovernanceModule(Protocol) in ANVIL.py,
      confirmed). Matched by simple base-expression name, not real type
      resolution -- this is an AST-only tool by design.
    - A STRING CONSTANT USED AS A SUBSCRIPT KEY counts as a reference too
      (v0.1.1, same ANVIL run): `registry["SomeName"]` is a real,
      extremely common dynamic-dispatch pattern (dict-based registries,
      plugin lookups, and -- the exact case found live -- a validation
      harness that loads a module via exec() into a dict and pulls names
      out by string key rather than a normal import). This does not
      attempt to trace exec()/importlib specifically; it generalizes past
      that one case to anything keying a lookup by a name-shaped string
      literal, which covers considerably more real dynamic-dispatch code
      than special-casing exec() alone would.
      Except where the lookup visibly returns a sentence: a help text keyed
      by command name documents a command, it does not call one.
    - A name is "referenced" if it appears as an ast.Name/ast.Attribute,
      OR as a string-constant ast.Subscript key, ANYWHERE else in the
      corpus, including in the same file (covers self-reference,
      recursive helpers, internal use) -- this detector only flags things
      that look completely unreferenced, not merely privately-scoped.
    - Only module-level defs are considered (not methods) -- a method
      that's part of a class's public interface can be legitimately
      "unreferenced" in-repo (called by external consumers), and
      flagging every unused method would produce overwhelming noise for
      a v0.1. This is a real, disclosed scope limit, not an oversight.
    - Residual, still disclosed and not fixed by the above: getattr-by-
      string and decorator-based registration (this tool's own
      @register pattern is the concrete example -- it self-flags on
      ghost_buster's own codebase, see README) are still untraced.
    """
    parsed = {}
    for path in files:
        tree = _parse(path)
        if tree is None:
            continue
        parsed[path] = tree

    # What a scan for identifiers does not see (unreleased): `from x import y`,
    # `__all__` however it is built, names inside string annotations, and
    # the declared surface of sibling .pyi stubs. All of these are USES.
    referenced_names: Set[str] = set()
    exported_names: Set[str] = set()
    star_modules: Set[str] = set()
    for tree in parsed.values():
        referenced_names |= _uses_beyond_identifiers(tree, star_modules)
        exported_names |= _all_exports(tree)
    referenced_names |= _stub_uses(parsed)

    definitions, nodes, star_used = _dead_code_candidates(parsed, star_modules)
    referenced_names |= star_used
    referenced_names |= _identifier_references(parsed)

    dead = {n: ps for n, ps in definitions.items()
            if n not in exported_names and n not in referenced_names}
    index = ReferenceIndex(files, parsed, set(dead)) if dead else None

    findings: List[Finding] = []
    for name, def_paths in dead.items():
        for path in def_paths:
            findings.append(_dead_code_finding(name, path, nodes.get((name, path)), index))
    return findings


def _is_protocol_or_abc(class_node: ast.ClassDef) -> bool:
    for base in class_node.bases:
        base_name = base.id if isinstance(base, ast.Name) else (
            base.attr if isinstance(base, ast.Attribute) else None
        )
        if base_name in ("Protocol", "ABC"):
            return True
    return False


def _dead_code_candidates(parsed, star_modules: Set[str]):
    """The module-level definitions dead_code may report, where each one is,
    and the public names a `from module import *` already uses."""
    definitions: Dict[str, List[Path]] = {}
    nodes: Dict[tuple, ast.AST] = {}
    star_used: Set[str] = set()
    for path, tree in parsed.items():
        module = Path(path)
        star_imported = (module.stem in star_modules
                         or (module.stem == "__init__" and module.parent.name in star_modules))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name.startswith("__") and node.name.endswith("__"):
                    continue
                if node.name.startswith("test_") or node.name.startswith("Test"):
                    continue
                if isinstance(node, ast.ClassDef) and _is_protocol_or_abc(node):
                    continue
                if not node.name.startswith("_") and star_imported:
                    # `from this_module import *` makes every public name a use.
                    star_used.add(node.name)
                definitions.setdefault(node.name, []).append(path)
                nodes[(node.name, path)] = node
    return definitions, nodes, star_used


def _prose_tables(tree: ast.Module) -> Dict[str, Set[str]]:
    """{table: keys} for module-level dict literals, listing the keys whose
    value is a sentence.

    `registry["x"]` counts as a use because what comes back may be the
    function. `HELP["x"]` hands back a help text, so it holds nothing up.
    Said only when it can be seen: the table is bound once in the file and
    never handed to anything that could change it, and the value contains a
    space, because `{"x": "pkg.mod:x"}` is dispatch spelled as a string.
    """
    tables: Dict[str, Set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Dict):
            tables[node.targets[0].id] = {
                k.value for k, v in zip(node.value.keys, node.value.values, strict=True)
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
                and isinstance(v, ast.Constant) and isinstance(v.value, str)
                and " " in v.value.strip()}
    if not any(tables.values()):
        return {}
    uses: Counter = Counter(n.id for n in ast.walk(tree) if isinstance(n, ast.Name))
    # A use that only READS by key. Any other (an argument, `.update`, an
    # alias, a store) leaves one over, and the table is not trusted.
    reads: Counter = Counter(
        n.value.id for n in ast.walk(tree)
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name))
    return {name: keys for name, keys in tables.items() if uses[name] == reads[name] + 1}


def _reads_prose(node: ast.Subscript, prose: Dict[str, Set[str]]) -> bool:
    return (isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Constant)
            and node.slice.value in prose.get(node.value.id, ()))


def _identifier_references(parsed) -> Set[str]:
    """Every name the scanned trees use as an identifier, a string subscript
    key, or a decorated definition."""
    referenced_names: Set[str] = set()
    for tree in parsed.values():
        prose = _prose_tables(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                referenced_names.add(node.id)
            elif isinstance(node, ast.Attribute):
                referenced_names.add(node.attr)
            elif isinstance(node, ast.Subscript):
                key = node.slice
                if isinstance(key, ast.Constant) and isinstance(key.value, str) \
                        and not _reads_prose(node, prose):
                    referenced_names.add(key.value)
            # A DECORATOR IS A REFERENCE (v1.7.5).
            #
            # `@register("audit")` hands the function to something that keeps
            # it. The name is then reached through that registry and never
            # appears as an identifier again, so a scan for identifiers calls
            # it dead.
            #
            # This was a DISCLOSED limitation rather than a hidden defect --
            # the docstring above has named it, and named this tool's own
            # `@register` as the example, since 0.1.1. Disclosure is enough
            # for a report a human reads and stops being enough the moment
            # autonomy is contemplated: measured on one real patient, 51 of
            # 85 findings were this class, and a remedy authorised to delete
            # dead code would have removed every command the tool has.
            #
            # Decorated definitions are treated as referenced. The cost is
            # false negatives -- a genuinely dead decorated function stays
            # unreported -- which is the direction this detector already
            # chose everywhere else it had to choose.
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                   ast.ClassDef)) and node.decorator_list:
                referenced_names.add(node.name)
    return referenced_names


def _dead_code_finding(name: str, path: Path, node, index) -> Finding:
    return Finding(
        detector="dead_code",
        category=Category.DEAD_CODE,
        layer=Layer.MECHANICAL,
        severity=Severity.MINOR,
        status=Status.CONFIRMED,
        summary=f"'{name}' is defined but never referenced anywhere in the scanned set",
        detail=(
            "No ast.Name, ast.Attribute, or string-subscript-key node "
            "anywhere in the scanned files resolves to this identifier. "
            "Scope limit: getattr-by-string and decorator-based "
            "registration are still not traced, so this can false-"
            "positive on names only reached that way -- confirm before "
            "deleting."
        ),
        evidence=Evidence(file=str(path), **_span(node)),
        attributes=_dead_code_facts(name, path, node, index),
    )

def _span(node) -> dict:
    """Where a definition sits, so a fixer need not re-parse the file."""
    if node is None or getattr(node, "end_lineno", None) is None:
        return {}
    return {"line_start": node.lineno, "line_end": node.end_lineno}


#: Hook names a framework calls by itself, found in the file the framework reads.
_FRAMEWORK_FILES = {"conftest.py": "pytest_"}


def _dead_code_facts(name: str, path: Path, node, index: Optional[ReferenceIndex] = None) -> Dict[str, str]:
    """What a fixer needs to act on a dead_code finding, measured here.

    `framework_hook` is "yes" when something outside the Python call graph
    reaches the name: a pytest_ hook in conftest.py, a console script or plugin
    entry point, or a string (getattr(mod, "name"), a list of names, a settings
    file). `referenced_by` says which, in plain words, and is present only when
    the flag is "yes". Nothing is called dead-for-sure here; a fixer must not
    act on a "yes".

    `dynamic_lookup_possible` is a repo-level fact: "yes" when the scanned code
    does lookups by a computed name (importlib.import_module(x), getattr(o, x)),
    which no static scan can resolve, so "dead" may be wrong even with
    framework_hook "no". `dynamic_lookup_count` is how many such calls were seen.
    Both appear when a project root (pyproject.toml, setup.cfg, setup.py or .git)
    was found, or when a computed lookup was seen; with neither, nothing can be
    claimed about the repo and the two are left out.

    Ghost measures; it never decides what to do about it.
    """
    if node is None:
        return {}
    why: List[str] = []
    prefix = _FRAMEWORK_FILES.get(Path(path).name)
    if prefix and name.startswith(prefix):
        why.append(f"pytest hook in {Path(path).name}")
    if index is not None:
        why.extend(index.referenced_by(name, path))
    facts = {
        "name": name,
        "kind": "class" if isinstance(node, ast.ClassDef) else "function",
        "line_start": str(node.lineno),
        "line_end": str(getattr(node, "end_lineno", node.lineno)),
        "framework_hook": "yes" if why else "no",
    }
    if why:
        facts["referenced_by"] = "; ".join(why)
    if index is not None and (index.root is not None or index.dynamic):
        facts["dynamic_lookup_possible"] = "yes" if index.dynamic else "no"
        facts["dynamic_lookup_count"] = str(index.dynamic)
        if index.notes:
            facts["reference_scan_notes"] = "; ".join(index.notes)
    return facts


# ---------------------------------------------------------------------------
# Detector: long_function -- functions whose body exceeds a line-count
# threshold, a cheap, real proxy for the "Long Method" smell.
# ---------------------------------------------------------------------------

@register("long_function")
def detect_long_functions(files: List[Path], threshold: int = 80) -> List[Finding]:
    """Flags any function/method whose body spans more than `threshold`
    source lines (end_lineno - lineno). Not cyclomatic complexity (that
    needs control-flow-graph construction, out of scope for v0.1's
    stdlib-only constraint) -- line count is a cruder but real, honest
    proxy, and is disclosed as such in every finding's detail text.
    """
    findings: List[Finding] = []
    for path in files:
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.end_lineno is None:
                    continue
                length = node.end_lineno - node.lineno
                if length > threshold:
                    summary = f"'{node.name}' spans {length} lines (threshold {threshold})"
                    findings.append(Finding(
                        detector="long_function",
                        category=Category.COMPLEXITY,
                        layer=Layer.MECHANICAL,
                        severity=Severity.MINOR if length < threshold * 2 else Severity.MAJOR,
                        status=Status.CONFIRMED,
                        summary=summary,
                        # The length is a measurement, not the defect: see `Finding.identity_key`.
                        identity_key=f"'{node.name}' is a long function",
                        previous_key=summary,
                        detail=(
                            "Line-count proxy for the 'Long Method' smell, not true "
                            "cyclomatic complexity -- a long function that's mostly "
                            "a flat sequence of simple statements is a weaker "
                            "signal than a short function with deep branching. "
                            "Treat as a prompt to look, not a verdict."
                        ),
                        evidence=Evidence(
                            file=str(path), line_start=node.lineno, line_end=node.end_lineno,
                        ),
                    ))
    return findings


# ---------------------------------------------------------------------------
# Detector: near_duplicate_function -- functions with structurally
# identical bodies (same AST shape modulo names/literals) in different
# locations.
# ---------------------------------------------------------------------------

def _shape(n: ast.AST):
    """AST shape of one node with Name/Constant/Attribute leaf values
    erased -- the single normalization both _structural_fingerprint
    (whole functions) and _block_fingerprint (statement runs within one
    function) build on, so there is exactly one definition of "same
    shape" in this file rather than two that could drift apart.
    """
    if isinstance(n, ast.Name):
        return ("Name",)
    if isinstance(n, ast.Constant):
        return ("Constant", type(n.value).__name__)
    if isinstance(n, ast.Attribute):
        return ("Attribute", _shape(n.value))
    fields = []
    for _field_name, value in ast.iter_fields(n):
        if isinstance(value, ast.AST):
            fields.append(_shape(value))
        elif isinstance(value, list):
            fields.append(tuple(
                _shape(v) if isinstance(v, ast.AST) else v for v in value
            ))
        else:
            fields.append(value if isinstance(value, (int, float, bool, type(None))) else None)
    return (type(n).__name__, tuple(fields))


def _structural_fingerprint(node: ast.AST) -> str:
    """A hash of a function body's AST *shape*, with all Name/Constant/
    Attribute leaf values erased -- two functions with the same control
    flow and statement structure but different variable names or literal
    values fingerprint identically. This is deliberately coarser than a
    real clone-detection tool (no token-level near-miss handling, no
    minimum-size normalization) -- it catches the "copy-pasted then
    renamed" shape, which is the specific pattern the research flagged
    as the hard-to-find near-duplicate case, and nothing subtler.
    """
    return hashlib.sha256(repr(_shape(node)).encode("utf-8")).hexdigest()


def _block_fingerprint(stmts: List[ast.stmt]) -> str:
    """Same normalization as _structural_fingerprint, applied to a run of
    statements rather than a whole function -- see
    detect_intra_function_duplicate_blocks for why this exists."""
    return hashlib.sha256(
        repr(tuple(_shape(s) for s in stmts)).encode("utf-8")
    ).hexdigest()


def _is_test_file(path: Path) -> bool:
    """A test module by the same convention mutation.py uses, plus a
    tests/ or test/ directory component."""
    name = path.name
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(part.lower() in ("tests", "test") for part in path.parts[:-1])


def _identical_file_groups(files: List[Path]) -> List[Tuple[str, List[Path]]]:
    """(sha256, group) for every set of 2+ scanned files with byte-identical
    content. The digest is carried out so the finding can publish it as a
    join key -- correlate.py matches a leaked file against its twins on it. Measured on
    the first whole-library run (37 repositories): 31 such groups, almost
    all a module vendored verbatim from a sibling repo (sentinel_os and
    gsa-815 share queue_staffing_bayes_integration.py; sentinel_os and
    observe-perceive share perceive_consolidated.py). Every function in
    such a file fingerprinted identically to its twin, so one duplicated
    file was surfacing as N near_duplicate_function findings that said
    nothing about the real event -- the whole file is a copy."""
    by_hash: Dict[str, List[Path]] = {}
    for path in files:
        try:
            content = path.read_bytes()
        except OSError:
            continue
        if not content:
            # Two empty __init__.py files are not a duplication; measured:
            # 4 of the first 35 groups on the library were exactly that.
            continue
        by_hash.setdefault(hashlib.sha256(content).hexdigest(), []).append(path)
    return [(digest, group) for digest, group in by_hash.items() if len(group) > 1]


@register("duplicate_file")
def detect_duplicate_files(files: List[Path]) -> List[Finding]:
    """One finding per group of byte-identical scanned files -- the
    signal near_duplicate_function was drowning in until v0.9 (see
    _identical_file_groups). A vendored verbatim copy of a sibling repo's
    module is the "parallel unreconciled implementation" risk in its
    purest form: two copies, one of which will be fixed and the other
    won't. MAJOR for that reason. A file that appears twice only because
    a symlinked directory was scanned twice is not this -- the CLI
    collects each real path once, so it never reaches here."""
    findings: List[Finding] = []
    for digest, group in _identical_file_groups(files):
        group = sorted(group)
        # Portable paths, not absolute: the summary is part of the finding
        # id, so an absolute path here made every duplicate_file id depend
        # on the checkout's location -- the same defect _portable_path was
        # written to fix for evidence.file.
        names = ", ".join(_portable_path(str(p)) for p in group)
        size = group[0].stat().st_size
        findings.append(Finding(
            detector="duplicate_file",
            category=Category.DUPLICATION,
            layer=Layer.MECHANICAL,
            severity=Severity.MAJOR,
            status=Status.CONFIRMED,
            summary=f"{len(group)} files are byte-identical ({size} bytes): {names}",
            detail=(
                "Same content, byte for byte. Typical real cause: a module copied "
                "verbatim from a sibling repository, or a whole directory duplicated "
                "instead of imported. Whichever copy gets the next fix, the other "
                "won't."
            ),
            attributes={
                "content_sha256": digest,
                "group_size": str(len(group)),
                "size_bytes": str(size),
            },
            evidence=Evidence(file=str(group[0]), related_files=[str(p) for p in group[1:]]),
        ))
    return findings


def _without_identical_twins(files: List[Path]) -> List[Path]:
    """`files` with every byte-identical copy after the first left out."""
    seen_twins = set()
    for _digest, group in _identical_file_groups(files):
        for path in sorted(group)[1:]:
            seen_twins.add(path)
    representatives = [p for p in files if p not in seen_twins]
    return representatives


def _functions_by_fingerprint(paths: List[Path], min_lines: int) -> Dict[str, List[tuple]]:
    """(path, node) for every function of at least `min_lines`, grouped by
    structural fingerprint."""
    by_fingerprint: Dict[str, List[tuple]] = {}
    for path in paths:
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.end_lineno is None:
                    continue
                if (node.end_lineno - node.lineno) < min_lines:
                    continue
                fp = _structural_fingerprint(node)
                by_fingerprint.setdefault(fp, []).append((path, node))
    return by_fingerprint


@register("near_duplicate_function")
def detect_near_duplicate_functions(files: List[Path], min_lines: int = 10) -> List[Finding]:
    """Groups functions by structural fingerprint; any group with 2+
    members is a near-duplicate cluster. min_lines guards against every
    trivial one-line getter/setter fingerprinting identically and
    burying real findings -- small functions are supposed to look alike;
    that's not a ghost.

    Three calibrations from the first whole-library run (37 repositories,
    v0.9), each measured before it was adopted:
      - files that are byte-identical to another scanned file are
        represented once here (duplicate_file reports the file itself):
        625 findings became 418;
      - min_lines 6 became 10: 418 became 248. Nothing in the dropped
        band, sampled by hand, was more than two short functions that
        happened to share a shape;
      - a cluster made only of test functions is INFORMATIONAL, never
        MAJOR: test functions sharing a setup/assert shape is what a test
        suite looks like, and the README had already disclosed it as the
        detector's dominant noise. MAJOR findings went from 42 to 27.
    """
    by_fingerprint = _functions_by_fingerprint(_without_identical_twins(files), min_lines)

    findings: List[Finding] = []
    for occurrences in by_fingerprint.values():
        if len(occurrences) < 2:
            continue
        # One label per OCCURRENCE, not per unique (file, name) pair --
        # v0.1.2 bug fix, found via a real run against HERALD's own test
        # suite: two distinct nested functions both happened to be named
        # `thread_b` in the same file (a legitimate, common pattern --
        # multiple similarly-shaped test functions each defining their
        # own locally-scoped helper of the same name). The original
        # `{f"{p.name}:{n.name}"}` SET silently collapsed both into one
        # identical string, producing a finding that claimed "2 functions
        # share..." while naming only one -- correct occurrence count,
        # misleading/incomplete label. Line numbers make every label
        # unique by construction; a plain list (not a set) means no
        # future case can silently lose an occurrence this way again.
        names = [f"{p.name}:{n.lineno}:{n.name}" for p, n in occurrences]
        primary_path, primary_node = occurrences[0]
        if all(_is_test_file(p) for p, _ in occurrences):
            severity = Severity.INFORMATIONAL
        elif len(occurrences) > 2:
            severity = Severity.MAJOR
        else:
            severity = Severity.MINOR
        summary = (
            f"{len(occurrences)} functions share identical AST structure "
            f"(names/literals differ, control flow and shape don't): {', '.join(names)}"
        )
        findings.append(Finding(
            detector="near_duplicate_function",
            category=Category.DUPLICATION,
            layer=Layer.MECHANICAL,
            severity=severity,
            status=Status.CONFIRMED,
            summary=summary,
            # The line numbers in the summary move with every edit above them: see `Finding.identity_key`.
            identity_key=", ".join(f"{p.name}:{n.name}" for p, n in occurrences),
            previous_key=summary,
            detail=(
                "Structural fingerprint match, not textual diff -- this is the "
                "'copy-pasted then renamed' shape specifically. Confirm these are "
                "actually solving the same problem before merging; some structural "
                "matches are coincidental (e.g. two unrelated simple validators)."
            ),
            evidence=Evidence(
                file=str(primary_path), line_start=primary_node.lineno,
                line_end=primary_node.end_lineno,
                related_files=[str(p) for p, _ in occurrences[1:]],
            ),
        ))
    return findings


# ---------------------------------------------------------------------------
# Detector: intra_function_duplicate_block -- v0.2, added for a real gap
# near_duplicate_function cannot see: repeated statement runs that live
# INSIDE one function (e.g. sibling if/elif branches that each hand-build
# the same shape of object) rather than being duplicated across two whole
# functions. near_duplicate_function fingerprints entire function bodies,
# so six near-identical ~9-line blocks inside one function's six verdict
# branches are invisible to it -- confirmed live: this exact pattern in
# HERALD's gate.py (six branches of submit(), each hand-constructing a
# GateDecision with the same authorization_mac=_sign_decision(...) call)
# was found by reading the code during triage, not by ghost_buster, and
# was flagged at the time as a v0.2 gap worth closing.
# ---------------------------------------------------------------------------

_BLOCK_FIELD_NAMES = ("body", "orelse", "finalbody")


def _stmt_blocks(func_node: Union[ast.FunctionDef, ast.AsyncFunctionDef]) -> Iterable[List[ast.stmt]]:
    """Every list-of-statements belonging to a function's OWN scope: its
    own body, plus the body/orelse/finalbody of every nested if/for/while/
    try/with inside it, plus each except-handler's body. Each is a
    candidate for "the same block repeated" -- a sibling if/elif branch is
    exactly one of these lists, which is the shape the gate.py case
    actually had.

    Recurses only through statement lists (body/orelse/finalbody/handler
    bodies), never through ast.walk -- ast.walk cannot be pruned, so using
    it here would still surface a nested function's inner blocks (they're
    descendants of func_node regardless of what a visitor does when it
    reaches the FunctionDef node itself). Recursing through the AST's own
    body/orelse/finalbody structure means a nested def/async def is simply
    never entered: it has no such field on the *statements around it* to
    recurse through, and is itself skipped explicitly below. That nested
    function is still analyzed -- as its own `func` in the caller's outer
    loop over the module -- just not folded into this function's set.

    Scope limit, not fixed here: constructs whose bodies aren't a plain
    list of statements (match-case bodies, comprehensions) are not
    descended into. Rare in practice and left as a known residual rather
    than adding a special case for every AST shape in a v0.2 detector.
    """
    def blocks_in(stmts: List[ast.stmt]) -> Iterable[List[ast.stmt]]:
        yield stmts
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for field_name in _BLOCK_FIELD_NAMES:
                value = getattr(stmt, field_name, None)
                if value:
                    yield from blocks_in(value)
            for handler in getattr(stmt, "handlers", []):
                if handler.body:
                    yield from blocks_in(handler.body)

    yield from blocks_in(func_node.body)


def _node_count(node: ast.AST) -> int:
    """Size of a statement's own subtree, in AST nodes -- the complexity
    signal _stmt_candidates uses instead of (or alongside) raw statement
    count. A single `return Decision(a=..., b=..., mac=sign(...))`
    statement can easily be 30-50 nodes; a bare `x = 1` is 3-4. Counting
    nodes catches "this one statement is doing a lot" in a way counting
    statements never can, since a statement count of 1 looks identical
    for both."""
    return 1 + sum(_node_count(c) for c in ast.iter_child_nodes(node))


def _stmt_candidates(
    func_node: Union[ast.FunctionDef, ast.AsyncFunctionDef], min_statements: int, min_complexity: int
) -> Iterable[Tuple[int, List[ast.stmt]]]:
    """Every comparison unit worth fingerprinting inside one function,
    tagged with the index of the statement list it came from: whole
    sibling blocks of >= min_statements statements (a duplicated
    multi-statement branch body), AND individual statements whose own
    subtree has >= min_complexity nodes (a duplicated single complex
    statement -- see module comment above detect_intra_function_
    duplicate_blocks for why this second case was added: it is not an
    edge case, it is the shape the real motivating bug actually had).

    The block index is what lets the detector tell "the same statement in
    two different branches" (the gate.py shape) from "several similar
    statements in a row in one block" (an __init__ assigning seven
    attributes, a dict built one entry per line) -- see
    detect_intra_function_duplicate_blocks.
    """
    for block_index, block in enumerate(_stmt_blocks(func_node)):
        if len(block) >= min_statements:
            yield block_index, block
        for stmt in block:
            if _node_count(stmt) >= min_complexity:
                yield block_index, [stmt]


def _intra_duplicate_finding(path: Path, func_name: str,
                             units: List[List[ast.stmt]], spans: List[str]) -> Finding:
    first = units[0]
    shape_note = (
        "single statement" if len(first) == 1
        else f"{len(first)}-statement block"
    )
    summary = (
        f"'{func_name}' repeats the same {shape_note} "
        f"{len(units)} times (lines {', '.join(spans)}): "
        "same shape, names/literals differ"
    )
    return Finding(
        detector="intra_function_duplicate_block",
        category=Category.DUPLICATION,
        layer=Layer.MECHANICAL,
        severity=Severity.MAJOR if len(units) > 2 else Severity.MINOR,
        status=Status.CONFIRMED,
        summary=summary,
        # The count and the line numbers are measurements: see `Finding.identity_key`.
        identity_key=f"'{func_name}' repeats the same {shape_note}",
        previous_key=summary,
        detail=(
            "Structural fingerprint match within one function, not a "
            "whole-function match (near_duplicate_function's detection "
            "is blind to this shape). Typical real cause: several "
            "branches each hand-build the same kind of object or "
            "perform the same sequence of calls -- worth a single "
            "shared helper if the branches really are doing the same "
            "thing, not just a coincidental resemblance."
        ),
        evidence=Evidence(
            file=str(path), line_start=first[0].lineno,
            line_end=first[-1].lineno,
            related_files=[f"{path}:{s}" for s in spans[1:]],
        ),
    )


@register("intra_function_duplicate_block")
def detect_intra_function_duplicate_blocks(
    files: List[Path], min_statements: int = 3, min_complexity: int = 20
) -> List[Finding]:
    """Within each function independently, groups statement-list blocks
    (if/elif/else bodies, try/except/finally bodies, for/while bodies,
    with bodies) AND individual complex statements by structural
    fingerprint. A group of 2+ is the same "copy this, tweak the values,
    repeat" shape near_duplicate_function is blind to, because no single
    occurrence is a whole function.

    v0.2's first design only compared runs of >= min_statements sibling
    statements. Live-checked against the actual motivating case -- the
    six branches of HERALD gate.py's pre-fix submit(), each hand-building
    a GateDecision -- and it found NOTHING: every branch there was one
    `return GateDecision(...)` statement, a statement COUNT of 1, however
    deeply nested the call inside it. A pure statement-count floor is
    blind to "the interesting duplication is one large statement, not a
    run of several", so min_complexity (AST subtree size of a single
    statement) is compared alongside min_statements, not instead of it --
    both real shapes exist and neither subsumes the other.

    Deliberately scoped to ONE function at a time, not the whole file or
    repo: the confirmed real case was sibling branches within one
    function, and going wider (matching a unit in function A against one
    in function B) is a materially different, noisier claim -- "two
    functions happen to share a sub-shape" is a much weaker signal than
    "this one function repeats itself" -- left for a future version if
    it turns out to matter.

    Two calibrations from the first whole-library run (37 repositories,
    v0.9), each measured before it was adopted:
      - a single statement counts as repeated only across DISTINCT
        statement lists (different branch bodies), never within one.
        The motivating case was six branches each building the same
        object; what the detector was actually reporting, 643 times out
        of 655, was several similar statements in a row in one block --
        an __init__ assigning seven attributes, a dict built one entry
        per line. Those are how code is written, not a ghost. Findings
        went from 1,300 to 421 on the library;
      - min_complexity 15 became 20. The original gate.py's four branch
        returns measured 41, 26, 33 and 22 nodes, so 20 keeps every one
        of them (25 would have lost one); 421 became 221, MAJOR from 89
        to 46.
    Multi-statement blocks are unchanged: 30 findings on the library
    before and after, every one a real repeated branch body.
    """
    findings: List[Finding] = []
    for path in files:
        tree = _parse(path)
        if tree is None:
            continue
        for func in ast.walk(tree):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            by_fingerprint: Dict[str, List[List[ast.stmt]]] = {}
            blocks_of: Dict[str, Set[int]] = {}
            for block_index, unit in _stmt_candidates(func, min_statements, min_complexity):
                fp = _block_fingerprint(unit)
                by_fingerprint.setdefault(fp, []).append(unit)
                blocks_of.setdefault(fp, set()).add(block_index)

            for fp, units in by_fingerprint.items():
                if len(units) < 2:
                    continue
                if len(units[0]) == 1 and len(blocks_of[fp]) < 2:
                    continue  # one block repeating a statement is a list, not a ghost
                spans = [f"{u[0].lineno}-{u[-1].lineno}" for u in units]
                findings.append(_intra_duplicate_finding(path, func.name, units, spans))
    return findings


# ---------------------------------------------------------------------------
# Detector: doc_test_count_drift -- v0.3. A mechanical, deterministic
# instance of doc/reality drift: a markdown file claims a specific number
# of tests exist ("135 tests passing"), and the number of test_* functions
# actually in the scanned .py files has since grown well past it.
#
# Found live, by hand, doing exactly the taxonomy-driven scrub this
# detector now automates: HERALD's README said "Version 0.3.0. 135 tests
# passing" while `python3 -m pytest --collect-only -q` reported 321.
# git log showed why -- 15 commits touched Tests/ after the README's last
# version-bump commit (an HMAX adversarial-test campaign), and the count
# claim was simply never revisited. This is the same "documentation
# describes a system that no longer exists" failure the semantic layer's
# doc_drift already names (same Category.DOC_DRIFT), but semantic doc_drift
# requires an LLM call AND a human-supplied code summary to compare
# against -- it cannot self-drive a whole-repo scrub. A number in a
# markdown file next to the word "test(s)" is instead a fully mechanical,
# zero-ambiguity check: no API key, no judgment call, Status.CONFIRMED.
# ---------------------------------------------------------------------------

_TEST_COUNT_CLAIM_RE = re.compile(
    r"\b(\d+)\s+tests?\b(?=\s*[,.]|\s+(?:passing|passed|collected))",
    re.IGNORECASE,
)

# A number followed by "tests" is not automatically a claim about how many
# tests this suite has NOW. Four shapes look identical to the regex above
# and mean something else entirely; each of the first three was a real
# false positive on this project's own docs, found by running the detector
# against ghost_tools itself:
#
#   "gained 13 tests"            a delta, not a total
#   "went from 255 to 272 tests" a recorded transition, true when written
#   'claimed "135 tests"'        another project's stale claim, quoted here
#                                as the example this detector was built from
#
# Flagging these is worse than saying nothing: the finding is false, and
# the doc_count_contradicted_by_run connector built on top of it then
# recommends writing the current count over a number that was correct.
# Measured on ghost_tools: all three of its doc_test_count_drift findings,
# and all three correlations, were this.
#
# Each pattern must match IMMEDIATELY before the number (trailing `$`
# against the text preceding it), which keeps them narrow -- a live claim
# rarely has one of these words adjacent to its count.
_CLAIM_LOOKBACK = 80

_NOT_A_CURRENT_CLAIM = (
    ("delta", re.compile(
        r"\b(?:gained|gains|gain|added|adds|add|grew|grown|grows|growing|plus|minus|"
        r"removed|removes|dropped|drops|another|extra|net|more|fewer)\b\s*(?:by\s+)?$",
        re.IGNORECASE)),
    ("transition", re.compile(
        r"(?:\bfrom\s+\d+\s+to\s+|\b\d+\s*(?:->|-->|\u2192)\s*)$", re.IGNORECASE)),
    # Quote characters only -- NOT the backtick. A markdown code fence ends
    # in backticks, so including it suppressed the live "519 tests" claim
    # sitting right under a ```bash block in this project's own README:
    # a false negative, and the one outcome worse than the false positives
    # these rules exist to remove.
    ("quotation", re.compile(r"[\"'\u201c\u2018]\s*$")),
    ("attribution", re.compile(r"\b(?:claimed|reported|said)\s*$", re.IGNORECASE)),
)

# The fifth shape, and the only one found by pointing a REMEDY at a real
# repository rather than a detector: a count whose subject is named right
# in front of it.
#
# Measured on ghost_tools' own CHANGELOG, 2026-09-12. The single live claim
# in the entire repository was "(herald 390 tests, observe-perceive 565,
# gsa-815 19 modules, sentinel_os 968 ...)" -- four other projects' suites,
# listed as the corpus a feature was calibrated against. Every earlier
# shape passed it, so the drift finding was raised, the connector confirmed
# it, and the doc-count remedy was one commit away from writing this
# project's test count over another project's true one.
#
# The rule is deliberately blunt and fails toward silence: a bare word
# sitting directly before the number is read as the subject the count
# belongs to, unless it is one of the ordinary ways English leads into a
# total. Over-refusing costs a finding nobody gets told about. Under-
# refusing costs a true sentence, rewritten by a machine.
_COUNT_LEAD_INS = frozenset({
    # articles and determiners
    "the", "a", "an", "its", "our", "their", "this", "these", "those", "my",
    # copulas and auxiliaries
    "has", "have", "had", "is", "are", "was", "were", "be", "been",
    # prepositions and conjunctions
    "of", "with", "and", "or", "to", "in", "at", "on", "by", "from",
    "about", "across", "than", "plus",
    # quantifiers and adverbs
    "all", "only", "just", "now", "still", "over", "under", "some",
    "another", "roughly", "around", "nearly",
    # verbs that take a count as their object
    "collects", "collected", "contains", "holds", "runs", "ran", "adds",
    "added", "totals", "totalling", "totaling", "reaching", "reached",
    "leaving", "leaves", "comprising", "numbering", "counts",
    # Every word the delta and attribution rules above key on. Without
    # these, this rule would also decline "gained 13 tests" and "claimed 3
    # tests", which makes those two rules untestable: deleting either one
    # changes nothing, because this one quietly covers for it. Mutation
    # testing found exactly that, twice, the moment this rule was added.
    "gained", "gains", "gain", "grew", "grown", "grows", "growing",
    "minus", "removed", "removes", "dropped", "drops",
    "extra", "net", "more", "fewer", "claimed", "reported", "said",
})

#: Deliberately not named after the word it looks for. An earlier draft
#: called this _ATTRIBUTED_TO_A_SUBJECT, which put `subject` into the
#: package's identifiers and therefore into the vestigial-domain
#: detector's reference corpus, where it silently made a shared cassette
#: word generic and blinded a naming test. See Tests/test_reference_corpus.py.
_NAMED_OWNER = re.compile(r"(?:^|[\s(\[,;])([A-Za-z][\w.\-]*)\s+$")


def claim_shape(before: str) -> Optional[str]:
    """The reason a "N tests" claim preceded by `before` is not about the
    current suite ("delta", "transition", "quotation", "attribution"), or
    None if it reads as a live claim. See _NOT_A_CURRENT_CLAIM above.

    Takes the preceding text rather than (text, offset) so that anything
    holding only a finding can re-run the same judgement -- correlate.py's
    doc_count_contradicted_by_run does exactly that, re-checking rather
    than trusting that its input was filtered.
    """
    for reason, pattern in _NOT_A_CURRENT_CLAIM:
        if pattern.search(before):
            return reason
    named = _NAMED_OWNER.search(before)
    if named and named.group(1).lower() not in _COUNT_LEAD_INS:
        return "attributed to a named subject"
    return None


#: How much text before a claim the writability signals below read. Wider
#: than _CLAIM_LOOKBACK because these need a sentence and sometimes the
#: heading above it, not just the words touching the number.
_WRITABILITY_LOOKBACK = 240

#: Documents that describe what is true NOW. Everything else in a
#: repository -- a report, a status page, a deck, a manifest, a changelog --
#: describes a moment, and a moment's numbers are correct as written.
WRITABLE_DOCUMENTS = frozenset({"readme.md", "contributing.md", "index.md"})

_SCOPED_CLAIM = re.compile(
    r"\.py`?|\bpytest\b|python -m pytest|--ignore|/tests?/|`test_"
    r"|\b(?:core|smoke|unit|integration|new|added)\s+tests?\b", re.I)
_TABULAR_CLAIM = re.compile(r"\|[^|]*$|\*\*[^*]+\*\*[^.]{0,12}$")
_DATED_DOCUMENT = re.compile(
    r"\d{4}-\d{2}-\d{2}|_v\d|FINAL|PHASE|COMPLETE|REPORT|STATUS|MANIFEST"
    r"|APPLY|REVIEW|BRIEF|DECK|COMPLIANCE|CHANGELOG|GUIDE|START_HERE"
    r"|PRESENTATION", re.I)
_DATED_SENTENCE = re.compile(
    r"\b(?:recorded|as of|at the time|back in|shipped|released"
    r"|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|20\d\d)\b[^.]{0,70}$", re.I)
_WHOLE_SUITE = re.compile(
    r"\b(?:test )?suite\b|\ball tests\b|\bthe repository\b|#+\s*tests?\b", re.I)

#: How much of the top of a document counts as its own declaration about
#: itself. A file that says what it is says so at the top, by convention in
#: every ecosystem that has the convention at all. Bounded so a phrase deep
#: inside a long README -- about some other file, most likely -- cannot
#: silence a real claim.
_HEAD = 400

#: A document saying, in its own words, that it is not maintained by hand.
#:
#: WHY THE FILENAME WAS NEVER ENOUGH (v1.7.4)
#:
#: Writability was decided from the NAME (`readme.md` is writable,
#: `STATUS_REPORT.md` is not) and from the sentence beside the claim. A file
#: named README.md that opens `<!-- generated: do not edit by hand -->`
#: passed both and had its claim rewritten. So did one opening "Recorded
#: 2026-01-14. This document is a record of a moment and is not updated
#: afterwards." -- the dated-sentence check could not see it, because that
#: check reads the 70 characters before the claim with no full stop in them,
#: and the declaration is a paragraph away with two full stops in between.
#:
#: Both were found by an adversarial harness. Both are ordinary: generated
#: READMEs are produced by documentation tooling every day, and a README
#: that has become a frozen record is what happens to a project nobody
#: archived properly.
#:
#: Erring towards refusal, which is this predicate's stated policy: a
#: refusal costs a finding nobody is told about, an acceptance costs a true
#: sentence rewritten by a machine.
_DECLARED_NOT_LIVE = re.compile(
    r"@generated"
    r"|<!--\s*generated"
    r"|\bauto-?generated\b"
    r"|\bgenerated by\b"
    r"|\bdo not edit\b"
    r"|\brecord of a moment\b"
    r"|\bis not updated\b|\bno longer updated\b"
    r"|\bno longer maintained\b|\bnot maintained\b"
    r"|\bpoint[- ]in[- ]time\b"
    r"|\barchived (?:document|record|copy)\b",
    re.I)


def why_not_writable(filename: str, before: str, after: str = "",
                     head: str = "") -> Optional[str]:
    """Why a machine must not rewrite this claim, or None if it may.

    REPORTING AND WRITING ARE DIFFERENT QUESTIONS (v1.7.0)

    `claim_shape` answers "is this a claim about the current suite at all",
    and a claim that passes it is worth REPORTING. That is not the same as
    being safe to rewrite, and treating it as the same is how the doc-count
    remedy came within one commit of writing this project's test count over
    another project's true one.

    Measured on the 38-repository library: of 3,358 findings, 65 were
    doc_test_count_drift and every earlier filter passed all 65. Read
    individually, none was a stale claim about the scanned repository's own
    current suite. This predicate refuses all 65, and accepts all four
    shapes a real claim takes -- the one recorded true positive from HERALD,
    a plain "429 tests, all passing" under a Tests heading, a badge line,
    and a bare count opening a line.

    Six signals, in the order they are cheap to check. Each one is a claim
    about English and each cost a reading of real documents:

      not a current-state document   a README or CONTRIBUTING says what is
                                     true now; a report says what was true
      a dated or versioned document  FINAL_STATUS, PHASE_4_COMPLETE, _v3
      the document says so itself    "<!-- generated -->", "a record of a
                                     moment", "not updated afterwards"
      scoped to a file or command    "test_circuit_breaker.py, 16 tests"
      a table row or labelled entry  "| **AUGUR** (34 tests"
      a dated or historical sentence "the July 2026 status recorded 270"
      not about the whole suite      the claim never says what it counts

    Both sides of the number are read, because English puts the subject on
    either: "Test suite: 429 tests" says it before, "429 tests passing
    across the suite" says it after. A first draft read only the text
    before, which refused the one recorded true positive.

    A bare "429 tests, all passing." alone on a line, with nothing saying
    what it counts, is refused. That is deliberate and it is the case the
    marked block exists for: if a project wants that number maintained, it
    can hand the tool a block to own rather than have prose guessed at.

    Silence is the safe direction. A refusal costs a finding nobody is told
    about; an acceptance costs a true sentence, rewritten by a machine.
    """
    if filename.lower() not in WRITABLE_DOCUMENTS:
        return "not a current-state document"
    if _DATED_DOCUMENT.search(filename):
        return "a dated or versioned document"
    # The document's own declaration about itself, which the name cannot
    # carry and the sentence beside the claim is too small a window to hold.
    if head and _DECLARED_NOT_LIVE.search(head[:_HEAD]):
        return "a document that declares itself not maintained by hand"
    if _SCOPED_CLAIM.search(before + after):
        return "scoped to a file, command or subset"
    if _TABULAR_CLAIM.search(before):
        return "a table row or labelled list entry"
    if _DATED_SENTENCE.search(before):
        return "a dated or historical sentence"
    if not _WHOLE_SUITE.search(before + after):
        return "does not assert about the whole suite"
    return None


def claim_context(text: str, start: int) -> str:
    """The text immediately before a claim, as claim_shape() wants it."""
    return text[max(0, start - _CLAIM_LOOKBACK):start]


def _count_test_functions(files: List[Path]) -> int:
    """Static, conservative LOWER BOUND on the real test count: every
    function (module-level or a method) named test_* in the scanned .py
    files. A lower bound, not an exact match to pytest's own collection,
    because @pytest.mark.parametrize expands one function into several
    collected cases -- the true number can only be higher than this, never
    lower, which is exactly the property detect_doc_test_count_drift needs
    to flag an undercount claim without false-positiving on parametrize
    making a once-correct claim look artificially low.
    """
    count = 0
    for path in files:
        if path.suffix != ".py":
            continue
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    count += 1
    return count


def _count_drift_facts(path: Path, text: str, match, documented: int,
                       actual: int, before: str) -> Dict[str, str]:
    """The attributes of a doc_test_count_drift finding, including whether a
    machine may rewrite the claim."""
    refusal = why_not_writable(
        path.name,
        text[max(0, match.start() - _WRITABILITY_LOOKBACK):match.start()],
        text[match.end():match.end() + _WRITABILITY_LOOKBACK],
        # The top of the file, where a document says what it is.
        text)
    return {
        "documented_count": str(documented),
        "static_lower_bound": str(actual),
        # Reported either way; rewritten only when this is "yes".
        # See why_not_writable: a claim worth telling somebody
        # about is not automatically one a machine may edit.
        "writable": "no" if refusal else "yes",
        "not_writable_because": refusal or "",
        # The text this claim sits in, so a consumer can re-run
        # claim_shape() itself instead of assuming the claim was
        # already filtered. correlate.py does.
        "claim_context": " ".join(before.split()),
    }


@register("doc_test_count_drift")
def detect_doc_test_count_drift(
    files: List[Path], min_growth_ratio: float = 1.15, min_absolute_growth: int = 10
) -> List[Finding]:
    """Flags a markdown "N tests passing/collected" (or "N tests,") claim
    once the real, statically-counted test_* function count has grown well
    past it. Deliberately one-directional: only flags UNDERcounts (real >
    documented), never overcounts. _count_test_functions is a lower bound
    (see its docstring -- parametrize can only push the true count higher),
    so a documented number ABOVE the static count is not necessarily wrong
    and is not flagged; a documented number this far BELOW the static count
    is unambiguously stale regardless of parametrize.

    Both min_growth_ratio and min_absolute_growth must be cleared (an AND,
    not an OR) before flagging -- guards against flagging a doc that is
    merely a commit or two behind (normal, not a ghost) versus one that
    has been stale across an entire campaign of new tests (the real case
    this was built from: 135 documented vs. 256 statically counted, a
    parametrize-inclusive pytest run reporting 321).
    """
    md_files = [p for p in files if p.suffix.lower() == ".md"]
    if not md_files:
        return []
    actual = _count_test_functions(files)
    if actual == 0:
        return []

    findings: List[Finding] = []
    for path in md_files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for match in _TEST_COUNT_CLAIM_RE.finditer(text):
            documented = int(match.group(1))
            if documented == 0:
                continue
            before = claim_context(text, match.start())
            if claim_shape(before) is not None:
                continue
            if actual < documented * min_growth_ratio:
                continue
            if actual - documented < min_absolute_growth:
                continue
            line = text.count("\n", 0, match.start()) + 1
            findings.append(Finding(
                detector="doc_test_count_drift",
                category=Category.DOC_DRIFT,
                layer=Layer.MECHANICAL,
                severity=Severity.MINOR,
                status=Status.CONFIRMED,
                summary=(
                    f"'{path.name}' claims {documented} test(s), but at least "
                    f"{actual} test_* function(s) exist in the scanned .py files "
                    "-- this claim is stale"
                ),
                # The claim is the defect; `actual` is this morning's
                # arithmetic and moves every time anybody adds a test. See
                # `Finding.identity_key`.
                identity_key=f"claims {documented} test(s), stale",
                detail=(
                    "actual is a static AST lower bound (functions named test_*, "
                    "counted directly, no pytest run) -- the true collected count "
                    "can only be higher (pytest.mark.parametrize expands one "
                    "function into several cases), never lower, so this can only "
                    "under-flag, not over-flag. Confirm by running the real suite "
                    "and update the claim, or remove the specific number if it "
                    "will keep going stale."
                ),
                attributes=_count_drift_facts(path, text, match, documented, actual, before),
                evidence=Evidence(
                    file=str(path), line_start=line, line_end=line,
                    snippet=" ".join((before + match.group(0)).split())[-160:],
                ),
            ))
    return findings


# ---------------------------------------------------------------------------
# Detector: merge_conflict_marker -- an unresolved git conflict marker
# (<<<<<<< / ======= / >>>>>>>) left in a committed file.
# ---------------------------------------------------------------------------

_CONFLICT_OURS = re.compile(r"^<{7}(?:\s.*)?$")
_CONFLICT_SEP = re.compile(r"^={7}$")
_CONFLICT_THEIRS = re.compile(r"^>{7}(?:\s.*)?$")


def _next_matching(lines: List[str], pattern: "re.Pattern[str]", start: int) -> Optional[int]:
    """Index of the first line at or after `start` matching `pattern`, or
    None. Shared by both marker lookups below -- they are the same
    operation ("find the next line of this shape") against two different
    patterns, not two independent pieces of logic."""
    return next((j for j in range(start, len(lines)) if pattern.match(lines[j])), None)


def _conflict_triplets(lines: List[str]) -> Iterator[Tuple[int, int]]:
    """(ours, theirs) 0-based line indexes of each complete marker triplet,
    in order; scanning resumes after the `>>>>>>>` of each one found."""
    i = 0
    while i < len(lines):
        if not _CONFLICT_OURS.match(lines[i]):
            i += 1
            continue
        ours_line = i
        sep_line = _next_matching(lines, _CONFLICT_SEP, ours_line + 1)
        theirs_line = (
            _next_matching(lines, _CONFLICT_THEIRS, sep_line + 1)
            if sep_line is not None else None
        )
        if sep_line is None or theirs_line is None:
            i = ours_line + 1
            continue
        yield ours_line, theirs_line
        i = theirs_line + 1


@register("merge_conflict_marker")
def detect_merge_conflict_markers(files: List[Path]) -> List[Finding]:
    """Flags an unresolved conflict-marker triplet: a `<<<<<<<` line,
    followed later by a `=======` line, followed later by a `>>>>>>>`
    line, in that order, anywhere in the same file.

    THE ONE DETECTOR HERE THAT DOES NOT CALL _parse(), ON PURPOSE
    -------------------------------------------------------------------
    Every other detector in this module starts from an AST. A file that
    genuinely still has an unresolved conflict marker in it is, in
    virtually every real case, no longer valid Python -- the marker lines
    are not legal syntax, so `ast.parse()` raises and `_parse()` fails
    closed to None. Going through `_parse()` here would mean this
    detector finds nothing in exactly the files most likely to have the
    problem. So this one reads the file as plain text and never touches
    `ast` at all.

    WHY A TRIPLET, NOT ANY ONE MARKER LINE BY ITSELF
    -----------------------------------------------------
    `=======` alone is a real false-positive risk: a Setext-style Markdown
    H1 underline is any run of `=` characters, and one that happens to be
    exactly 7 long is indistinguishable from git's separator line on its
    own. Requiring the full shape in order -- the same discipline the
    widely-used `pre-commit-hooks` project's own check-merge-conflict hook
    uses, for the same reason -- means a lone `=======` proves nothing,
    but the triplet essentially never occurs by coincidence. A stray
    `<<<<<<<` with no `=======`/`>>>>>>>` after it (a truncated file, or a
    doc showing one marker line as an isolated example) is deliberately
    not flagged either, for the same reason.

    Each marker line must be the WHOLE line: exactly 7 of the character,
    then nothing or a space and a label, never "at least 7" and never
    "somewhere in the line". This is what keeps this detector from firing
    on prose that mentions `<<<<<<<` inline, in backticks, in the middle
    of a sentence -- text like that never starts a physical source line
    with the bare marker, so it never matches. Confirmed by running this
    detector against mechanical.py itself, this docstring included, after
    it was written.

    A diff3-style conflict (`git config merge.conflictstyle diff3`) adds
    a fourth marker line, `|||||||`, between `<<<<<<<` and `=======` --
    already handled without special-casing it, since finding `=======`
    only requires it to appear somewhere after `<<<<<<<`, not immediately
    after.
    """
    findings: List[Finding] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        lines = text.splitlines()
        for ours_line, theirs_line in _conflict_triplets(lines):
            findings.append(Finding(
                detector="merge_conflict_marker",
                category=Category.MERGE_CONFLICT_MARKER,
                layer=Layer.MECHANICAL,
                severity=Severity.CRITICAL,
                status=Status.CONFIRMED,
                summary=f"unresolved merge conflict marker in {path.name}",
                detail=(
                    f"lines {ours_line + 1}-{theirs_line + 1}: a <<<<<<< / ======= / "
                    ">>>>>>> triplet is still in this file. Whatever is between the "
                    "markers is almost certainly not the intended content, and in a "
                    ".py file this line shape alone is very likely a syntax error."
                ),
                evidence=Evidence(
                    file=str(path), line_start=ours_line + 1, line_end=theirs_line + 1,
                    snippet=lines[ours_line][:200],
                ),
            ))
    return findings


# Registered here rather than decorated in naming.py, so that module keeps
# importing nothing but the schema and cannot form a cycle with this one.
# Both abstain rather than guess: the vestigial check needs at least two
# cassettes to tell a domain's vocabulary from the engine's, and returns
# nothing at all when a tree has no seam to check against.
from .buried import DETECTOR as COMMENTED_OUT_DETECTOR         # noqa: E402
from .buried import detect_commented_out_modules              # noqa: E402
from .flattened import DETECTOR as FLATTENED_COPY_DETECTOR     # noqa: E402
from .flattened import detect_flattened_copies                 # noqa: E402
from .selfcall import DETECTOR as UNDEFINED_SELF_DETECTOR      # noqa: E402
from .selfcall import detect_undefined_self_methods            # noqa: E402
from .copies import DETECTOR as DRIFTED_COPY_DETECTOR          # noqa: E402
from .copies import detect_drifted_copies                      # noqa: E402
from .deadend import DETECTOR as DEAD_END_DETECTOR             # noqa: E402
from .deadend import detect_dead_end_calls                     # noqa: E402
from .speed import INVARIANT_CALL, LIST_IN_LOOP, detect_pitstops  # noqa: E402
from .statusclaim import DETECTOR as STATUS_CLAIM_DETECTOR     # noqa: E402
from .statusclaim import detect_status_claims                  # noqa: E402
from .testshape import ASSERTLESS, MOCK_ONLY                   # noqa: E402
from .testshape import detect_assertless_tests, detect_mock_only_tests  # noqa: E402
from .swallowed import DETECTOR as SWALLOWED_DETECTOR          # noqa: E402
from .swallowed import detect_swallowed_exceptions             # noqa: E402
from .naming import (                                            # noqa: E402
    DISAGREEMENT_DETECTOR, PLACEHOLDER_DETECTOR, VESTIGIAL_DETECTOR,
    detect_name_disagreements, detect_placeholder_names,
    detect_vestigial_domain_names,
)

register(VESTIGIAL_DETECTOR)(detect_vestigial_domain_names)
register(PLACEHOLDER_DETECTOR)(detect_placeholder_names)
# Sees more the wider the scan: within one repository it finds what crosses
# its files, and under --join or an ecosystem scan it finds what crosses
# repositories, which is where the two-names-for-one-thing problem lives.
register(DISAGREEMENT_DETECTOR)(detect_name_disagreements)
register(DEAD_END_DETECTOR)(detect_dead_end_calls)
register(DRIFTED_COPY_DETECTOR)(detect_drifted_copies)
register(SWALLOWED_DETECTOR)(detect_swallowed_exceptions)
# The three ASSAY blind spots, 2026-10-07: a module whose code is all
# in comments (the silent pass), an unreadable file that is a flattened copy
# of a readable one, and a call on self to a name the class cannot have.
register(COMMENTED_OUT_DETECTOR)(detect_commented_out_modules)
register(FLATTENED_COPY_DETECTOR)(detect_flattened_copies)
register(UNDEFINED_SELF_DETECTOR)(detect_undefined_self_methods)
# One registration produces two detector names; the registry keys on
# the name the finding carries, so both must be visible to a baseline.
register(LIST_IN_LOOP)(lambda files: [f for f in detect_pitstops(files) if f.detector == LIST_IN_LOOP])
register(INVARIANT_CALL)(lambda files: [f for f in detect_pitstops(files) if f.detector == INVARIANT_CALL])
# Tests that cannot fail, tests that check only a mock, and status labels a reader will trust
# (2026-10-14: the "looks done, isn't" failure modes from this project's own history).
register(ASSERTLESS)(detect_assertless_tests)
register(MOCK_ONLY)(detect_mock_only_tests)
register(STATUS_CLAIM_DETECTOR)(detect_status_claims)


def run_all(files: Iterable[Path], failures: Optional[List[Tuple[str, str]]] = None) -> List[Finding]:
    """Run every registered mechanical detector against the given file list.

    Detectors share one corpus: every file is read and parsed once, under
    one policy, and the tree is handed to each detector read-only (see
    corpus.py). They remain order-independent in what they CONCLUDE -- no
    detector consumes another's findings -- but they are no longer
    independent in what they SEE, and that is deliberate. Until 2026-09-11
    each brought its own parser, and a file with one bad byte was visible to
    three of them and invisible to fifteen.

    The corpus is reset at the start of every run so a scan never reads a
    tree left over from a previous one.

    With `failures` given, a detector that raises is recorded there as
    (name, "ExcType: message") and the others still run, so the caller can
    say which question went unasked. Without it the exception propagates, as
    it always did."""
    file_list = list(files)
    corpus.reset()
    findings: List[Finding] = []
    for name, fn in registered_detectors().items():
        if failures is None:
            findings.extend(fn(file_list))
            continue
        try:
            findings.extend(fn(file_list))
        except Exception as e:  # noqa: BLE001 -- reported, not swallowed
            failures.append((name, f"{type(e).__name__}: {e}"))
    return findings
