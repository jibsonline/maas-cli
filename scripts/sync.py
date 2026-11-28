#!/usr/bin/env python3
"""Sync src/maascli and src/apiclient from a canonical/maas release tag.

Usage:
  scripts/sync.py              # latest stable tag
  scripts/sync.py --tag 3.8.0  # a specific tag
  scripts/sync.py --check      # only print the latest stable tag and exit
  scripts/sync.py --root DIR   # sync another checkout of this repo

Copies the two client packages from upstream, strips the server only parts
(snap, init, regiond/django commands), sets the package version to the MAAS
version and checks the result. Exit codes: 0 ok, 1 error, 3 the transform
needs a human (upstream changed something the strip logic depends on).
"""

import argparse
import ast
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

UPSTREAM_URL = "https://github.com/canonical/maas.git"
ROOT = Path(__file__).resolve().parent.parent  # overridden by --root
PACKAGES = ["maascli", "apiclient"]
DROP_FILES = ["maascli/init.py", "maascli/snap.py"]
SKIP_DIRS = {"tests", "testing", "__pycache__"}

# Top level statements in cli.py / __init__.py that mention any of these are
# server only and get removed.
SERVER_TOKENS = [
    "maasserver",
    "provisioningserver",
    "SNAP",
    "snap.",
    "regiond",
    "REGIOND",
    "django",
]

# import name -> PyPI package
KNOWN_DEPS = {
    "OpenSSL": "pyopenssl",
    "colorama": "colorama",
    "httplib2": "httplib2",
    "macaroonbakery": "macaroonbakery",
    "oauthlib": "oauthlib",
    "yaml": "pyyaml",
}
STABLE_TAG = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class NeedsFix(Exception):
    pass


def run(*cmd, cwd=None):
    return subprocess.run(
        cmd, cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def latest_stable_tag():
    out = run("git", "ls-remote", "--tags", "--refs", UPSTREAM_URL)
    tags = []
    for line in out.splitlines():
        name = line.split("refs/tags/", 1)[1]
        m = STABLE_TAG.match(name)
        if m:
            tags.append((tuple(int(x) for x in m.groups()), name))
    return max(tags)[1]


def fetch(tag, dest):
    run("git", "init", "-q", dest)
    run("git", "remote", "add", "origin", UPSTREAM_URL, cwd=dest)
    run("git", "config", "core.sparseCheckout", "true", cwd=dest)
    Path(dest, ".git/info/sparse-checkout").write_text(
        "".join(f"/src/{p}/\n" for p in PACKAGES)
    )
    run(
        "git", "fetch", "-q", "--depth", "1", "--filter=blob:none",
        "origin", f"refs/tags/{tag}:refs/tags/{tag}", cwd=dest,
    )
    run("git", "checkout", "-q", tag, cwd=dest)
    return run("git", "rev-parse", "--short=9", f"{tag}^{{commit}}", cwd=dest).strip()


def copy_packages(upstream):
    for pkg in PACKAGES:
        dst = ROOT / "src" / pkg
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(
            Path(upstream, "src", pkg),
            dst,
            ignore=lambda d, names: [n for n in names if n in SKIP_DIRS],
        )
    for f in DROP_FILES:
        (ROOT / "src" / f).unlink(missing_ok=True)


def strip_module(path, keep_until_loop=None):
    """Remove server only top level statements from a module.

    keep_until_loop: name of a function whose body is cut after its first
    `for ... in COMMANDS.items()` loop (that is where upstream starts adding
    snap and regiond commands).
    """
    src = path.read_text()
    lines = src.splitlines(keepends=True)
    tree = ast.parse(src)
    drop = []  # (start, end) 1-based inclusive line ranges
    removed_names = set()

    for node in tree.body:
        start = node.lineno
        if getattr(node, "decorator_list", None):
            start = node.decorator_list[0].lineno
        text = "".join(lines[start - 1 : node.end_lineno])
        if isinstance(node, ast.ImportFrom) and node.module == "maascli.init":
            removed_names.update(a.asname or a.name for a in node.names)
            drop.append((start, node.end_lineno))
            continue
        if isinstance(node, ast.FunctionDef) and node.name == keep_until_loop:
            continue
        if any(t in text for t in SERVER_TOKENS):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                removed_names.add(node.name)
            drop.append((start, node.end_lineno))

    # Second pass: classes and module level statements that use a removed
    # name go too. Functions are kept; calls inside them are removed below.
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            continue
        used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        if used & removed_names and not any(
            s <= node.lineno <= e for s, e in drop
        ):
            drop.append((node.lineno, node.end_lineno))

    for node in ast.walk(tree):
        # Calls to removed functions inside kept functions, e.g. snap_setup().
        if isinstance(node, ast.FunctionDef):
            for stmt in node.body:
                if (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Call)
                    and isinstance(stmt.value.func, ast.Name)
                    and stmt.value.func.id in removed_names
                ):
                    drop.append((stmt.lineno, stmt.end_lineno))

    if keep_until_loop:
        fn = next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == keep_until_loop),
            None,
        )
        if fn is None:
            raise NeedsFix(f"{path.name}: {keep_until_loop}() not found")
        loop = next(
            (
                s for s in fn.body
                if isinstance(s, ast.For) and "COMMANDS.items()" in ast.unparse(s.iter)
            ),
            None,
        )
        if loop is None:
            raise NeedsFix(f"{path.name}: COMMANDS loop not found in {keep_until_loop}()")
        if fn.end_lineno > loop.end_lineno:
            drop.append((loop.end_lineno + 1, fn.end_lineno))

    gone = set()
    for s, e in drop:
        # Take the comment block sitting right above a removed statement too.
        while s > 1 and lines[s - 2].lstrip().startswith("#"):
            s -= 1
        gone.update(range(s, e + 1))
    out = [l for i, l in enumerate(lines, 1) if i not in gone]
    text = re.sub(r"\n{3,}", "\n\n\n", "".join(out))
    # Inside functions, never leave two blank lines in a row.
    text = re.sub(r"\n\n\n(?=[ \t]+\S)", "\n\n", text).rstrip() + "\n"
    path.write_text(text)


def pyflakes():
    return subprocess.run(
        [sys.executable, "-m", "pyflakes", "src"],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout


def drop_unused_imports():
    # Delete bottom-up per file so earlier line numbers stay valid, and
    # repeat until pyflakes reports nothing unused.
    for _ in range(5):
        hits = {}
        for line in pyflakes().splitlines():
            m = re.match(r"(.+?):(\d+):\d+:? '([\w.]+)' imported but unused", line)
            if m:
                hits.setdefault(m.group(1), []).append((int(m.group(2)), line))
        if not hits:
            return
        for fname, found in hits.items():
            f = ROOT / fname
            lines = f.read_text().splitlines(keepends=True)
            for n, line in sorted(found, reverse=True):
                if re.fullmatch(r"(import \S+|from \S+ import \w+)\n", lines[n - 1]):
                    del lines[n - 1]
                else:
                    raise NeedsFix(f"unused import needs a manual edit: {line}")
            f.write_text("".join(lines))


def third_party_imports():
    names = set()
    for py in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(py.read_text())):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names.add(node.module.split(".")[0])
    stdlib = set(sys.stdlib_module_names)
    return sorted(n for n in names if n not in stdlib and n not in PACKAGES)


def check():
    problems = []
    lint = pyflakes()
    if lint.strip():
        problems.append("pyflakes:\n" + lint)
    for py in (ROOT / "src").rglob("*.py"):
        text = py.read_text()
        for t in ("maasserver", "provisioningserver", "django", "maascli.snap", "maascli.init"):
            if re.search(rf"^\s*(from|import) {re.escape(t)}", text, re.M):
                problems.append(f"{py.relative_to(ROOT)} still imports {t}")
    unknown = [n for n in third_party_imports() if n not in KNOWN_DEPS]
    if unknown:
        problems.append(f"new third party imports, add to KNOWN_DEPS: {unknown}")
    if problems:
        raise NeedsFix("\n".join(problems))


def update_metadata(tag, sha):
    deps = sorted(KNOWN_DEPS[n] for n in third_party_imports() if n in KNOWN_DEPS)
    p = ROOT / "pyproject.toml"
    s = p.read_text()
    s = re.sub(r'(?m)^version = ".*"$', f'version = "{tag}"', s)
    dep_block = "dependencies = [\n" + "".join(f'  "{d}",\n' for d in deps) + "]"
    s = re.sub(r"dependencies = \[.*?\]", dep_block, s, flags=re.S)
    p.write_text(s)
    (ROOT / "UPSTREAM").write_text(f"{tag} {sha}\n")
    edits = {
        "README.md": (r"(?m)^Upstream base: .*$", f"Upstream base: canonical/maas `{tag}` ({sha})."),
        "NOTICE": (r"\(upstream [^)]*\)", f"(upstream tag {tag}, commit {sha})"),
    }
    for name, (pattern, repl) in edits.items():
        f = ROOT / name
        f.write_text(re.sub(pattern, repl, f.read_text()))


def stable_tags():
    out = run("git", "ls-remote", "--tags", "--refs", UPSTREAM_URL)
    tags = []
    for line in out.splitlines():
        name = line.split("refs/tags/", 1)[1]
        m = STABLE_TAG.match(name)
        if m:
            tags.append(tuple(int(x) for x in m.groups()))
    return sorted(tags)


def plan(remote="origin"):
    """Print a JSON list of {branch, tag} that need a sync PR.

    main follows the newest MAAS release (and moves to a new series when one
    comes out). X.Y branches only pick up patch releases in their series.
    """
    import json

    run("git", "fetch", "-q", remote, cwd=ROOT)
    branches = [
        b.strip().split("/", 1)[1]
        for b in run("git", "branch", "-r", "--format=%(refname:short)", cwd=ROOT).splitlines()
        if b.startswith(f"{remote}/")
    ]
    branches = [b for b in branches if b == "main" or re.fullmatch(r"\d+\.\d+", b)]
    upstream = stable_tags()
    todo = []
    for b in branches:
        try:
            cur = run("git", "show", f"{remote}/{b}:UPSTREAM", cwd=ROOT).split()[0]
        except subprocess.CalledProcessError:
            continue
        cur_t = tuple(int(x) for x in cur.split("."))
        if b == "main":
            cands = [t for t in upstream if t > cur_t]
        else:
            cands = [t for t in upstream if t[:2] == cur_t[:2] and t > cur_t]
        if cands:
            todo.append({"branch": b, "tag": ".".join(map(str, max(cands)))})
    print(json.dumps(todo))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--plan", action="store_true", help="print branches needing a sync as JSON")
    ap.add_argument("--root", help="repo checkout to sync (default: this repo)")
    args = ap.parse_args()
    if args.root:
        global ROOT
        ROOT = Path(args.root).resolve()

    if args.plan:
        plan()
        return 0

    tag = args.tag or latest_stable_tag()
    if args.check:
        print(tag)
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        sha = fetch(tag, tmp)
        copy_packages(tmp)
    try:
        strip_module(ROOT / "src/maascli/__init__.py")
        strip_module(ROOT / "src/maascli/cli.py", keep_until_loop="register_cli_commands")
        drop_unused_imports()
        check()
    except NeedsFix as e:
        print(f"NEEDS FIX:\n{e}", file=sys.stderr)
        update_metadata(tag, sha)
        return 3
    update_metadata(tag, sha)
    print(f"synced to {tag} ({sha})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
