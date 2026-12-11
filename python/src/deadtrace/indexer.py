"""AST function discovery and bytecode executable-line indexing."""

from __future__ import annotations

import ast
import dis
import os
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset(
    {
        ".venv",
        "venv",
        ".env",
        "env",
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "tests",
        "test",
        "build",
        "dist",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "site-packages",
    }
)


@dataclass(frozen=True)
class FunctionInfo:
    """Metadata for a discovered Python function or method."""

    file: str
    function: str
    start_line: int
    end_line: int
    executable_lines: frozenset[int]


@dataclass(frozen=True)
class CodeIndex:
    """Complete index of functions and executable lines under an application root."""

    root: Path
    functions: tuple[FunctionInfo, ...]
    by_file: dict[str, tuple[FunctionInfo, ...]]


def _collect_executable_lines(code_obj: types.CodeType) -> set[int]:
    """Recursively collect all executable line numbers from a compiled code object."""
    lines: set[int] = set()
    stack: list[types.CodeType] = [code_obj]
    while stack:
        current = stack.pop()
        if hasattr(current, "co_lines"):
            for _, _, lineno in current.co_lines():
                if lineno is not None and lineno > 0:
                    lines.add(lineno)
        else:
            for _, lineno in dis.findlinestarts(current):
                if lineno is not None and lineno > 0:
                    lines.add(lineno)
        for const in current.co_consts:
            if isinstance(const, types.CodeType):
                stack.append(const)
    return lines


class _FunctionVisitor(ast.NodeVisitor):
    """AST visitor collecting top-level, nested, and class-method functions."""

    def __init__(self, rel_path: str, file_exec_lines: set[int]) -> None:
        self._rel_path = rel_path
        self._file_exec_lines = file_exec_lines
        self._scope: list[str] = []
        self.functions: list[FunctionInfo] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qualname = ".".join([*self._scope, node.name]) if self._scope else node.name
        start_line = node.lineno
        end_line = node.end_lineno or node.lineno
        exec_lines = frozenset(
            ln for ln in self._file_exec_lines if start_line <= ln <= end_line
        )
        self.functions.append(
            FunctionInfo(
                file=self._rel_path,
                function=qualname,
                start_line=start_line,
                end_line=end_line,
                executable_lines=exec_lines,
            )
        )
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)


def index_file(
    file_path: Path,
    rel_path: str,
    *,
    track_lines: bool = True,
) -> list[FunctionInfo]:
    """Parse a single Python file and return its FunctionInfo entries."""
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []

    exec_lines: set[int] = set()
    if track_lines:
        try:
            compiled = compile(tree, rel_path, "exec")
            exec_lines = _collect_executable_lines(compiled)
        except (SyntaxError, ValueError, TypeError):
            exec_lines = set()

    visitor = _FunctionVisitor(rel_path, exec_lines)
    visitor.visit(tree)
    return visitor.functions


def index_directory(
    root: str | Path,
    *,
    exclude_dirs: Iterable[str] | None = None,
    track_lines: bool = True,
) -> CodeIndex:
    """Walk `root` and index all Python functions and executable lines."""
    resolved_root = Path(root).resolve()
    excluded = set(DEFAULT_EXCLUDE_DIRS)
    if exclude_dirs is not None:
        excluded.update(exclude_dirs)

    all_functions: list[FunctionInfo] = []
    by_file: dict[str, tuple[FunctionInfo, ...]] = {}

    for dirpath, dirnames, filenames in os.walk(resolved_root):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in excluded
        )
        for filename in sorted(filenames):
            if not filename.endswith(".py"):
                continue
            full_path = Path(dirpath) / filename
            rel_path = full_path.relative_to(resolved_root).as_posix()
            funcs = index_file(full_path, rel_path, track_lines=track_lines)
            if funcs:
                all_functions.extend(funcs)
                by_file[rel_path] = tuple(funcs)

    return CodeIndex(
        root=resolved_root,
        functions=tuple(all_functions),
        by_file=by_file,
    )
