"""Python files that nothing else in the folder refers to (--orphan-files).

A file counts as used when any one of these is true:

  * another Python file imports it (tests count);
  * a code or config file names it: `tool.py`, `pkg.tool` or `-m tool`;
  * it is run by convention (`__init__.py`, `__main__.py`, `conftest.py`,
    `setup.py`, test files);
  * it is a script (it has a `__main__` guard) and a document names it.

A document naming a module that is not a script does not count: a changelog
line about a file is not a use of it.

Every doubt is settled toward "used", because a false report here invites
somebody to delete working code. So what is reported is a floor. CONFIRMED
means no reference was found, not that the file is safe to remove. Not seen:
a group of files that only refer to each other, and use from outside the
scanned folder. A folder that code loads wholesale (a plugin loader) is not
judged at all.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Sequence, Set, Tuple

from . import corpus
from .references import module_names_for
from .schema import Category, Evidence, Finding, Layer, Severity, Status

DETECTOR = "orphan_file"

_CONVENTIONAL = frozenset({"__init__.py", "__main__.py", "conftest.py", "setup.py", "noxfile.py", "manage.py"})
_DOC_SUFFIXES = frozenset({".md", ".rst", ".txt"})
_CODE_SUFFIXES = frozenset({".py", ".toml", ".yml", ".yaml", ".json", ".ini", ".cfg", ".sh", ".conf", ".service"})
_CODE_NAMES = frozenset({"Dockerfile", "Makefile", "Procfile", "Containerfile"})
_LOADERS = frozenset({"iter_modules", "walk_packages"})


@dataclass
class OrphanReport:
    ran: bool = True
    reason: str = ""
    judged: int = 0
    orphans: int = 0
    #: folders left unjudged because code in them loads modules by computed name
    unjudged_folders: List[str] = field(default_factory=list)


def render_report(report: OrphanReport) -> str:
    if not report.ran:
        return f"ghost_buster: orphan-file check did not run: {report.reason}"
    text = (f"ghost_buster: orphan-file check judged {report.judged} Python file(s), "
            f"{report.orphans} with nothing referring to them")
    if report.unjudged_folders:
        shown = ", ".join(report.unjudged_folders[:5])
        text += f"; not judged (loaded wholesale): {shown}"
    return text


def _conventional(rel: Path) -> bool:
    name = rel.name
    return name in _CONVENTIONAL or name.startswith("test_") or name.endswith("_test.py")


def _main_guard(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "__name__":
            if any(isinstance(c, ast.Constant) and c.value == "__main__" for c in node.comparators):
                return True
    return False


def _computed_loads(rel: Path, tree: ast.AST) -> Tuple[Set[Tuple[str, ...]], Set[str]]:
    """(folders loaded wholesale, words that may name a module) for one file.

    A folder is loaded wholesale by `iter_modules`/`walk_packages` over its own
    package, or by an import whose computed name is built from `__name__`,
    `__package__` or a constant `pkg.` prefix. An import by a name held in a
    variable loads whatever the strings of this file spell, so those are words."""
    folders: Set[Tuple[str, ...]] = set()
    by_variable = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
        if name in _LOADERS:
            folders.add(rel.parent.parts)
        if name not in ("import_module", "__import__") or not node.args or isinstance(node.args[0], ast.Constant):
            continue
        by_variable = True
        inside = [n for a in [*node.args, *(k.value for k in node.keywords)] for n in ast.walk(a)]
        if any(isinstance(n, ast.Name) and n.id in ("__name__", "__package__") for n in inside):
            folders.add(rel.parent.parts)
        for n in inside:
            text = n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) else ""
            if text.endswith(".") and text.strip("."):
                folders.add(tuple(text.strip(".").split(".")))
    words = {n.value.rsplit(".", 1)[-1] for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)} if by_variable else set()
    return folders, words


def _under(folder: Tuple[str, ...], loaded: Set[Tuple[str, ...]]) -> bool:
    """Whether `folder` is, or is inside, a folder loaded wholesale. The top of
    the scanned tree stands only for itself, so one loader there does not
    silence everything."""
    return any(folder == f or (f and any(folder[i:i + len(f)] == f for i in range(len(folder)))) for f in loaded)


def _imports(rel: Path, tree: ast.AST) -> Iterator[Tuple[Tuple[str, ...], bool]]:
    """(dotted parts, is relative) for everything an import statement may load."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield tuple(alias.name.split(".")), False
        elif isinstance(node, ast.ImportFrom):
            base = tuple(node.module.split(".")) if node.module else ()
            if node.level:
                base = rel.parts[:max(len(rel.parts) - node.level, 0)] + base
            if base:
                yield base, bool(node.level)
            for alias in node.names:
                yield (*base, alias.name), bool(node.level)


def _imported_files(modules: Sequence[Path], trees: Dict[Path, ast.AST], root: Path) -> Set[Path]:
    """The files some other file imports. An absolute dotted import matches any
    file whose path ends with it, so a sys.path insert does not make a used
    file look unused. A one-word import matches only a neighbour or a file that
    can be imported by that word."""
    by_tail: Dict[Tuple[str, ...], Set[Path]] = {}
    by_name: Dict[str, Set[Path]] = {}
    exact: Dict[Tuple[str, ...], Path] = {}
    for rel in modules:
        parts = rel.with_suffix("").parts
        exact[parts] = rel
        for start in range(len(parts) - 1):
            by_tail.setdefault(parts[start:], set()).add(rel)
        for name in module_names_for(rel, root):
            by_name.setdefault(name, set()).add(rel)
    used: Set[Path] = set()
    for rel, tree in trees.items():
        for parts, relative in _imports(rel, tree):
            if relative:
                found = {exact[parts]} if parts in exact else set()
            else:
                found = set(by_tail.get(parts, ())) | set(by_name.get(".".join(parts), ()))
                neighbour = rel.parent.parts + parts
                if neighbour in exact:
                    found.add(exact[neighbour])
            used |= found - {rel}
    return used


def _mention_pattern(rel: Path, root: Path) -> "re.Pattern[str]":
    alternatives = [r"(?<![\w])" + re.escape(rel.name) + r"(?![\w])"]
    for name in module_names_for(rel, root):
        if "." in name:
            alternatives.append(r"(?<![\w.])" + re.escape(name) + r"(?![\w])")
        else:
            alternatives.append(r"-m\s+[\"']?" + re.escape(name) + r"(?![\w.])")
    return re.compile("|".join(alternatives))


def _texts(root: Path, excluded: Iterable[str]) -> Iterator[Tuple[Path, str, bool]]:
    """(relative path, text, is a document) for every file that may name another."""
    skip = set(excluded)
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in names:
            # Ghost's own records name the files it reported; reading them back
            # would let the first scan's baseline hide every orphan in it.
            if name.startswith(".ghost_"):
                continue
            path = Path(folder) / name
            suffix = path.suffix.lower()
            document = suffix in _DOC_SUFFIXES
            if not (document or suffix in _CODE_SUFFIXES or name in _CODE_NAMES
                    or name.startswith("Dockerfile")):
                continue
            content = corpus.text(path)
            if content is not None:
                yield path.relative_to(root), content, document


def scan(root: Path, files: Sequence[Path], excluded: Iterable[str] = ()) -> Tuple[List[Finding], OrphanReport]:
    root = Path(os.path.realpath(root))
    report = OrphanReport()
    modules: List[Path] = []
    trees: Dict[Path, ast.AST] = {}
    for path in files:
        if path.suffix != ".py":
            continue
        try:
            rel = Path(os.path.abspath(str(path))).relative_to(root)
        except ValueError:
            continue
        modules.append(rel)
        parsed = corpus.parse(path)
        if parsed is not None:
            trees[rel] = parsed
    if not modules:
        report.ran, report.reason = False, "no Python file to judge"
        return [], report

    loaded: Set[Tuple[str, ...]] = set()
    words: Set[str] = set()
    for rel, tree in trees.items():
        folders, named = _computed_loads(rel, tree)
        loaded |= folders
        words |= named
    report.unjudged_folders = sorted("/".join(f) or "." for f in loaded)

    used = _imported_files(modules, trees, root)
    candidates = {
        rel: _mention_pattern(rel, root) for rel in modules
        if rel in trees and rel not in used and not _conventional(rel)
        and rel.stem not in words and not _under(rel.parent.parts, loaded)
    }
    scripts = {rel for rel in candidates if _main_guard(trees[rel])}
    report.judged = len(modules)

    for where, content, document in _texts(root, excluded):
        if not candidates:
            break
        for rel in [r for r, pattern in candidates.items() if r != where and pattern.search(content)]:
            if not document or rel in scripts:
                del candidates[rel]

    findings = []
    for rel in sorted(candidates):
        what = "script" if rel in scripts else "module"
        findings.append(Finding(
            detector=DETECTOR, category=Category.DEAD_CODE, layer=Layer.MECHANICAL,
            severity=Severity.MAJOR, status=Status.CONFIRMED,
            summary=f"nothing in this folder refers to {what} {rel.as_posix()}",
            evidence=Evidence(file=str(root / rel)),
            detail="No import and no code or config mention was found. It may still be run by hand or "
                   "used from another repository. Keep it (name it where it is used, or --accept it) "
                   "or remove it.",
            attributes={"kind": what},
            identity_key=DETECTOR,
        ))
    report.orphans = len(findings)
    return findings, report
