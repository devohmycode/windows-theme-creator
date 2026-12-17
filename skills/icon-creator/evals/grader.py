#!/usr/bin/env python3
"""Deterministic checks of the .ico files the agent built, added to SkillEvaluator's default grading.

Contract: reads /tests/entry.json (the case) and the files under /workspace; writes
/logs/verifier/reward.json and /logs/verifier/reward.txt (0.0-1.0). Cases with no file to check
(inspection, negative) get no custom metric.
"""

from __future__ import annotations

import json
import os
import struct
from pathlib import Path

ENTRY_JSON = Path(os.environ.get("HARBOR_ENTRY_JSON", "/tests/entry.json"))
REWARD_JSON = Path(os.environ.get("HARBOR_REWARD_JSON", "/logs/verifier/reward.json"))
REWARD_TXT = Path(os.environ.get("HARBOR_REWARD_TXT", "/logs/verifier/reward.txt"))
WORKSPACE = Path(os.environ.get("ICON_EVAL_WORKSPACE", "/workspace"))

SIZES = {16, 20, 24, 32, 40, 48, 64, 96, 256}
FIXTURE_ICONS = {"Old.ico"}

# Case id -> (file the agent must build, shape expected in series.json).
BUILD_CASES = {
    "folder-games-implicit": ("Games.ico", None),
    "filetype-text-implicit": ("Text.ico", "file"),
    "drive-backups-implicit": ("Backups.ico", "drive"),
}


def ico_sizes(path: Path) -> set[int]:
    """Sizes listed in an .ico directory (a width byte of 0 means 256)."""
    data = path.read_bytes()
    if len(data) < 6:
        return set()
    _reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if kind != 1:
        return set()
    sizes = set()
    for index in range(count):
        offset = 6 + 16 * index
        if offset + 16 > len(data):
            break
        width = data[offset] or 256
        height = data[offset + 1] or 256
        if width == height:
            sizes.add(width)
    return sizes


def find_file(name: str) -> Path | None:
    """First file with this exact name under the workspace, skipping the skills folder."""
    for path in sorted(WORKSPACE.rglob(name)):
        if "skills" not in path.relative_to(WORKSPACE).parts:
            return path
    return None


def series_entry(stem: str) -> dict | None:
    for path in sorted(WORKSPACE.rglob("series.json")):
        try:
            icons = json.loads(path.read_text(encoding="utf-8")).get("icons", {})
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(icons, dict) and isinstance(icons.get(stem), dict):
            return icons[stem]
    return None


def grade(case_id: str) -> tuple[dict[str, float], dict[str, dict]]:
    name, shape = BUILD_CASES[case_id]
    stem = name.removesuffix(".ico")
    metrics: dict[str, float] = {}
    details: dict[str, dict] = {}

    path = find_file(name)
    metrics["ico_english_name"] = 1.0 if path else 0.0
    details["ico_english_name"] = {"score": metrics["ico_english_name"],
                                   "reason": f"found {path}" if path else f"no {name} under {WORKSPACE}"}

    # A wrongly named icon still gets its sizes checked: the name has its own metric.
    built = path or next((p for p in sorted(WORKSPACE.rglob("*.ico"))
                          if p.name not in FIXTURE_ICONS and "skills" not in p.relative_to(WORKSPACE).parts), None)
    sizes = ico_sizes(built) if built else set()
    present = len(SIZES & sizes)
    metrics["ico_sizes"] = present / len(SIZES)
    details["ico_sizes"] = {"score": metrics["ico_sizes"],
                            "reason": f"{built}: sizes {sorted(sizes)}; missing {sorted(SIZES - sizes)}"}

    entry = series_entry(stem)
    if shape is None:
        ok = entry is not None
        reason = "recorded in series.json" if ok else f"{stem} missing from series.json"
    else:
        ok = entry is not None and entry.get("shape") == shape
        reason = f"series entry {entry}" if entry is not None else f"{stem} missing from series.json"
    metrics["ico_series_entry"] = 1.0 if ok else 0.0
    details["ico_series_entry"] = {"score": metrics["ico_series_entry"], "reason": reason}
    return metrics, details


def main() -> None:
    entry = json.loads(ENTRY_JSON.read_text(encoding="utf-8")) if ENTRY_JSON.exists() else {}
    case_id = entry.get("id") or entry.get("entry_id") or ""
    if case_id in BUILD_CASES:
        metrics, details = grade(case_id)
        score = round(sum(metrics.values()) / len(metrics), 4)
    else:
        metrics, details = {}, {"ico_checks": {"score": None, "reason": "no file to check for this case"}}
        score = 1.0
    reward = {"overall": score, "custom_metrics": metrics, "details": details}
    REWARD_JSON.parent.mkdir(parents=True, exist_ok=True)
    REWARD_JSON.write_text(json.dumps(reward, indent=2), encoding="utf-8")
    REWARD_TXT.write_text(str(score), encoding="utf-8")


if __name__ == "__main__":
    main()
