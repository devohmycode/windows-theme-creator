"""Composable Eclat options for stained-glass panel layouts."""
from __future__ import annotations

import json
import math
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

PROFILES = {
    "vitrail": "irregular panes, polished lead and an amber sign",
    "artdeco": "gilded sunburst, corner jewels and amber glass",
    "lowpoly": "triangular glass facets with a pearl sign",
    "sapphire": "sapphire and ice glass with a cyan orbit",
    "tide": "a circular stained glass sunset and layered waves",
    "regalia": "a gilt shield with a diamond lattice",
    "lily": "Art Nouveau flowers, curving gold stems and amber glass",
    "borealis": "luminous glass ribbons, a silver rim and an ice sign",
    "metropolis": "stepped gilded towers and an amber sign",
    "rosette": "a cathedral rose window with a pearl sign",
    "plume": "overlapping peacock feathers, enamel eyes and gold wire",
}
STYLES = {base + "3d": base for base in PROFILES}
LACQUER = {"lily3d": .55, "borealis3d": .15, "metropolis3d": .72, "rosette3d": .24, "plume3d": .29}
DEFAULTS = dict(glass=1., reflections=1., joints=1.)
_OVERRIDES = ContextVar("eclat_overrides", default=None)


def resolve(style):
    """Apply the effect at the style boundary. Reapplying it is idempotent."""
    if style in STYLES:
        return style
    if style in PROFILES:
        return style + "3d"
    raise ValueError(f"Eclat cannot be applied to {style!r}. Supported layouts: {', '.join(PROFILES)}")


def validate(options):
    if not isinstance(options, dict):
        raise ValueError("Eclat settings must be an object")
    result = {}
    for key, v in options.items():
        if key not in DEFAULTS:
            raise ValueError(f"Unknown Eclat control: {key}")
        if type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 2:
            raise ValueError(f"Eclat {key} must be a number from 0 to 2")
        result[key] = float(v)
    return result


@contextmanager
def controls(**options):
    """Temporarily override material controls without editing series.json."""
    token = _OVERRIDES.set(validate(options))
    try:
        yield
    finally:
        _OVERRIDES.reset(token)


def project_settings(root):
    path = Path(root) / "_source/series.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    config = data.get("effects", {}).get("eclat", {})
    if not isinstance(config, dict):
        raise ValueError("effects.eclat must be an object")
    return config


def settings(style, config):
    """Defaults, global settings, selected panel and temporary options, in that order."""
    style = resolve(style)
    styles = config.get("styles", {})
    if not isinstance(styles, dict):
        raise ValueError("effects.eclat.styles must be an object")
    values = DEFAULTS.copy()
    if style in LACQUER:
        values.update(glass=1.04, reflections=.73, joints=.94)
    values.update(validate({k: v for k, v in config.items() if k != "styles"}))
    for key, overrides in styles.items():
        target = resolve(key)
        local = validate(overrides)
        if target == style:
            values.update(local)
    values.update(_OVERRIDES.get() or {})
    return values


def add_arguments(parser):
    import argparse

    class SingleEffect(argparse.Action):
        def __call__(self, parser, namespace, values, option_string=None):
            if getattr(namespace, self.dest, None) is not None:
                parser.error("Choose only one --effect per command")
            setattr(namespace, self.dest, values)

    parser.add_argument("--effect", choices=("eclat",), action=SingleEffect,
                        help="Apply one effect to a supported base style",
                        type=lambda s: s.casefold().replace("\u00e9", "e"))
    add_controls(parser)


def add_controls(parser):
    for option, description in (("glass", "transmission and surface texture"),
                                ("reflections", "reflected window intensity"),
                                ("joints", "joint width and metal filaments")):
        parser.add_argument("--" + option, "--eclat-" + option, type=float, metavar="FACTOR",
                            help=f"Eclat {description} (0 to 2, default 1)")


def arguments(args, parser):
    """Resolve the command before modifying the active series or writing a file."""
    overrides = {k: getattr(args, k) for k in DEFAULTS if getattr(args, k) is not None}
    if not (args.effect or overrides):
        return {}
    if getattr(args, "style_folders", None) or getattr(args, "try_file", None):
        parser.error("Use --style, --prototype or --compare with Eclat")
    if not (args.style or getattr(args, "prototype", None) or getattr(args, "compare", None)):
        parser.error("Name a layout with --style, --prototype or --compare")
    try:
        def target(key):
            if not args.effect and key not in STYLES:
                raise ValueError(f"Use --effect eclat to apply material options to {key}")
            return resolve(key)
        if args.style:
            args.style = target(args.style)
        for key in ("prototype", "compare"):
            names = getattr(args, key, None)
            if names is not None:
                if not names and not args.style:
                    raise ValueError("Name the base styles for Eclat")
                setattr(args, key, list(dict.fromkeys(target(s) for s in (names or [args.style]))))
        return validate(overrides)
    except ValueError as exc:
        parser.error(str(exc))
