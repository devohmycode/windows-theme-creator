#!/usr/bin/env python3
"""Checks the repository before a release: nothing personal, nothing temporary, English only.

    python tools/check_release.py [--root <repo>]

Exit code 1 lists every finding as path:line: reason. Rules:
- personal data: a real user profile path, a drive path into someone's documents, an e-mail
  address other than the maintainer's;
- history: wording that records one person's choices or one machine ("the user chose",
  "on this PC") instead of describing how the skills work;
- language: letters outside ASCII are allowed only in the words listed in ALLOWED_WORDS (the
  trigger words of the skill descriptions) and in typographic symbols;
- files: caches, archives and files over MAX_BYTES.
"""
import argparse
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MAX_BYTES = 2 * 1024 * 1024
TEXT_SUFFIXES = {".py", ".ps1", ".md", ".json", ".svg", ".yml", ".yaml", ".txt", ".toml", ".inf", ""}
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__"}  # caches: .gitignore covers them
BAD_FILES = re.compile(r"(\.7z$|\.zip$|\.tmp$|\.log$)", re.I)

PERSONAL = [
    (re.compile(r"\b[A-Z]:[\\/]+Users[\\/]+(?!<|%|\$|\{|Public\b|Default\b|name\b|you\b)[A-Za-z0-9._-]+", re.I),
     "personal profile path"),
    (re.compile(r"\b[D-Z]:[\\/]+Users\b", re.I), "path on a personal drive"),
    (re.compile(r"\bGildas\b", re.I), "personal name"),
    (re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[a-z]{2,}"), "e-mail address"),
]
ALLOWED_EMAILS = {"ohmycodedev@gmail.com"}
HISTORY = [
    (re.compile(r"\bthe user (chose|validated|preferred|picked|decided|wanted|compared)\b", re.I), "records a choice"),
    (re.compile(r"\bthe user's (choice|clones?|original files)\b", re.I), "records a choice"),
    (re.compile(r"\b(measured|installed) on this (PC|machine)\b", re.I), "describes one machine"),
    (re.compile(r"\b(TODO|FIXME|XXX|HACK)\b"), "unfinished work"),
    (re.compile(r"\b(milestone|sprint|worker [0-9])\b", re.I), "planning wording"),
    (re.compile(r"\bW[1-5]\b"), "planning wording"),
]
# Trigger words of the skill descriptions, and localized names the scripts must recognize.
ALLOWED_WORDS = {"icône", "icônes", "écran", "fond d'écran", "curseur", "Caméra", "[ée]"}
SYMBOLS = set("←→↑↓↔↖↗↘↙×Δ°–—…·•≈≤≥±½¼¾⅓µ’‘“”«»│├└─┌┐┘┬┴┼▸▶✓✗✔✘ ╭╮╰◷◓▰")
NON_ASCII_WORD = re.compile(r"[^\x00-\x7F]")


def text_files(root: Path):
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts) or not p.is_file():
            continue
        yield p


def check_line(line: str, *, localized_prompt=False):
    for rx, why in PERSONAL:
        for m in rx.finditer(line):
            if why == "e-mail address" and m.group(0).lower() in ALLOWED_EMAILS:
                continue
            yield f"{why}: {m.group(0)}"
    for rx, why in HISTORY:
        m = rx.search(line)
        if m:
            yield f"{why}: {m.group(0)}"
    # Localized inputs exercise skill selection. Keep the privacy checks above.
    if localized_prompt:
        return
    stripped = line
    for w in sorted(ALLOWED_WORDS, key=len, reverse=True):
        stripped = re.sub(re.escape(w), "", stripped, flags=re.I)
    odd = sorted({ch for ch in NON_ASCII_WORD.findall(stripped) if ch not in SYMBOLS})
    if odd:
        yield "non-English letters: " + "".join(odd)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    root = Path(ap.parse_args().root).resolve()
    me = Path(__file__).resolve()
    findings = []
    for p in text_files(root):
        rel = p.relative_to(root).as_posix()
        if p.name == ".env.example":
            for number, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
                if line.strip() and not line.lstrip().startswith("#") and not re.fullmatch(
                        r"[A-Z][A-Z0-9_]*=", line.strip()):
                    findings.append(f"{rel}:{number}: use empty environment placeholders only")
            continue
        if re.match(r"^\.env(?:\.|$)", p.name, re.I):
            continue  # Never read private credentials during local checks.
        if BAD_FILES.search(rel):
            findings.append(f"{rel}: temporary or archive file")
            continue
        if p.stat().st_size > MAX_BYTES:
            findings.append(f"{rel}: larger than {MAX_BYTES // 1024} KB")
        if p.suffix.lower() not in TEXT_SUFFIXES or p == me:
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            findings.append(f"{rel}: not UTF-8 text")
            continue
        for k, line in enumerate(lines, 1):
            localized = rel == "skills/icon-creator/evals/evals.json" and line.lstrip().startswith('"prompt":')
            for why in check_line(line, localized_prompt=localized):
                findings.append(f"{rel}:{k}: {why}")
    for f in findings:
        print(f)
    print(f"{len(findings)} finding(s)" if findings else "release check passed")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
