#!/usr/bin/env python3
"""Shared tool discovery, provenance and deterministic-build helpers.

Candidate builders must not assume fixed `/tmp` tool paths.  Every external
tool is resolved in this order:

1. explicit CLI argument;
2. environment variable (`TB321FU_MTOOLS_BIN` / `TB321FU_TIANO_COMPRESS`);
3. `PATH` lookup.

Missing or non-executable tools fail closed with an actionable message.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess

ENV_MTOOLS_BIN = 'TB321FU_MTOOLS_BIN'
ENV_TIANO_COMPRESS = 'TB321FU_TIANO_COMPRESS'
# FAT/DOS timestamps start at 1980-01-01T00:00:00Z.  Using a fixed epoch keeps
# mcopy-written directory entries reproducible across wall-clock time.
DEFAULT_SOURCE_DATE_EPOCH = 315532800


class ToolError(RuntimeError):
    """Raised when a required build tool cannot be resolved or executed."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def describe_path(path: Path, root: Path) -> str:
    """Return a repository-relative path when possible, otherwise absolute."""
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(Path(root).resolve()))
    except ValueError:
        return str(resolved)


def resolve_executable(
    name: str,
    explicit: str | os.PathLike[str] | None = None,
    env_var: str | None = None,
    purpose: str | None = None,
    search_names: tuple[str, ...] = (),
) -> Path:
    """Resolve one executable from CLI, environment variable, or PATH."""
    label = purpose or name
    if explicit is not None and str(explicit) != '':
        candidate = Path(str(explicit)).expanduser()
        if not _executable(candidate):
            raise ToolError(f'{label} from CLI is missing or not executable: {candidate}')
        return candidate.absolute()
    if env_var and os.environ.get(env_var):
        candidate = Path(os.environ[env_var]).expanduser()
        if not _executable(candidate):
            raise ToolError(f'{label} from {env_var} is missing or not executable: {candidate}')
        return candidate.absolute()
    for candidate_name in (name, *search_names):
        found = shutil.which(candidate_name)
        if found:
            return Path(found).absolute()
    hint = f'pass the CLI option' + (f', set {env_var}' if env_var else '') + f', or add {name} to PATH'
    raise ToolError(f'{label} not found; {hint}')


def resolve_mtools(
    names: tuple[str, ...] | list[str],
    explicit: str | os.PathLike[str] | None = None,
    env_var: str = ENV_MTOOLS_BIN,
) -> dict[str, Path]:
    """Resolve a set of mtools executables from a directory, env var, or PATH."""
    required = list(names)
    for source, directory in (
        ('CLI', explicit),
        (env_var, os.environ.get(env_var)),
    ):
        if directory is None or str(directory) == '':
            continue
        root = Path(str(directory)).expanduser()
        if not root.is_dir():
            raise ToolError(f'mtools directory from {source} not found: {root}')
        missing = [name for name in required if not _executable(root / name)]
        if missing:
            raise ToolError(
                f'mtools directory {root} (from {source}) is missing executables: {", ".join(missing)}'
            )
        return {name: (root / name).absolute() for name in required}
    resolved: dict[str, Path] = {}
    missing = []
    for name in required:
        found = shutil.which(name)
        if found:
            resolved[name] = Path(found).absolute()
        else:
            missing.append(name)
    if missing:
        raise ToolError(
            f'mtools not found on PATH ({", ".join(missing)}); pass --mtools-bin, '
            f'set {env_var}, or install mtools'
        )
    return resolved


def describe_tool(path: Path, version_args: tuple[str, ...] = ('--version',), timeout: int = 20) -> dict:
    """Record tool identity, binary hash and version output for a manifest."""
    invoked = Path(path).absolute()
    if not _executable(invoked):
        raise ToolError(f'tool is missing or not executable: {invoked}')
    resolved = invoked.resolve()
    env = dict(os.environ, TZ='UTC', LC_ALL='C', LANG='C')
    try:
        proc = subprocess.run(
            [str(invoked), *version_args],
            env=env,
            capture_output=True,
            text=True,
            errors='replace',
            timeout=timeout,
        )
        output = (proc.stdout + proc.stderr).strip()
        returncode: int | None = proc.returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        output = f'version command failed: {exc}'
        returncode = None
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return {
        'path': str(invoked),
        'resolved_path': str(resolved),
        'bytes': resolved.stat().st_size,
        'sha256': sha256_file(resolved),
        'version_command': [invoked.name, *version_args],
        'version_rc': returncode,
        'version': lines[0] if lines and returncode == 0 else 'unknown',
        'version_output': output[:4096],
    }


def describe_mtools(tools: dict[str, Path]) -> dict:
    return {'tools': {name: describe_tool(path) for name, path in sorted(tools.items())}}


def platform_record() -> dict:
    return {
        'system': platform.system(),
        'release': platform.release(),
        'machine': platform.machine(),
        'python': platform.python_version(),
        'python_implementation': platform.python_implementation(),
    }


def resolve_source_date_epoch(
    explicit: str | int | None = None,
    env_var: str = 'SOURCE_DATE_EPOCH',
    default: int = DEFAULT_SOURCE_DATE_EPOCH,
) -> int:
    """Resolve the fixed timestamp used for deterministic FAT metadata."""
    raw: str | int | None = explicit
    if raw is None or raw == '':
        raw = os.environ.get(env_var) or None
    if raw is None:
        return default
    try:
        epoch = int(raw)
    except (TypeError, ValueError) as exc:
        raise ToolError(f'source date epoch must be an integer: {raw!r}') from exc
    if epoch < 0:
        raise ToolError(f'source date epoch must be non-negative: {epoch}')
    return epoch


def build_tools_manifest(
    mtools: dict[str, Path] | None = None,
    tiano: Path | None = None,
    source_date_epoch: int | None = None,
) -> dict:
    record: dict = {
        'schema_version': 1,
        'platform': platform_record(),
    }
    if source_date_epoch is not None:
        record['source_date_epoch'] = source_date_epoch
    if mtools is not None:
        record['mtools'] = describe_mtools(mtools)
    if tiano is not None:
        record['tiano_compress'] = describe_tool(tiano)
    return record
