"""Vector-only artwork selection for Tahoe and Sequoia."""
from functools import lru_cache
from pathlib import Path
import base64
import re
import xml.etree.ElementTree as ET

import styles_captiva as project

EXTRA = {"Chrome": "logo:chrome", "Steam": "logo:steam", "Telegram": "logo:telegram",
         "GitHubDesktop": "logo:github-icon", "NvidiaApp": "logo:nvidia"}
# These are complete illustrations, not third-party marks. Draw them at each size.
OBJECTS = set(("Settings Explorer ControlPanel Terminal Calculator Store Mail Photos TaskManager Calendar "
               "Notes Notepad Clock Weather MusicPlayer VideoPlayer Desktop ThisPC Camera Contacts SnippingTool "
               "RecycleBinEmpty RecycleBinFull Network Passwords TaskScheduler ResourceMonitor EventViewer "
               "DiskCleanup RegistryEditor RemoteDesktop Paint PowerShell CommandPrompt Services Browser "
               "VoiceRecorder DriveStorage DriveExternal DriveSSD DriveUSB HyperV ToDo MsiCenter").split())
MONO = set(("Raycast Cubase EpicGames Rockstar PSRemotePlay VLC Xbox Factory CanalPlus WisprFlow "
            "TextExpander GeForceNow WindowsSecurity Clipchamp GameBar PhoneLink WindowsSandbox").split())
INK = {"Raycast": "#ff4547", "Cubase": "#d70935", "Rockstar": "#171317",
       "GeForceNow": "#94ee28", "EpicGames": "#ffffff", "Xbox": "#ffffff"}


def vector_only(content):
    # Reject raster-backed SVGs as well as references to files or remote pictures.
    if re.search(r'data:image/(?!svg)|[.](?:png|jpe?g|webp|gif)\b|(?:https?:|file:)//[^\s]+[.]svg', content, re.I):
        return False
    if re.search(r'@import|url\(\s*["\']?(?!#)[^#\s"\']',content,re.I):
        return False
    try:
        tree = ET.fromstring(content)
    except ET.ParseError:
        return False
    for el in tree.iter():
        if el.tag.split("}")[-1].lower() in {"image", "script", "foreignobject", "feimage"}:
            return False
        for key, value in el.attrib.items():
            if key.split("}")[-1] == "href" and not value.startswith("#"):
                return False
    return True


@lru_cache(maxsize=256)
def _uri(path, modified):
    data = path.read_bytes()
    if not vector_only(data.decode("utf-8-sig", errors="replace")):
        return None
    return "data:image/svg+xml;base64," + base64.b64encode(data).decode("ascii")


def select(style, name, shape):
    """Style-specific vectors take priority, followed by shared project art."""
    if not (project.paths.root() / "_source/series.json").is_file():
        return None
    specific = project.art_spec(style)
    common = project.art_spec("captivacolor")
    ref = specific.get("art", {}).get(name)
    if not ref:
        if name in MONO or name in OBJECTS or shape == "file":
            return None
        ref = common.get("art", {}).get(name) or EXTRA.get(name)
    if not ref or ":" not in ref:
        return None
    kind, item = ref.split(":", 1)
    src = specific.get("art_sources", {}).get(kind) or common.get("art_sources", {}).get(kind)
    if not src:
        return None
    rel = src["file"].format(name=item, slug=item.lower().replace(" ", "_"))
    path = project.paths.root() / src["dir"] / rel
    if path.suffix.lower() != ".svg" or not path.is_file():
        return None
    uri = _uri(path, path.stat().st_mtime_ns)
    if uri:
        return ref, uri, src
    return None


def image(uri, size):
    return f'<image href="{uri}" x="{50-size/2}" y="{50-size/2}" width="{size}" height="{size}"/>'


def emblem(ns, d, n, color, size=72, x=50, y=50):
    """Fit the project drawing (including size overrides and cutouts) in a 100-unit tile."""
    raw = '<svg xmlns="http://www.w3.org/2000/svg">' + d["shape"] + d["details"] + '</svg>'
    if not vector_only(raw):
        raise ValueError(f"{d.get('icon')}: expected a vector emblem without embedded images")
    left, top, right, bottom = ns["pixel_box"](d)
    scale = size / max(1, right-left, bottom-top)
    defs, body = ns["paint_mono"](d, n, "-project", color)
    return (f'<g transform="translate({x} {y}) scale({scale}) translate({-(left+right)/2} {-(top+bottom)/2})">'
            f'<defs>{defs}</defs>{body}</g>')
