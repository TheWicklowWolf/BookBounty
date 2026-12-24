#!/usr/bin/env python3
import argparse
import ast
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "src" / "engine"
PKG = ENGINE / "shelfmark"
MANIFEST = ENGINE / "VENDORED.json"

ENTRYPOINTS = [
    "shelfmark/release_sources/direct_download/annas_archive.py",
    "shelfmark/release_sources/libgen/scraper.py",
    "shelfmark/release_sources/direct_download/oceanofpdf.py",
    "shelfmark/bypass/internal_bypasser.py",
    "shelfmark/bypass/external_bypasser.py",
    "shelfmark/core/mirrors.py",
    "shelfmark/download/doh_wireformat.py",
]

DATA_FILES = ["data/book-languages.json"]

WATCHED = {
    "shelfmark/release_sources/libgen/handler.py": "engine/direct.py _download_libgen",
    "shelfmark/release_sources/libgen/source.py": "engine/direct.py query_variants / _search_libgen",
    "shelfmark/release_sources/direct_download/source.py": "engine/direct.py _search_annas_archive",
    "shelfmark/core/search_plan.py": "engine/direct.py query_variants",
}

SHIMMED = {
    "shelfmark/__init__.py",
    "shelfmark/core/config.py",
    "shelfmark/config/settings.py",
    "shelfmark/core/settings_registry.py",
    "shelfmark/core/user_db.py",
    "shelfmark/core/request_policy.py",
    "shelfmark/release_sources/__init__.py",
    "shelfmark/release_sources/direct_download/__init__.py",
    "shelfmark/release_sources/libgen/__init__.py",
}


def locate_source(arg: str) -> tuple[Path, tempfile.TemporaryDirectory | None]:
    path = Path(arg).resolve()
    if path.is_file() and path.suffix == ".zip":
        tmp = tempfile.TemporaryDirectory()
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp.name)
        roots = [p for p in Path(tmp.name).iterdir() if (p / "shelfmark").is_dir()]
        if not roots:
            sys.exit("no shelfmark/ package found in archive")
        return roots[0], tmp
    if (path / "shelfmark").is_dir():
        return path, None
    sys.exit("source must be a Shelfmark checkout or zip")


def module_file(src: Path, module: str) -> str | None:
    rel = module.replace(".", "/")
    if (src / f"{rel}.py").is_file():
        return f"{rel}.py"
    if (src / rel / "__init__.py").is_file():
        return f"{rel}/__init__.py"
    return None


def shelfmark_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
            for child in ast.walk(node):
                child._skip = True
    for node in ast.walk(tree):
        if getattr(node, "_skip", False):
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("shelfmark"):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module.startswith("shelfmark"):
                found.add(node.module)
                for alias in node.names:
                    found.add(f"{node.module}.{alias.name}")
    return found


def with_parent_packages(rel: str) -> set[str]:
    parts = Path(rel).parts[:-1]
    return {"/".join(parts[: i + 1]) + "/__init__.py" for i in range(len(parts))}


def collect(src: Path) -> tuple[set[str], set[str]]:
    todo = list(ENTRYPOINTS)
    seen: set[str] = set()
    missing: set[str] = set()
    while todo:
        rel = todo.pop()
        if rel in seen or rel in SHIMMED:
            continue
        if not (src / rel).is_file():
            missing.add(rel)
            continue
        seen.add(rel)
        for pkg_init in with_parent_packages(rel):
            if pkg_init not in seen and pkg_init not in SHIMMED:
                todo.append(pkg_init)
        for module in shelfmark_imports(src / rel):
            target = module_file(src, module)
            if target and target not in seen:
                todo.append(target)
    return seen, missing


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Vendor Shelfmark engine files verbatim")
    parser.add_argument("source", help="Shelfmark checkout directory or .zip")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    src, tmp = locate_source(args.source)
    files, missing = collect(src)
    for data_file in DATA_FILES:
        if (src / data_file).is_file():
            files.add(data_file)
        else:
            missing.add(data_file)
    old = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"files": {}}
    old_files: dict[str, str] = old.get("files", {})
    new_files = {rel: sha256(src / rel) for rel in sorted(files)}

    added = sorted(set(new_files) - set(old_files))
    removed = sorted(set(old_files) - set(new_files))
    changed = sorted(r for r in new_files if r in old_files and new_files[r] != old_files[r])

    print(f"{len(new_files)} files, {sum((src / r).read_text(encoding='utf-8').count(chr(10)) for r in new_files)} lines")
    for label, items in (("added", added), ("changed", changed), ("removed", removed)):
        print(f"{label}: {len(items)}")
        for item in items:
            print(f"  {item}")
    for item in sorted(missing):
        print(f"missing upstream: {item}")

    watched_new = {rel: sha256(src / rel) for rel in WATCHED if (src / rel).is_file()}
    watched_old = old.get("watched", {})
    review = sorted(rel for rel in watched_new if watched_old.get(rel) not in (None, watched_new[rel]))
    print(f"review mirrored logic: {len(review)}")
    for rel in review:
        print(f"  {rel} -> {WATCHED[rel]}")

    if args.dry_run:
        return

    for rel in removed:
        target = ENGINE / rel
        if target.exists():
            target.unlink()
    for rel in new_files:
        dest = ENGINE / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, dest)
    for shim in SHIMMED:
        if not (ENGINE / shim).exists():
            print(f"shim missing: {shim}")
    MANIFEST.write_text(json.dumps({"files": new_files, "watched": watched_new}, indent=2, sort_keys=True) + "\n")
    if tmp:
        tmp.cleanup()


if __name__ == "__main__":
    main()
