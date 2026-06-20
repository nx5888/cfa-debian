#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_code_validation.py — Symbol-level code validation for AI-generated Python code.

Catches hallucination patterns that py_compile (syntax check) misses:
  1. Import resolves to non-existent file
  2. Symbol imported from module doesn't exist there
  3. Modified file breaks downstream importers (files that import it)

Integration:
  - Called by _cfa_write.py _guard_precheck() after every write
  - Called by step 6 verification loop

Usage:
  from _code_validation import validate_code_after_write
  report = validate_code_after_write("path/to/file.py", "project/root/")
  if report.has_errors:
      print(report.errors)
"""

import ast
import os
import sys
import traceback
from pathlib import Path
from typing import List, Tuple, Optional, Set


# Standard library module names (Python 3.10+)
try:
    STDLIB_MODULES = sys.stdlib_module_names
except AttributeError:
    # Fallback for older Python
    STDLIB_MODULES = set()


class ValidationError:
    """A single validation finding."""
    def __init__(self, category: str, message: str, line: int = 0, severity: str = "error"):
        self.category = category
        self.message = message
        self.line = line
        self.severity = severity  # error, warning

    def __repr__(self) -> str:
        loc = f" L{self.line}" if self.line else ""
        return f"[{self.severity.upper()}] {self.category}:{loc} {self.message}"


class ValidationReport:
    """Result of a validation run."""
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []
        self.downstream_failures: List[str] = []

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def has_warnings(self) -> bool:
        return bool(self.warnings)

    def add_error(self, category: str, message: str, line: int = 0):
        err = ValidationError(category, message, line, "error")
        self.errors.append(err)

    def add_warning(self, category: str, message: str, line: int = 0):
        warn = ValidationError(category, message, line, "warning")
        self.warnings.append(warn)

    def merge(self, other: 'ValidationReport'):
        """Merge another report into this one."""
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.downstream_failures.extend(other.downstream_failures)

    def summary(self) -> str:
        parts = [f"_code_validation: {Path(self.filepath).name}"]
        if self.errors:
            parts.append(f" {len(self.errors)} error(s)")
        if self.warnings:
            parts.append(f" {len(self.warnings)} warning(s)")
        if self.downstream_failures:
            parts.append(f" {len(self.downstream_failures)} downstream file(s) affected")
        return ", ".join(parts) if len(parts) > 1 else f"_code_validation: {Path(self.filepath).name} OK"


def parse_python_file(filepath: str) -> Optional[ast.Module]:
    """Parse a Python file and return its AST. Returns None if unparseable."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            source = f.read()
        return ast.parse(source, filename=filepath)
    except SyntaxError as e:
        return None
    except Exception:
        return None


def get_defined_symbols(tree: ast.Module) -> Set[str]:
    """Extract all top-level function/class/variable names from an AST."""
    symbols = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            symbols.add(node.name)
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.add(node.name)
        elif isinstance(node, ast.ClassDef):
            symbols.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.add(target.id)
    return symbols


def get_imports(tree: ast.Module, filepath: str) -> List[Tuple[str, int, str]]:
    """Extract all imports from AST. Returns list of (module_or_name, lineno, import_type)."""
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((alias.name, node.lineno or 0, "import"))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            level = node.level or 0
            prefix = "." * level
            full_module = prefix + module
            for alias in node.names:
                alias_name = alias.asname or alias.name
                imports.append((f"{full_module}:{alias_name}", node.lineno or 0,
                                f"from_{level}"))
    return imports


def find_project_file(module_name: str, base_path: str, project_root: str
                      ) -> Optional[str]:
    """Resolve a Python module name to a file path within the project.

    Handles:
      - 'tools._cfa_write' -> project_root/tools/_cfa_write.py
      - 'tools._cfa_write' -> project_root/tools/_cfa_write/__init__.py
      - '_cfa_write' -> same dir as base_path
    """
    # Check relative to project root (dots as path separators)
    rel_path = module_name.replace('.', os.sep)

    candidates = [
        os.path.join(project_root, rel_path + '.py'),
        os.path.join(project_root, rel_path, '__init__.py'),
    ]

    # Also check relative to the file's directory
    base_dir = os.path.dirname(base_path)
    candidates.extend([
        os.path.join(base_dir, rel_path + '.py'),
        os.path.join(base_dir, rel_path, '__init__.py'),
    ])

    for candidate in candidates:
        normalized = os.path.normpath(candidate)
        if os.path.isfile(normalized):
            return normalized

    return None


def is_stdlib(module_name: str) -> bool:
    """Check if a module is in the Python standard library."""
    # Direct stdlib check
    base = module_name.split('.')[0]
    if base in STDLIB_MODULES:
        return True
    # Common stdlib modules that might not be in stdlib_module_names
    common_stdlib = {
        'os', 'sys', 'json', 're', 'math', 'time', 'datetime', 'collections',
        'itertools', 'functools', 'pathlib', 'typing', 'abc', 'copy', 'hashlib',
        'uuid', 'random', 'statistics', 'decimal', 'fractions', 'io', 'base64',
        'binascii', 'textwrap', 'string', 'struct', 'pickle', 'shelve', 'dbm',
        'sqlite3', 'configparser', 'argparse', 'logging', 'warnings', 'atexit',
        'traceback', 'inspect', 'pprint', 'platform', 'subprocess', 'shutil',
        'tempfile', 'fileinput', 'fnmatch', 'linecache', 'glob', 'ast',
        'asyncio', 'concurrent', 'threading', 'multiprocessing', 'socket',
        'ssl', 'email', 'mailbox', 'mimetypes', 'html', 'http', 'urllib',
        'xml', 'xmlrpc', 'zipfile', 'tarfile', 'gzip', 'bz2', 'lzma',
        'csv', 'calendar', 'locale', 'gettext', 'netrc', 'cgi', 'smtpd',
        'telnetlib', 'uuid', 'secrets', 'venv', 'ensurepip',
    }
    return base in common_stdlib


def resolve_relative_import(level: int, module: str, filepath: str,
                            project_root: str) -> Optional[str]:
    """Resolve a relative import (e.g., 'from .foo import bar')."""
    base_dir = os.path.dirname(os.path.abspath(filepath))
    # Go up 'level' directories
    for _ in range(level - 1):
        base_dir = os.path.dirname(base_dir)

    if not module:
        # from . import something
        init_file = os.path.join(base_dir, '__init__.py')
        return init_file if os.path.isfile(init_file) else None

    # from .module import something
    rel_path = module.replace('.', os.sep)
    candidates = [
        os.path.join(base_dir, rel_path + '.py'),
        os.path.join(base_dir, rel_path, '__init__.py'),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def get_stdlib_and_third_party(filepath: str, project_root: str) -> Set[str]:
    """Get set of stdlib + third-party module names from the project's Python env."""
    known = set(STDLIB_MODULES)
    # Check site-packages
    site_packages_paths = []
    for p in sys.path:
        if 'site-packages' in p and os.path.isdir(p):
            site_packages_paths.append(p)
    for sp in site_packages_paths:
        if os.path.isdir(sp):
            for item in os.listdir(sp):
                name = item.split('-')[0].replace('.', '-').replace('_', '-')
                known.add(name.lower())
                # Also add the directory name directly
                if os.path.isdir(os.path.join(sp, item)):
                    known.add(item)
                elif item.endswith('.dist-info'):
                    known.add(item.replace('.dist-info', '').split('-')[0])
    return known


def validate_python_file(filepath: str, project_root: str
                         ) -> ValidationReport:
    """Validate a single Python file for hallucination patterns.

    Checks:
      1. File parses correctly (syntax)
      2. Imports resolve to real files (within project)
      3. Imported symbols exist in target module
      4. Downstream files that import this file still parse correctly

    Args:
        filepath: Absolute path to the Python file to validate
        project_root: Absolute path to the project root directory

    Returns:
        ValidationReport with errors/warnings
    """
    report = ValidationReport(filepath)

    if not os.path.isfile(filepath):
        report.add_error("file_not_found", f"File does not exist: {filepath}")
        return report

    if not filepath.endswith('.py'):
        # Non-Python files: basic checks only
        return report

    # 1. Parse
    tree = parse_python_file(filepath)
    if tree is None:
        report.add_error("parse_error", f"Cannot parse file (syntax error)")
        return report

    # 2. Get defined symbols in this file
    local_symbols = get_defined_symbols(tree)

    # 3. Get known modules (stdlib + third-party)
    known_external = get_stdlib_and_third_party(filepath, project_root)

    # 4. Validate each import
    imports = get_imports(tree, filepath)
    for imp_spec, lineno, imp_type in imports:
        if imp_type == "import":
            # Check 'import X' - module-level import
            base_module = imp_spec.split('.')[0]

            # Is it stdlib or third-party?
            if is_stdlib(base_module) or base_module in known_external:
                continue

            # Is it a project file?
            resolved = find_project_file(imp_spec, filepath, project_root)
            if resolved is None:
                report.add_error(
                    "unresolved_import",
                    f"Import '{imp_spec}' does not resolve to any project file "
                    f"and is not a stdlib/known package",
                    lineno
                )

        elif imp_type.startswith("from_"):
            level = int(imp_type.split("_")[1])
            parts = imp_spec.split(":", 1)
            full_module = parts[0] if len(parts) > 1 else ""
            imported_name = parts[1] if len(parts) > 1 else ""

            if level > 0:
                # Relative import
                resolved = resolve_relative_import(level, full_module.lstrip('.'),
                                                   filepath, project_root)
            else:
                # Absolute import
                base_module = full_module.split('.')[0]
                if is_stdlib(base_module) or base_module in known_external:
                    continue
                resolved = find_project_file(full_module, filepath, project_root)

            if resolved is None and level == 0:
                # Check if maybe it's a relative to project but not found
                if not is_stdlib(base_module) and base_module not in known_external:
                    report.add_error(
                        "unresolved_from_import",
                        f"From-import module '{full_module}' does not resolve to "
                        f"any project file",
                        lineno
                    )
            elif resolved and imported_name:
                # Check the imported symbol exists in the target module
                target_tree = parse_python_file(resolved)
                if target_tree:
                    target_symbols = get_defined_symbols(target_tree)
                    if imported_name not in target_symbols:
                        report.add_warning(
                            "missing_symbol",
                            f"'{imported_name}' not found in '{full_module}' "
                            f"(found: {', '.join(sorted(target_symbols)[:10]) or '(none)'})",
                            lineno
                        )

    # 5. Check downstream files
    abs_path = os.path.abspath(filepath)
    rel_to_root = os.path.relpath(abs_path, project_root).replace('\\', '/')
    # Convert to module name for matching
    if rel_to_root.endswith('.py'):
        module_pattern = rel_to_root[:-3].replace('/', '.').replace('\\', '.')
    elif rel_to_root.endswith('__init__.py'):
        module_pattern = os.path.dirname(rel_to_root).replace('/', '.').replace('\\', '.')
    else:
        module_pattern = rel_to_root.replace('/', '.').replace('\\', '.')

    # Walk project to find files that import this module
    project_root_abs = os.path.abspath(project_root)
    for root, dirs, files in os.walk(project_root_abs):
        # Skip common non-source dirs
        skip_dirs = {'.git', '__pycache__', '_cache', 'node_modules', 'dist', 'build'}
        dirs[:] = [d for d in dirs if d not in skip_dirs]

        for f in files:
            if not f.endswith('.py'):
                continue
            if f == os.path.basename(filepath):
                continue  # Skip self

            fpath = os.path.join(root, f)
            try:
                with open(fpath, 'r', encoding='utf-8') as fh:
                    source = fh.read()
            except Exception:
                continue

            # Quick check: does this file import our module?
            # Check common import patterns
            dot_module = module_pattern.replace('\\', '.')
            if dot_module not in source:
                continue

            # This file imports us. Check if it still parses.
            try:
                ast.parse(source, filename=fpath)
            except SyntaxError as e:
                report.downstream_failures.append(
                    f"{os.path.relpath(fpath, project_root_abs)}: {e}"
                )

    return report


def validate_code_after_write(filepath: str, project_root: str = None
                              ) -> ValidationReport:
    """Main entry point for guard integration.

    Called by _cfa_write.py _guard_precheck() after every write.
    Called by step 6 verification loop.

    Args:
        filepath: Absolute path to written file
        project_root: Project root (auto-detected if None)

    Returns:
        ValidationReport with findings
    """
    if project_root is None:
        # Auto-detect: look for _memory_ marker
        path = os.path.abspath(filepath)
        while True:
            parent = os.path.dirname(path)
            if parent == path:
                project_root = os.path.dirname(os.path.abspath(filepath))
                break
            if os.path.basename(path) == '_memory_':
                project_root = path
                break
            path = parent

    report = ValidationReport(filepath)

    if filepath.endswith('.py'):
        report = validate_python_file(filepath, project_root)
    elif filepath.endswith('.html'):
        # For HTML files, check basic tag balance (future enhancement)
        pass

    return report


def main():
    """CLI entry point for manual validation."""
    import argparse
    parser = argparse.ArgumentParser(description="Validate Python code after write")
    parser.add_argument("filepath", help="Path to the file to validate")
    parser.add_argument("--project-root", "-r", default=None,
                        help="Project root directory")
    args = parser.parse_args()

    report = validate_code_after_write(args.filepath, args.project_root)
    print(report.summary())
    for err in report.errors:
        print(f"  ERROR: {err}")
    for warn in report.warnings:
        print(f"  WARN:  {warn}")
    for df in report.downstream_failures:
        print(f"  DOWNSTREAM: {df}")

    return 1 if report.has_errors else 0


if __name__ == '__main__':
    sys.exit(main())
