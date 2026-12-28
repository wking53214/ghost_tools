"""Where a Python repository says which packages it needs.

`structure.py` reports an import that is "declared nowhere". That is only
true if every ordinary place to declare a package was read, and if a
package declared under its install name is recognised by its import name.
Measured 2026-12-28 on ten published projects, 18 of 32 such findings were
wrong for one of those two reasons.

Everything here reads text or an AST. Nothing is imported or executed, so a
value a build script computes stays unknown, and is reported as unknown.
"""
from __future__ import annotations

import ast
import configparser
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

#: Import name -> the names it is installed under, where the two differ.
#: Both sides are spelled the way `structure.requirement_name` spells them.
#: The installed environment answers this exactly, but only for what is
#: installed beside the scanner, which for somebody else's repository is
#: usually nothing. Only aliases a reader can check in the package index
#: belong here. One entry can hide an invented name only when the
#: repository really declares the package on the right.
IMPORT_ALIASES: Dict[str, Tuple[str, ...]] = {
    "attr": ("attrs",),
    "bs4": ("beautifulsoup4",),
    "crypto": ("pycryptodome", "pycrypto"),
    "cv2": ("opencv-python", "opencv-python-headless", "opencv-contrib-python",
            "opencv-contrib-python-headless"),
    "dateutil": ("python-dateutil",),
    "docx": ("python-docx",),
    "dotenv": ("python-dotenv",),
    "fitz": ("pymupdf",),
    "git": ("gitpython",),
    "github": ("pygithub",),
    "jose": ("python-jose",),
    "jwt": ("pyjwt",),
    "ldap": ("python-ldap",),
    "magic": ("python-magic",),
    "multipart": ("python-multipart",),
    "mysqldb": ("mysqlclient",),
    "openssl": ("pyopenssl",),
    "pil": ("pillow",),
    "pkg-resources": ("setuptools",),
    "pptx": ("python-pptx",),
    "psycopg2": ("psycopg2-binary",),
    "serial": ("pyserial",),
    "skimage": ("scikit-image",),
    "sklearn": ("scikit-learn",),
    "slugify": ("python-slugify",),
    "socks": ("pysocks",),
    "sqlfmt": ("shandy-sqlfmt",),
    "usb": ("pyusb",),
    "win32api": ("pywin32",),
    "win32con": ("pywin32",),
    "yaml": ("pyyaml",),
    "zmq": ("pyzmq",),
}


def declared_alias(package: str, declared: Set[str]) -> Optional[str]:
    """The declared distribution that provides import `package` under
    another name, or None. An alias nobody declared changes nothing."""
    return next((d for d in IMPORT_ALIASES.get(package, ()) if d in declared), None)


def requirements_files(root: Path) -> List[Path]:
    """`requirements*.txt` at the root, and every `.txt` under a
    `requirements/` directory, which is how a project with many optional
    parts splits the same list."""
    return sorted({p for pattern in ("requirements*.txt", "requirements/**/*.txt")
                   for p in root.glob(pattern) if p.is_file()})


def nested_package_directories(root: Path, files) -> List[Path]:
    """Every directory below `root` that holds a scanned file, or a parent
    of one, outside test and fixture trees.

    One repository can hold several packages, each with its own list. Test
    trees are left out because a manifest there is usually test data, and
    a name written to be found missing must not count as declared.
    """
    found: Set[Path] = set()
    for path in files:
        try:
            parts = path.resolve().relative_to(root).parts[:-1]
        except ValueError:
            continue
        for depth in range(1, len(parts) + 1):
            if parts[depth - 1].lower() in ("test", "tests", "testing", "fixtures"):
                break
            found.add(root.joinpath(*parts[:depth]))
    return sorted(found)


def poetry_dependencies(data: dict) -> List[str]:
    """Names under `[tool.poetry]`, whose tables are keyed by package."""
    poetry = (data.get("tool") or {}).get("poetry")
    if not isinstance(poetry, dict):
        return []
    tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
    groups = poetry.get("group")
    if isinstance(groups, dict):
        tables.extend(g.get("dependencies") for g in groups.values() if isinstance(g, dict))
    return [str(name) for table in tables if isinstance(table, dict)
            for name in table if name != "python"]


def setup_cfg_dependencies(root: Path) -> List[str]:
    """`install_requires` and every extra in setup.cfg."""
    path = root / "setup.cfg"
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, configparser.Error):
        return []
    blocks = [parser.get("options", "install_requires", fallback="")]
    if parser.has_section("options.extras_require"):
        blocks.extend(value for _, value in parser.items("options.extras_require"))
    return [line.strip() for block in blocks for line in block.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _strings(value) -> Optional[List[str]]:
    """The requirement strings in a literal list, or in a literal dict of
    lists. None when it holds anything else."""
    if isinstance(value, str):
        return value.split("\n")
    if isinstance(value, dict):
        value = [item for extra in value.values()
                 for item in ([extra] if isinstance(extra, str) else extra)]
    if isinstance(value, (list, tuple, set)) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


def setup_py_dependencies(root: Path) -> Tuple[List[str], List[str]]:
    """(requirements, notes) from the `setup()` call in setup.py.

    A keyword may be a literal or a name bound once at the top level to a
    literal. Anything else is computed when the package is built, and gets
    a note rather than silence: "declared nowhere" is weaker than it sounds
    in a repository whose declaration this scan could not read.
    """
    try:
        tree = ast.parse((root / "setup.py").read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
        return [], []        # structure._setup_py_unreadable reports a broken file
    bound: Dict[str, List[ast.expr]] = {}
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    bound.setdefault(target.id, []).append(statement.value)
    found: List[str] = []
    notes: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "id", getattr(node.func, "attr", "")) != "setup":
            continue
        for kw in node.keywords:
            if kw.arg not in ("install_requires", "extras_require"):
                continue
            value = kw.value
            if isinstance(value, ast.Name) and len(bound.get(value.id, ())) == 1:
                value = bound[value.id][0]
            try:
                names = _strings(ast.literal_eval(value))
            except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
                names = None
            if names is None:
                notes.append(f"setup.py computes {kw.arg} when the package is built, so "
                             f"what it declares there is not visible to this scan")
            else:
                found.extend(names)
    return found, notes
