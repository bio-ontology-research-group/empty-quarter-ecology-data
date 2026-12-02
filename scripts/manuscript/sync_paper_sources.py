#!/usr/bin/env python3
"""Copy the authoritative manuscript sources into paper/ (`make sync-paper`).

The manuscript is edited in its own checkout; paper/ holds the copy from which
`make paper` builds sn-article.pdf and sn-supplement.pdf and against which
`make test` and `make numbers` check the package.

Copied from SOURCE (a manuscript checkout) to TARGET (default <repo>/paper):
  * the roots sn-article.tex and sn-supplement.tex;
  * every file they use, found by following \\input, \\include, \\includegraphics,
    \\lstinputlisting, \\bibliography, \\bibliographystyle, \\documentclass (class
    and the bibliography style named in its options) and \\usepackage of local
    .sty files, recursively, ignoring commented-out lines;
  * the fixed set: 0*.tex, kg_model.tex, knowledge_examples.tex,
    resource_workflow.tex, id_spaces.tex, sn-bibliography.bib, sn-jnl.cls,
    sn-*.bst, AUTHORITATIVE_MANUSCRIPT.md, and the folders figures/ and
    updated_tables/ (when present in SOURCE).
Files already in TARGET that are not part of the copy are kept and listed as
"not in source set" (the package tests still read some retained artifacts).

SOURCE defaults to $MANUSCRIPT_DIR, else ../empty-quarter-data-current relative
to the repository root. Nothing is deleted. With --dry-run only the plan is
printed. The manuscript commit (if SOURCE is a Git checkout) is printed so the
copy can be cited.

Usage (repository root):
    python3 scripts/manuscript/sync_paper_sources.py [SOURCE] [TARGET] [--dry-run]
Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROOTS = ("sn-article.tex", "sn-supplement.tex")
FIXED_GLOBS = ("0*.tex", "kg_model.tex", "knowledge_examples.tex", "resource_workflow.tex",
               "id_spaces.tex", "sn-bibliography.bib", "sn-jnl.cls", "sn-*.bst",
               "AUTHORITATIVE_MANUSCRIPT.md")
FIXED_DIRS = ("figures", "updated_tables")
GRAPHIC_EXT = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps")
COMMAND = re.compile(
    r"\\(?P<cmd>input|include|includegraphics|lstinputlisting|bibliography|bibliographystyle|"
    r"documentclass|usepackage)\*?\s*(?:\[(?P<opt>[^\]]*)\])?\s*\{(?P<arg>[^}]+)\}")


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in text.splitlines())


def first_existing(source: Path, name: str, extensions: tuple[str, ...]) -> Path | None:
    for ext in extensions:
        candidate = source / f"{name}{ext}"
        if candidate.is_file():
            return candidate
    return None


def used_files(source: Path) -> tuple[set[Path], list[str]]:
    """Files reachable from the two roots, and references that could not be resolved."""
    seen: set[Path] = set()
    missing: list[str] = []
    queue = [source / name for name in ROOTS]
    for path in queue:
        if not path.is_file():
            missing.append(str(path.relative_to(source)))
    queue = [p for p in queue if p.is_file()]
    while queue:
        path = queue.pop()
        if path in seen:
            continue
        seen.add(path)
        if path.suffix != ".tex":
            continue
        for m in COMMAND.finditer(strip_comments(path.read_text(encoding="utf-8", errors="replace"))):
            cmd, arg, opt = m.group("cmd"), m.group("arg").strip(), m.group("opt") or ""
            found: list[Path | None] = []
            if cmd in ("input", "include"):
                found = [first_existing(source, arg, ("", ".tex") if arg.endswith(".tex") else (".tex", ""))]
            elif cmd == "includegraphics":
                found = [first_existing(source, arg, GRAPHIC_EXT)]
            elif cmd == "lstinputlisting":
                found = [first_existing(source, arg, ("",))]
            elif cmd == "bibliography":
                found = [first_existing(source, b.strip(), (".bib",)) for b in arg.split(",")]
            elif cmd == "bibliographystyle":
                found = [first_existing(source, arg, (".bst",))]
            elif cmd == "documentclass":
                cls = first_existing(source, arg, (".cls",))  # None: class of the TeX installation
                found = [cls] if cls else []
                found += [first_existing(source, o.strip(), (".bst",)) for o in opt.split(",")
                          if (source / f"{o.strip()}.bst").is_file()]
            elif cmd == "usepackage":
                found = [first_existing(source, name.strip(), (".sty",)) for name in arg.split(",")]
                found = [f for f in found if f is not None]  # packages from the TeX installation
            for item in found:
                if item is None:
                    missing.append(f"{path.name}: \\{cmd}{{{arg}}}")
                else:
                    queue.append(item)
    return seen, missing


def plan(source: Path) -> tuple[list[Path], list[str]]:
    files, missing = used_files(source)
    for pattern in FIXED_GLOBS:
        files.update(p for p in source.glob(pattern) if p.is_file())
    for folder in FIXED_DIRS:
        if (source / folder).is_dir():
            files.update(p for p in (source / folder).rglob("*") if p.is_file())
    return sorted(files), missing


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    default_source = Path(os.environ.get("MANUSCRIPT_DIR") or ROOT.parent / "empty-quarter-data-current")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("source", nargs="?", type=Path, default=default_source)
    parser.add_argument("target", nargs="?", type=Path, default=ROOT / "paper")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    source, target = args.source.resolve(), args.target.resolve()
    if not (source / "sn-article.tex").is_file():
        print(f"not a manuscript checkout (no sn-article.tex): {source}", file=sys.stderr)
        return 2
    files, missing = plan(source)
    if missing:
        for item in missing:
            print(f"UNRESOLVED {item}", file=sys.stderr)
        return 1
    commit = subprocess.run(["git", "-C", str(source), "log", "-1", "--format=%H %cI"],
                            capture_output=True, text=True)
    status = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "--untracked-files=no"],
                            capture_output=True, text=True)
    if commit.returncode == 0:
        dirty = " (with uncommitted changes)" if status.stdout.strip() else ""
        print(f"source {source} at commit {commit.stdout.strip()}{dirty}")
    else:
        print(f"source {source} (not a Git checkout)")
    counts = {"new": 0, "changed": 0, "same": 0}
    for path in files:
        relative = path.relative_to(source)
        destination = target / relative
        state = ("new" if not destination.exists()
                 else "same" if destination.is_file() and digest(destination) == digest(path) else "changed")
        counts[state] += 1
        if state != "same":
            print(f"{state:8} {relative}")
            if not args.dry_run:
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.is_symlink():
                    destination.unlink()
                shutil.copy2(path, destination)
    copied = {target / p.relative_to(source) for p in files}
    extra = sorted(
        Path(folder, name).relative_to(target)
        for folder, _dirs, names in os.walk(target)  # does not enter symlinked folders
        for name in names
        if Path(folder, name) not in copied and not Path(folder, name).is_symlink()
        and not re.search(r"\.(aux|bbl|blg|fdb_latexmk|fls|log|out|synctex\.gz|toc|pdf)$", name)
    ) if target.is_dir() else []
    for relative in extra:
        print(f"kept     {relative} (not in source set)")
    verb = "would copy" if args.dry_run else "copied"
    print(f"{verb}: {counts['new']} new, {counts['changed']} changed; unchanged {counts['same']}; "
          f"kept {len(extra)} other files in {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
