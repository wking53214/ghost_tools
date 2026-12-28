"""Whether a file that LOOKS like a test is one.

The security detectors skip a file under `test/`, `tests/`, `testing/` or
`fixtures/`, because an unsafe setting inside a test is usually the subject of
the test. The directory's name is the only evidence for that, and a name can
be wrong: SWIZZLE put a working SQL injection in `service/testing/lookup.py`,
imported by the request handler, and nothing was said about it.

What settles it is who imports the file. Code that non-test code imports runs
when the program runs, whatever its folder is called. Dropping `testing` from
the list instead would have moved the same hole to `fixtures/`, and reported
every real test helper.

Only a folder's name is overruled. `test_db.py`, `db_test.py` and `conftest.py`
name the file itself and stay exempt. The import has to spell the test-named
folder (`service.testing.lookup`), so an unrelated `import lookup` proves
nothing. Imports by computed name are not seen.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from . import corpus

TEST_DIRS = frozenset({"tests", "test", "testing", "fixtures"})


def _module_parts(path: Path) -> Tuple[str, ...]:
    parts = path.with_suffix("").parts
    return parts[:-1] if parts[-1] == "__init__" else parts


def _imported(path: Path, tree: ast.AST) -> Iterator[Tuple[Tuple[str, ...], bool]]:
    """(module parts, whether they are a full path) for each import."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield tuple(alias.name.split(".")), False
        elif isinstance(node, ast.ImportFrom):
            base = tuple(node.module.split(".")) if node.module else ()
            if node.level:
                base = path.parts[:len(path.parts) - node.level] + base
            yield base, bool(node.level)
            for alias in node.names:
                yield (*base, alias.name), bool(node.level)


def live_under_a_test_name(files: Sequence[Path], looks_like_a_test: Callable[[Path], bool],
                           names_itself_a_test: Callable[[Path], bool]) -> Set[Path]:
    """The files in a test-named folder that non-test code imports, directly
    or through another such file."""
    python = [f for f in files if f.suffix == ".py"]
    # Every way an import can end and still spell the test-named folder.
    by_suffix: Dict[Tuple[str, ...], List[Path]] = {}
    for path in python:
        if not looks_like_a_test(path) or names_itself_a_test(path):
            continue
        parts = _module_parts(path)
        last = max((i for i, p in enumerate(parts) if p.lower() in TEST_DIRS), default=None)
        if last is not None:
            for start in range(last + 1):
                by_suffix.setdefault(parts[start:], []).append(path)
    if not by_suffix:
        return set()
    live: Set[Path] = set()
    queue = [p for p in python if not looks_like_a_test(p)]
    while queue:
        importer = queue.pop()
        tree: Optional[ast.AST] = corpus.parse(importer)
        if tree is None:
            continue
        for module, exact in _imported(importer, tree):
            for target in by_suffix.get(module, ()):
                if exact and _module_parts(target) != module:
                    continue
                if target not in live:
                    live.add(target)
                    queue.append(target)
    return live
