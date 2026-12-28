"""A handler that catches something and does nothing with it.

THE SAME ARGUMENT dead_end_call MAKES, ONE LEVEL DOWN

`dead_end_call` reports a callable whose body does nothing while live code
calls it: the caller believes the work happened. This is the same failure
inside an exception handler. Something went wrong, something caught it, and
nothing happened -- so the operation reports success and the report says the
check passed.

    try:
        publish(decision)
    except Exception:
        pass

That is not error handling. It is the removal of error handling, written in
a shape that looks like error handling, and it survives review for exactly
that reason.

WHY BREADTH SETS THE SEVERITY

Swallowing is sometimes correct, and what separates the two is what is
caught, not whether the body is empty.

    except ImportError: pass        an optional dependency is absent. The
                                    handler IS the behaviour, and the class
                                    of failure it hides is one class.

    except Exception: pass          catches the optional dependency, and also
                                    the typo, the None, the failed write and
                                    the bug introduced next year. Nothing
                                    that goes wrong in that block can ever
                                    be seen again.

So a bare `except:` or `except Exception:` is MAJOR, and a named, narrow
exception is MINOR. Measured 2026-09-10 across 24 live repositories: 32
silent handlers in live code, 13 of them catching bare Exception, in ANVIL,
CCC, Ecology and AUGUR. A further 22 are in test files and are not reported,
for the same reason the naming and dead-end detectors skip tests: best-effort
cleanup in a teardown is ordinary, and `is_test_path` is shared so all three
agree on what a test file is.

CONTEXT MATTERS: MONITORING VS. TEST VERIFICATION

The pattern matters as much as breadth. ANVIL serum candidacy revealed two
distinct legitimate patterns:

    MONITORING/AUDIT CONTEXT (oscillation_detector):
    try:
        is_repeated = self.oscillation_detector.observe(envelope_data)
        if is_repeated:
            envelope = envelope.add_audit_event(...)
    except Exception:
        pass

This silently hides failures in monitoring, which masks what the operator
needs to know. Fix: catch specific exceptions and log them:

    except (AttributeError, ValueError, TypeError) as e:
        print(f"Warning: oscillation detection failed: {e}")
        traceback.print_exc()

    TEST VERIFICATION CONTEXT (deep_freeze mutation tests):
    try:
        frozen["list"] = [9, 9, 9]
        mutation_blocked = False
    except Exception:
        pass

This intentionally tests that mutation raises an exception. The broad catch
is risky but intentional. Fix: narrow to the exceptions the test actually
expects and is verifying:

    except (TypeError, AttributeError):
        pass

This signals to readers: "We expect these specific exceptions here, and
that's the correct behaviour."

The fix from broad to specific downgrades MAJOR to MINOR and improves
readability without changing detection logic.

THE SAME LOSS WITHOUT A `pass`

    def publish(transport, event):
        try:
            transport.send(event)
        except Exception:
            logger.debug("publish failed")
        return True

`logger.debug` in a handler is usually fine, and so is `contextlib.suppress`,
which says in its own name what it does. Neither is reported for existing.
What is reported is the function above, where the caller is told True whether
or not anything was sent. All of these have to hold:

    everything is caught       bare, Exception or BaseException
    nothing is kept            the handler is only `.debug(...)` calls, a level
                               that is off by default; or it is `suppress`
    success is claimed         the next statement returns a constant that is
                               not None or False
    both paths reach it        the guarded block never returns by itself, so
                               the two outcomes give the same value
    it is all the function     nothing before the block makes a call, so the
    does                       success claimed is the block's own and not
                               that of work already done above a cleanup

SCOPE, DISCLOSED

A handler whose body is `continue` or `return None`, or a lone
`logger.debug(...)` outside the shape above, swallows just as thoroughly, and
each would need its own measurement before it earned a place here -- a
`continue` in a retry loop is often exactly right, and rating it alongside
`except Exception: pass` is how a report teaches its reader to skim.
`logger.info` and louder are not reported: somebody may be reading them.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, List, Optional, Sequence, Tuple

from . import corpus
from .naming import is_test_path
from .schema import Category, Evidence, Finding, Layer, Severity, Status

DETECTOR = "swallowed_exception"

BARE = "bare except"

# Catching one of these catches everything, including the bug that has not
# been written yet.
_CATCHES_EVERYTHING = frozenset({"Exception", "BaseException"})


def _caught(handler: ast.ExceptHandler) -> str:
    if handler.type is None:
        return BARE
    try:
        return ast.unparse(handler.type)
    except (AttributeError, ValueError):        # pragma: no cover
        return BARE


def _swallows(handler: ast.ExceptHandler) -> bool:
    """Whether the handler's entire body is `pass`.

    A docstring is stripped first, the same way it is in deadend.py: a
    handler documented at length and implemented not at all is still a
    handler that does nothing.
    """
    body = list(handler.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    return len(body) == 1 and isinstance(body[0], ast.Pass)


@dataclass(frozen=True)
class Swallowed:
    path: Path
    line: int
    caught: str
    #: "" for a `pass`; otherwise what was done with the failure before the
    #: function went on to report success.
    how: str = ""

    @property
    def catches_everything(self) -> bool:
        if self.caught == BARE:
            return True
        names = {n.strip(" ()") for n in self.caught.split(",")}
        return bool(names & _CATCHES_EVERYTHING)


def _is_docstring(node: ast.AST) -> bool:
    return (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str))


def _only_debug_logging(handler: ast.ExceptHandler) -> bool:
    done = [s for s in handler.body if not _is_docstring(s)]
    return bool(done) and all(
        isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
        and isinstance(s.value.func, ast.Attribute) and s.value.func.attr == "debug"
        for s in done)


def _suppresses_everything(node: ast.With | ast.AsyncWith) -> Optional[str]:
    """The broad class a `with suppress(...)` names, or None."""
    for item in node.items:
        call = item.context_expr
        if isinstance(call, ast.Call) and "suppress" in (
                getattr(call.func, "id", ""), getattr(call.func, "attr", "")):
            for arg in call.args:
                if isinstance(arg, ast.Name) and arg.id in _CATCHES_EVERYTHING:
                    return arg.id
    return None


def _claims_success(node: ast.AST) -> bool:
    return (isinstance(node, ast.Return) and isinstance(node.value, ast.Constant)
            and node.value.value is not None and node.value.value is not False)


def _reports_success_anyway(tree: ast.Module) -> Iterator[Tuple[int, str, str]]:
    """(line, what is caught, what was done with it) for each function that is
    one guarded block and a success return. See the module docstring."""
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) or len(func.body) < 2:
            continue
        *before, guarded, last = func.body
        if not _claims_success(last) or any(
                isinstance(n, (ast.Call, ast.Return)) for s in before for n in ast.walk(s)):
            continue
        if not isinstance(guarded, (ast.Try, ast.With, ast.AsyncWith)) or any(
                isinstance(n, ast.Return) for n in ast.walk(guarded)):
            continue
        if isinstance(guarded, ast.Try):
            for handler in guarded.handlers:
                caught = Swallowed(Path(), handler.lineno, _caught(handler))
                if caught.catches_everything and _only_debug_logging(handler):
                    yield handler.lineno, caught.caught, "logged at debug level"
        elif (broad := _suppresses_everything(guarded)) is not None:
            yield guarded.lineno, broad, "suppressed"


def find_swallowed(files: Sequence[Path]) -> List[Swallowed]:
    out: List[Swallowed] = []
    for path in (Path(f) for f in files):
        if is_test_path(path):
            continue
        tree = corpus.parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and _swallows(node):
                out.append(Swallowed(path, node.lineno, _caught(node)))
        out.extend(Swallowed(path, *found) for found in _reports_success_anyway(tree))
    return sorted(out, key=lambda s: (str(s.path), s.line))


def _success_reported_anyway(swallowed: Swallowed) -> Finding:
    what = (f"`{swallowed.caught}` is {swallowed.how} and the function "
            "reports success either way")
    return Finding(
        detector=DETECTOR,
        category=Category.VACUOUS_CHECK,
        layer=Layer.MECHANICAL,
        severity=Severity.MAJOR,
        status=Status.CONFIRMED,
        summary=f"{swallowed.path.name}:{swallowed.line}: {what}",
        # The line moves with every edit above it: see `Finding.identity_key`.
        identity_key=what,
        detail=(
            f"{swallowed.path}:{swallowed.line}\n"
            "This block is the only thing the function does, everything that "
            f"can go wrong in it is {swallowed.how}, and the next line returns "
            "success. The caller gets the same answer whether the work happened "
            "or not.\n"
            "Return something different on failure, or let the exception out."
        ),
        evidence=Evidence(file=str(swallowed.path), line_start=swallowed.line),
        attributes={"caught": swallowed.caught, "how": swallowed.how},
    )


def detect_swallowed_exceptions(files: Sequence[Path]) -> List[Finding]:
    findings: List[Finding] = []
    for swallowed in find_swallowed(files):
        if swallowed.how:
            findings.append(_success_reported_anyway(swallowed))
            continue
        broad = swallowed.catches_everything
        summary = (f"`except {swallowed.caught}` at {swallowed.path.name}:"
                   f"{swallowed.line} does nothing with what it catches")
        findings.append(Finding(
            detector=DETECTOR,
            category=Category.VACUOUS_CHECK,
            layer=Layer.MECHANICAL,
            severity=Severity.MAJOR if broad else Severity.MINOR,
            status=Status.CONFIRMED,
            summary=summary,
            # The line moves with every edit above it: see `Finding.identity_key`.
            identity_key=f"`except {swallowed.caught}` does nothing with what it catches",
            previous_key=summary,
            detail=(
                f"{swallowed.path}:{swallowed.line}\n"
                + ("This catches everything -- the missing dependency it was "
                   "probably written for, and also the typo, the None, the "
                   "failed write and the bug introduced next year. Nothing "
                   "that goes wrong in this block can be seen again, which is "
                   "why it is MAJOR.\n" if broad else
                   f"`{swallowed.caught}` is narrow, so the handler hides one "
                   "class of failure and may well be the intended behaviour "
                   "-- an absent optional dependency is the usual case. MINOR "
                   "for that reason, and worth a look rather than a fix.\n")
                + "The operation reports success either way. That is the same "
                  "failure `dead_end_call` reports one level up: the caller "
                  "believes the work happened.\n"
                  "`contextlib.suppress` is not flagged by itself: it says in "
                  "its own name what it does."
            ),
            evidence=Evidence(file=str(swallowed.path), line_start=swallowed.line),
            attributes={"caught": swallowed.caught},
        ))
    return findings
