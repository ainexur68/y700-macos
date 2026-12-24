#!/usr/bin/env python3
"""Content-addressed local cache for independently versioned TB321FU artifacts."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
COMPONENTS = ("uefi", "uefi-fd", "uefi-dtb", "kernel", "kernel-report", "system-root", "data-seed", "adt", "boot-config", "vendor-boot", "vendor-report", "stock-vendor-boot")

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def load_manifest(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"manifest not found: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"invalid manifest: {exc}") from exc
    if value.get("schema") != SCHEMA or not isinstance(value.get("components"), dict):
        raise SystemExit("unsupported component manifest schema")
    return value

def cache_root(manifest_path: Path, manifest: dict, override: Path | None = None) -> Path:
    if override is not None:
        return override.expanduser().resolve()
    relative = Path(manifest.get("cache_dir", "cache"))
    if relative.is_absolute() or ".." in relative.parts:
        raise SystemExit("manifest cache_dir must stay inside the manifest directory")
    root = (manifest_path.parent / relative).resolve()
    try:
        root.relative_to(manifest_path.parent.resolve())
    except ValueError as exc:
        raise SystemExit("manifest cache_dir escapes the manifest directory") from exc
    return root

def write_json_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temp_name, path)
    except BaseException:
        try: os.unlink(temp_name)
        except FileNotFoundError: pass
        raise

def add_component(args: argparse.Namespace) -> None:
    source = args.file.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"component file not found: {source}")
    manifest_path = args.manifest.expanduser().resolve()
    if manifest_path.exists():
        manifest = load_manifest(manifest_path)
    else:
        manifest = {"schema": SCHEMA, "board": args.board, "profile": args.profile,
                    "created_utc": datetime.now(timezone.utc).isoformat(),
                    "cache_dir": "cache", "components": {}}
    if args.board and manifest.get("board") not in (None, args.board):
        raise SystemExit("board mismatch; refusing to mix components from different boards")
    if args.profile and manifest.get("profile") not in (None, args.profile):
        raise SystemExit("profile mismatch; refusing to mix components from different OS profiles")
    if args.board: manifest["board"] = args.board
    if args.profile: manifest["profile"] = args.profile
    root = cache_root(manifest_path, manifest, args.cache_dir)
    try: cache_rel = root.relative_to(manifest_path.parent)
    except ValueError as exc:
        raise SystemExit("cache directory must be inside the manifest directory") from exc
    manifest["cache_dir"] = cache_rel.as_posix()
    digest = sha256_file(source)
    relative = Path("sha256") / digest / source.name
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if sha256_file(destination) != digest:
            raise SystemExit(f"corrupt cache object already exists: {destination}")
    else:
        fd, temp_name = tempfile.mkstemp(prefix=source.name + ".", suffix=".tmp", dir=destination.parent)
        os.close(fd)
        try:
            shutil.copy2(source, temp_name)
            if sha256_file(Path(temp_name)) != digest:
                raise SystemExit("copied component failed SHA-256 verification")
            os.replace(temp_name, destination)
        finally:
            if os.path.exists(temp_name): os.unlink(temp_name)
    manifest["components"][args.name] = {
        "filename": source.name, "cache_path": relative.as_posix(),
        "bytes": source.stat().st_size, "sha256": digest,
        "version": args.version, "source_commit": args.source_commit,
        "artifact_type": args.artifact_type,
        "added_utc": datetime.now(timezone.utc).isoformat()}
    write_json_atomic(manifest_path, manifest)
    print(f"stored {args.name}: {source.stat().st_size} bytes sha256={digest}")
    print(f"manifest: {manifest_path}")

def verify_manifest(args: argparse.Namespace) -> dict:
    manifest_path = args.manifest.expanduser().resolve()
    manifest = load_manifest(manifest_path)
    root = cache_root(manifest_path, manifest, args.cache_dir)
    selected = args.names or sorted(manifest["components"])
    missing = sorted(set(selected) - set(manifest["components"]))
    if missing: raise SystemExit("components absent from manifest: " + ", ".join(missing))
    for name in selected:
        item = manifest["components"][name]
        relative = Path(item["cache_path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"unsafe cache path for {name}")
        path = (root / relative).resolve()
        try: path.relative_to(root.resolve())
        except ValueError as exc: raise SystemExit(f"cache path escapes cache root for {name}") from exc
        if not path.is_file(): raise SystemExit(f"cached component missing: {name}: {path}")
        actual_size, actual_hash = path.stat().st_size, sha256_file(path)
        if actual_size != item["bytes"] or actual_hash != item["sha256"]:
            raise SystemExit(f"component integrity failure: {name}")
        print(f"OK {name}: {actual_size} bytes sha256={actual_hash}")
    return manifest

def resolve_components(
    manifest_path: Path,
    names: tuple[str, ...] | list[str],
    *,
    expected_board: str | None = None,
    expected_profile: str | None = None,
    required_artifact_types: dict[str, str] | None = None,
) -> dict:
    """Return verified cache paths and metadata for a required component set.

    This is the programmatic entry point used by image packers. It fails closed
    on missing files, digest/size drift, path traversal, board/profile mismatch,
    or an unexpected artifact_type.
    """
    manifest_path = manifest_path.expanduser().resolve()
    manifest = load_manifest(manifest_path)
    if expected_board and manifest.get("board") != expected_board:
        raise SystemExit(
            f"board mismatch: manifest has {manifest.get('board')!r}, expected {expected_board!r}"
        )
    if expected_profile and manifest.get("profile") != expected_profile:
        raise SystemExit(
            f"profile mismatch: manifest has {manifest.get('profile')!r}, expected {expected_profile!r}"
        )
    root = cache_root(manifest_path, manifest)
    resolved: dict[str, dict] = {}
    for name in names:
        if name not in manifest["components"]:
            raise SystemExit(f"required component absent from manifest: {name}")
        item = manifest["components"][name]
        relative = Path(item["cache_path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"unsafe cache path for {name}")
        path = (root / relative).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError as exc:
            raise SystemExit(f"cache path escapes cache root for {name}") from exc
        if not path.is_file():
            raise SystemExit(f"cached component missing: {name}: {path}")
        if path.stat().st_size != item.get("bytes") or sha256_file(path) != item.get("sha256"):
            raise SystemExit(f"component integrity failure: {name}")
        required_type = (required_artifact_types or {}).get(name)
        if required_type and item.get("artifact_type") != required_type:
            raise SystemExit(
                f"artifact type mismatch for {name}: {item.get('artifact_type')!r}, "
                f"expected {required_type!r}"
            )
        resolved[name] = {"path": path, "metadata": item}
    return {
        "manifest_path": manifest_path,
        "manifest": manifest,
        "manifest_sha256": sha256_file(manifest_path),
        "components": resolved,
    }


def materialize(args: argparse.Namespace) -> None:
    manifest = verify_manifest(args)
    manifest_path = args.manifest.expanduser().resolve()
    root = cache_root(manifest_path, manifest, args.cache_dir)
    output = args.output.expanduser().resolve()
    if output.exists() and any(output.iterdir()) and not args.force:
        raise SystemExit(f"output directory is not empty (pass --force to replace files): {output}")
    output.mkdir(parents=True, exist_ok=True)
    selected = args.names or sorted(manifest["components"])
    for name in selected:
        item = manifest["components"][name]
        filename = item["filename"]
        if Path(filename).name != filename or filename in (".", ".."):
            raise SystemExit(f"unsafe filename for {name}")
        target_dir = output / name
        target_dir.mkdir(parents=True, exist_ok=True)
        try: target_dir.resolve().relative_to(output)
        except ValueError as exc: raise SystemExit(f"staging path escapes output directory for {name}") from exc
        target = target_dir / filename
        if target.exists() and not args.force: raise SystemExit(f"refusing to overwrite: {target}")
        shutil.copy2(root / item["cache_path"], target)
    snapshot = {"schema": SCHEMA, "board": manifest.get("board"), "profile": manifest.get("profile"),
                "components": {name: manifest["components"][name] for name in selected},
                "materialized_utc": datetime.now(timezone.utc).isoformat(),
                "note": "Verified staging set; not a bootable image until passed to the format-specific packer."}
    write_json_atomic(output / "component-manifest.json", snapshot)
    print(f"materialized {len(selected)} verified components to {output}")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add or update one component")
    add.add_argument("--manifest", type=Path, required=True)
    add.add_argument("--file", type=Path, required=True)
    add.add_argument("--name", choices=COMPONENTS, required=True)
    add.add_argument("--version", default="local-unversioned")
    add.add_argument("--board", default="tb321fu")
    add.add_argument("--profile", default="macos-27.3-26C5035r")
    add.add_argument("--source-commit")
    add.add_argument("--artifact-type")
    add.add_argument("--cache-dir", type=Path)
    add.set_defaults(func=add_component)
    verify = sub.add_parser("verify", help="verify cached file sizes and SHA-256")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--cache-dir", type=Path)
    verify.add_argument("--only", dest="names", action="append", choices=COMPONENTS)
    verify.set_defaults(func=verify_manifest)
    stage = sub.add_parser("materialize", help="copy verified components to a staging directory")
    stage.add_argument("--manifest", type=Path, required=True)
    stage.add_argument("--output", type=Path, required=True)
    stage.add_argument("--cache-dir", type=Path)
    stage.add_argument("--only", dest="names", action="append", choices=COMPONENTS)
    stage.add_argument("--force", action="store_true")
    stage.set_defaults(func=materialize)
    args = parser.parse_args()
    try:
        args.func(args)
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
