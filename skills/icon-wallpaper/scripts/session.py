"""Plan a wallpaper batch and track host tool calls. No network access."""
import argparse
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from wallpaper import SIDES, dimensions


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(folder, state):
    with tempfile.NamedTemporaryFile("w", dir=folder, delete=False, encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(f.name, folder / "session.json")


def amount(value):
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Invalid cost or cap.") from None
    if not n.is_finite() or n < 0:
        raise ValueError("Use a nonnegative finite cost or cap.")
    return n


def positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Counts must be positive integers.")
    return value


def label(obj, key):
    value = obj[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing text for {key}.")
    return value.strip()


def plan(brief):
    mode = brief["mode"]
    if mode not in ("express", "guided", "comparative"):
        raise ValueError("Unknown mode.")
    label(brief, "subject")
    prompt = label(brief, "prompt")
    dimensions(label(brief, "size"))
    if brief.setdefault("side", "left") not in SIDES:
        raise ValueError("Unknown shortcut placement.")
    routes = brief["routes"]
    if not isinstance(routes, list) or not routes:
        raise ValueError("Select at least one route.")
    strategy = brief.setdefault("strategy", "finals")
    if strategy not in ("finals", "drafts", "included", "capped"):
        raise ValueError("Unknown budget strategy.")
    if strategy == "capped" and not brief.get("caps"):
        raise ValueError("Set a spending cap per provider and unit.")
    total = positive(brief.get("total", max(2, len(routes)) if mode == "comparative" else 1))
    brief["total"] = total
    if total < len(routes) or (mode == "comparative" and total < 2):
        raise ValueError("Choose fewer routes or explicitly increase the total for comparison.")
    if len({(label(r, "provider").casefold(), label(r, "model").casefold())
            for r in routes}) != len(routes):
        raise ValueError("Combine duplicate provider/model entries.")
    counts = [total // len(routes) + (i < total % len(routes)) for i in range(len(routes))]
    if any("count" in r for r in routes):
        counts = [positive(r.get("count")) for r in routes]
        if sum(counts) != total:
            raise ValueError("Route counts must add up to the total.")
    variants = brief.get("prompts", [prompt] * total)
    if not isinstance(variants, list) or len(variants) != total:
        raise ValueError("Supply one prompt per output or omit prompts.")
    if brief.setdefault("vary", "same") == "same" and any(v != prompt for v in variants):
        raise ValueError("Identical comparisons require the common prompt.")
    jobs = []
    costs = defaultdict(Decimal)
    unknown = set()
    for r, count in zip(routes, counts):
        r["count"] = count
        label(r, "resolution")
        r["provider"], r["unit"] = label(r, "provider"), label(r, "unit")
        key = (r["provider"], r["unit"])
        if r.get("price") is None:
            unknown.add(key)
        else:
            costs[key] += count * amount(r["price"])
        if brief.get("strategy") == "included" and (
                key in unknown or amount(r["price"]) != 0 or r.get("included") is not True):
            raise ValueError("Only verified included routes are allowed.")
    for i in range(max(counts)):
        for index, count in enumerate(counts):
            if i < count:
                j = len(jobs)
                jobs.append(dict(id=f"{j+1:02}", route=index, prompt=variants[j],
                                 status="pending"))
                label(jobs[-1], "prompt")
    totals = []
    limits = {(c["provider"], c["unit"]): amount(c["limit"]) for c in brief.get("caps", [])}
    if len(limits) != len(brief.get("caps", [])):
        raise ValueError("Duplicate spending cap.")
    for provider, unit in sorted(set(costs) | unknown):
        key = (provider, unit)
        if limits and (key in unknown or (costs[key] and (
                key not in limits or costs[key] > limits[key]))):
            raise ValueError(f"Missing quote, missing cap or over budget for {provider} ({unit}).")
        totals.append(dict(provider=provider, unit=unit, known=str(costs[key]),
                           incomplete=key in unknown))
    return dict(version=1, session=uuid4().hex, brief=brief, jobs=jobs, totals=totals)


def token(state):
    payload = json.dumps([state["session"], state["brief"], state["totals"],
                          [(j["id"], j["route"], j["prompt"]) for j in state["jobs"]]],
                         sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def local_file(folder, value):
    path = (folder / value).resolve(strict=True)
    if not path.is_file() or not path.is_relative_to(folder.resolve()):
        raise ValueError("Use an image file inside this session.")
    return path


def check_remaining(state, job):
    """Block further submissions to a service that exceeded a quoted price."""
    brief = state["brief"]
    routes = brief["routes"]
    route = routes[job["route"]]
    key = route["provider"], route["unit"]
    for existing in state["jobs"]:
        r = routes[existing["route"]]
        if (r["provider"], r["unit"]) != key:
            continue
        if "cost" in existing and r.get("price") is not None and (
                amount(existing["cost"]) > amount(r["price"])):
            raise ValueError("Actual charge exceeded the quote. Review the remaining scope.")


def update(state, folder, args):
    action = args.action
    if action == "approve":
        if args.code != token(state):
            raise ValueError("The quote changed or belongs to a different session.")
        state["approved"] = args.code
        return
    job = next((j for j in state["jobs"] if j["id"] == args.id), None)
    if job is None:
        raise ValueError("Unknown job.")
    status = job["status"]
    if action == "start":
        if status != "pending" or state.get("approved") != token(state):
            raise ValueError("Start requires an approved scope and a pending job.")
        check_remaining(state, job)
        job["status"] = "started"
        return
    if status not in ("started", "uncertain"):
        raise ValueError("Only update an existing, unresolved submission.")
    if action == "job":
        if "job_id" in job and job["job_id"] != args.job_id:
            raise ValueError("Do not replace an existing provider job ID.")
        job["job_id"] = args.job_id
    elif action == "done":
        path = local_file(folder, args.image)
        rel = path.relative_to(folder.resolve()).as_posix()
        if any(j.get("image") == rel for j in state["jobs"]):
            raise ValueError("Each output needs its own file.")
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
            if image.size != dimensions(state["brief"]["size"]):
                raise ValueError("Prepare a clean copy at the requested display size first.")
        job.update(status="done", image=rel)
        if args.original_size:
            dimensions(args.original_size)
            job["original_size"] = args.original_size
    else:
        job["status"] = action
    if getattr(args, "cost", None) is not None:
        job["cost"] = str(amount(args.cost))


def selected(state, selection):
    ids = selection["favorites"]
    if selection["session"] != state["session"] or not isinstance(ids, list):
        raise ValueError("Selection belongs to another session or is malformed.")
    done = {j["id"]: j for j in state["jobs"] if j["status"] == "done"}
    if not ids or any(i not in done for i in ids):
        raise ValueError("Select completed outputs from this session.")
    return [done[i] for i in dict.fromkeys(ids)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "show", "approve", "start", "job", "done", "uncertain", "failed", "selection"):
        p = commands.add_parser(action)
        p.add_argument("folder", type=Path)
        if action in ("init", "selection"):
            p.add_argument("input", type=Path)
        elif action == "approve":
            p.add_argument("code")
        elif action != "show":
            p.add_argument("id")
            if action == "job":
                p.add_argument("job_id")
            if action == "done":
                p.add_argument("image", help="Path relative to the session folder")
                p.add_argument("--original-size")
            if action in ("done", "failed"):
                p.add_argument("--cost", help="Actual charge in the quoted unit")
    args = parser.parse_args()
    folder = args.folder
    try:
        if args.action == "init":
            state = plan(read(args.input))
            folder.mkdir(parents=True, exist_ok=False)
            write(folder, state)
        else:
            state = read(folder / "session.json")
            if args.action == "selection":
                print(json.dumps(selected(state, read(args.input)), indent=2))
                return
            if args.action != "show":
                update(state, folder, args)
                write(folder, state)
                return
        print(json.dumps(dict(**state, scope=token(state)), indent=2))
    except (ValueError, KeyError, TypeError, OSError, argparse.ArgumentTypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
