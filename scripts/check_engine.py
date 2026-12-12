#!/usr/bin/env python3
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "src" / "engine"
sys.path.insert(0, str(ROOT / "scripts"))
from sync_shelfmark import locate_source  # noqa: E402

failures = 0


def report(ok: bool, message: str) -> None:
    global failures
    failures += 0 if ok else 1
    print(("ok    " if ok else "FAIL  ") + message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_manifest() -> None:
    files = json.loads((ENGINE / "VENDORED.json").read_text())["files"]
    edited = [rel for rel, digest in files.items() if sha256(ENGINE / rel) != digest]
    report(not edited, f"{len(files)} vendored files unmodified" + (f" (edited: {edited})" if edited else ""))


def check_imports() -> None:
    files = json.loads((ENGINE / "VENDORED.json").read_text())["files"]
    modules = sorted({f[:-3].replace("/", ".").removesuffix(".__init__") for f in files if f.endswith(".py")})
    code = (
        "import importlib,sys\nbad=[]\n"
        f"for m in {modules!r}:\n"
        "    try: importlib.import_module(m)\n"
        "    except Exception as e: bad.append(f'{m}: {type(e).__name__}: {e}')\n"
        "print('\\n'.join(bad)); sys.exit(1 if bad else 0)\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PYTHONPATH=str(ENGINE), CONFIG_DIR=tmp, LOG_ROOT=tmp, TMP_DIR=tmp, ENABLE_LOGGING="false")
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=tmp)
    report(result.returncode == 0, f"all {len(modules)} vendored modules import" + (f"\n{result.stdout}{result.stderr[-500:]}" if result.returncode else ""))


def dataclass_fields(path: Path, name: str) -> list[tuple[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return [
                (item.target.id, ast.unparse(item.annotation))
                for item in node.body
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
            ]
    return []


def check_shims(upstream: Path) -> None:
    upstream_fields = dataclass_fields(upstream / "shelfmark/release_sources/__init__.py", "BrowseRecord")
    shim_fields = dataclass_fields(ENGINE / "shelfmark/release_sources/__init__.py", "BrowseRecord")
    report(bool(upstream_fields) and upstream_fields == shim_fields, "BrowseRecord shim matches upstream fields")

    shim_src = (ENGINE / "shelfmark/core/config.py").read_text()
    shim_keys = set(re.findall(r'^\s+"([A-Z0-9_]+)":', shim_src, re.M))
    used: dict[str, set[str]] = {}
    for path in (ENGINE / "shelfmark").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for key in re.findall(r'\b(?:app_|core_)?config\.get\(\s*"([A-Z0-9_]+)"', text):
            used.setdefault(key, set()).add(path.name)
    unknown = sorted(set(used) - shim_keys)
    print(f"info  {len(unknown)} config keys read by vendored code use their in-code default:")
    print("      " + ", ".join(unknown))

    shim_names = {p.relative_to(ENGINE).as_posix() for p in (ENGINE / "shelfmark").rglob("*.py")}
    manifest = set(json.loads((ENGINE / "VENDORED.json").read_text())["files"])
    imported = set()
    for rel in manifest:
        if not rel.endswith(".py"):
            continue
        for node in ast.walk(ast.parse((ENGINE / rel).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("shelfmark"):
                imported.add((node.module, tuple(a.name for a in node.names)))
    gaps = []
    for module, names in sorted(imported):
        rel = module.replace(".", "/")
        target = f"{rel}.py" if f"{rel}.py" in shim_names else f"{rel}/__init__.py"
        if target in shim_names and target not in manifest:
            source = (ENGINE / target).read_text(encoding="utf-8")
            gaps += [f"{module}.{n}" for n in names if n != "*" and not re.search(rf"\b{re.escape(n)}\b", source) and f"{rel}/{n}.py" not in shim_names]
    report(not gaps, "shims export every name the vendored code imports" + (f": missing {gaps}" if gaps else ""))


def check_watched(upstream: Path) -> None:
    recorded = json.loads((ENGINE / "VENDORED.json").read_text()).get("watched", {})
    changed = [rel for rel, digest in recorded.items() if (upstream / rel).is_file() and sha256(upstream / rel) != digest]
    report(not changed, "hand-mirrored upstream files unchanged since last sync" + (f": re-read {changed}" if changed else ""))


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: check_engine.py <shelfmark checkout or zip>")
    upstream, tmp = locate_source(sys.argv[1])
    check_manifest()
    check_imports()
    check_shims(upstream)
    check_watched(upstream)
    if tmp:
        tmp.cleanup()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
