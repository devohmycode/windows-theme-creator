#!/usr/bin/env python3
"""Checks every skill the way `npx skills add` and the agents read it.

    python tools/check_skills.py [--root <repo>]

For each skills/<name>/SKILL.md: a front matter with `name` equal to the folder name (lower case,
digits and hyphens, 64 characters at most) and a `description` of 1024 characters at most; every
script and reference the file names (`scripts/...`, `references/...`, `$S/...`, `$C/...`, `$W/...`)
exists. A script of a skill kept in another repository (icon-creator, cursor-creator,
wallpaper-creator each have their own) is checked only when that skill is found here or in
--with <skills folder>. Exit code 1 lists what is wrong.

The installed copy of each skill (<user>/.claude/skills/<name>, or the folder given with
--installed) must hold the same files as this repository: a skill edited in place and not brought
back here would be lost at the next install. Caches and private .env files are left out. Pass
--no-installed to skip that comparison.
"""
import argparse
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SCRIPT_VARS = {"S": "icon-creator", "C": "cursor-creator", "W": "wallpaper-creator"}
REF = re.compile(r"(?:\$(?P<var>[SCW])/(?P<script>[\w.-]+\.(?:py|ps1)))|(?<![\w/])(?P<rel>(?:scripts|references)/[\w./-]+\.(?:py|ps1|md|json))")


def front_matter(text: str) -> dict:
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return {}
    out, key = {}, None
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            key, value = kv.group(1), kv.group(2).strip()
            out[key] = "" if value in (">-", ">", "|", "|-") else value
        elif key and line.startswith((" ", "\t")):
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


def check(skill: Path, skills: Path, extra: list) -> list[str]:
    problems = []
    md = skill / "SKILL.md"
    text = md.read_text(encoding="utf-8")
    fm = front_matter(text)
    name, desc = fm.get("name", ""), fm.get("description", "")
    if name != skill.name:
        problems.append(f"{md}: name {name!r} differs from the folder name {skill.name!r}")
    if not NAME.match(name) or len(name) > 64:
        problems.append(f"{md}: name {name!r} must be lower case words joined by hyphens, 64 characters at most")
    if not desc:
        problems.append(f"{md}: no description")
    elif len(desc) > 1024:
        problems.append(f"{md}: description has {len(desc)} characters (1024 at most)")
    for m in REF.finditer(text):
        if m.group("var"):
            homes = [d / SCRIPT_VARS[m.group("var")] for d in [skills, *extra]]
            home = next((h for h in homes if h.is_dir()), None)
            if home is None:
                continue  # that skill lives in another repository
            target = home / "scripts" / m.group("script")
        else:
            target = skill / m.group("rel")
        if not target.exists():
            problems.append(f"{md}: names {m.group(0)}, which does not exist")
    return problems


IGNORED = {"__pycache__"}


def files_of(folder: Path) -> dict:
    return {f.relative_to(folder).as_posix(): f for f in folder.rglob("*")
            if f.is_file() and not IGNORED & set(f.parts) and f.suffix != ".pyc"
            and (f.name == ".env.example" or not re.match(r"^\.env(?:\.|$)", f.name, re.I))}


def same(f: Path) -> bytes:
    """The file's bytes, line ends made equal (a checkout may turn LF into CRLF)."""
    data = f.read_bytes()
    return data.replace(b"\r\n", b"\n") if b"\0" not in data[:4096] else data


def divergence(skill: Path, installed: Path) -> list[str]:
    """Files that differ between the repository's skill and its installed copy."""
    if not installed.is_dir():
        return []
    mine, theirs = files_of(skill), files_of(installed)
    out = []
    for rel in sorted(set(mine) | set(theirs)):
        if rel not in theirs:
            out.append(f"{installed}: {rel} is in the repository, not in the installed copy")
        elif rel not in mine:
            out.append(f"{installed}: {rel} is only in the installed copy (bring it back into {skill})")
        elif same(mine[rel]) != same(theirs[rel]):
            out.append(f"{installed}: {rel} differs from the repository's")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--with", dest="extra", action="append", default=[],
                    help="a folder of installed skills that holds the skills of the other repositories")
    ap.add_argument("--installed", help="the folder of installed skills (default: <user>/.claude/skills)")
    ap.add_argument("--no-installed", action="store_true", help="do not compare with the installed copies")
    a = ap.parse_args()
    skills = Path(a.root).resolve() / "skills"
    extra = [Path(p).resolve() for p in a.extra]
    found = sorted(p.parent for p in skills.glob("*/SKILL.md"))
    problems = [p for s in found for p in check(s, skills, extra)]
    if not a.no_installed:
        base = Path(a.installed).expanduser() if a.installed else Path.home() / ".claude" / "skills"
        problems += [p for s in found for p in divergence(s, base / s.name)]
    for p in problems:
        print(p)
    print(f"{len(found)} skill(s), {len(problems)} problem(s)")
    return 1 if problems or not found else 0


if __name__ == "__main__":
    sys.exit(main())
