"""Where an executed SQL statement came from, one step back.

`sql_injection` reads the argument of the call that runs the statement. Two
ordinary habits put the interpolation somewhere else, and SWIZZLE proved both
silent by running the injection:

    sql = f"SELECT ... {uid}"          the argument is a Name, and there is
    cur.execute(sql)                   nothing in a Name to interpolate

    db.run(f"SELECT ... {uid}")        `run` is this project's own wrapper,
                                       and is on nobody's list of executors

FACTS, NOT NAMES. A wrapper is recognised by what it does, never by what it is
called: a function that hands one of its own parameters to an executor as the
statement is an executor for that parameter. `run`, `send` and `fetch` mean
nothing by themselves, and a longer list of names would only move the gap.

WHAT IT DOES NOT FOLLOW, disclosed

  * `sql += ...`: whether an added fragment is a value or another constant
    clause cannot be read from its shape.
  * a statement stored on an attribute, in a container, or in an outer scope.
    Module-level SQL is built at import time, before there is a request.
  * the receiver of a call. `x.run(...)` is matched to a wrapper by name, the
    AST-only limit dead_end_call has too; the string must still open as SQL.
"""

from __future__ import annotations

import ast
from typing import Callable, Dict, FrozenSet, Iterable, Iterator, List, Optional, Set, Tuple, Union

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_Function = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_SCOPES = (*_FUNCTIONS, ast.Lambda, ast.ClassDef)
_ASSIGNS = (ast.Assign, ast.AnnAssign, ast.AugAssign)

#: function name -> {(position at the call site, parameter name)}
Wrappers = Dict[str, Set[Tuple[int, str]]]


def call_name(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _own_nodes(scope: ast.AST) -> Iterator[ast.AST]:
    """Every node of a scope, without entering the scopes nested in it."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _call_site_parameters(func: _Function, method: bool) -> Dict[str, int]:
    """{parameter: its position as a caller counts}, so `self` is not one."""
    static = any(getattr(d, "id", "") == "staticmethod" for d in func.decorator_list)
    names = [a.arg for a in (*func.args.posonlyargs, *func.args.args)]
    if method and not static:
        names = names[1:]
    return {name: i for i, name in enumerate(names)}


def statement_arguments(node: ast.Call, wrappers: Wrappers) -> Iterator[ast.expr]:
    """The arguments a known wrapper will execute as SQL."""
    for position, parameter in sorted(wrappers.get(call_name(node), ())):
        before = node.args[:position + 1]
        if len(before) > position and not any(isinstance(a, ast.Starred) for a in before):
            yield node.args[position]
        for keyword in node.keywords:
            if keyword.arg == parameter:
                yield keyword.value


def _forwarded(func: _Function, parameters: Dict[str, int], wrappers: Wrappers,
               executors: FrozenSet[str]) -> Set[Tuple[int, str]]:
    own = list(_own_nodes(func))
    rebound = {n.id for n in own if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    out: Set[Tuple[int, str]] = set()
    for node in own:
        if not isinstance(node, ast.Call):
            continue
        # Only an executor's FIRST argument is a statement; the rest are the
        # bound values, which are the fix and not the defect.
        run = node.args[:1] if call_name(node) in executors else statement_arguments(node, wrappers)
        for arg in run:
            if isinstance(arg, ast.Name) and arg.id in parameters and arg.id not in rebound:
                out.add((parameters[arg.id], arg.id))
    return out


def find_wrappers(trees: Iterable[ast.AST], executors: FrozenSet[str]) -> Wrappers:
    """Every function that executes one of its own parameters, including one
    that does so through another wrapper."""
    functions: List[Tuple[_Function, Dict[str, int]]] = []
    for tree in trees:
        for owner in ast.walk(tree):
            for child in ast.iter_child_nodes(owner):
                if isinstance(child, _FUNCTIONS) and child.name not in executors:
                    functions.append((child, _call_site_parameters(
                        child, isinstance(owner, ast.ClassDef))))
    wrappers: Wrappers = {}
    grew = True
    while grew:
        grew = False
        for func, parameters in functions:
            new = _forwarded(func, parameters, wrappers, executors) - wrappers.get(func.name, set())
            if new:
                wrappers.setdefault(func.name, set()).update(new)
                grew = True
    return wrappers


class Bindings:
    """What a local name holds at a call, for one parsed file. Built on the
    first question, so a file with no `execute(name)` costs nothing."""

    def __init__(self, tree: ast.AST) -> None:
        self._tree = tree
        self._parent: Dict[ast.AST, ast.AST] = {}

    def _ancestors(self, node: ast.AST) -> List[ast.AST]:
        if not self._parent:
            self._parent = {child: parent for parent in ast.walk(self._tree)
                            for child in ast.iter_child_nodes(parent)}
        out = [node]
        while out[-1] in self._parent:
            out.append(self._parent[out[-1]])
        return out

    def _runs_before(self, statement: ast.AST, above: List[ast.AST]) -> bool:
        """Whether reaching the call means this statement ran: they share a
        block, or the call is inside a block that comes after it."""
        parent = self._parent.get(statement)
        for block in ("body", "orelse", "finalbody"):
            siblings = getattr(parent, block, None)
            if isinstance(siblings, list) and statement in siblings:
                return any(node in siblings for node in above)
        return False

    def reaching(self, name: ast.Name, call: ast.Call,
                 built: Callable[[ast.AST], Optional[Tuple[str, str]]]
                 ) -> Optional[Tuple[str, str]]:
        """`built` of the first assignment, going backwards from the call,
        that it recognises and that the call can still see."""
        above = self._ancestors(call)
        scope = next((n for n in above if isinstance(n, _SCOPES)), self._tree)
        here = (call.lineno, call.col_offset)
        stores = sorted(
            (n for n in _own_nodes(scope)
             if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == name.id
             and (n.lineno, n.col_offset) < here),
            key=lambda n: (n.lineno, n.col_offset), reverse=True)
        for store in stores:
            chain = self._ancestors(store)
            statement = next(n for n in chain if isinstance(n, ast.stmt))
            if isinstance(statement, ast.AugAssign):
                continue                    # adds to the value, never replaces it
            if isinstance(statement, _ASSIGNS) and statement in above:
                continue                    # `sql = run(sql)` binds after the call
            holder = chain[1]
            if isinstance(holder, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and holder.value:
                found = built(holder.value)
                if found is not None:
                    return found
            if self._runs_before(statement, above):
                return None
        return None
