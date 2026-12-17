"""Read local font tables, search public metadata and fetch selected OFL specimens."""
from pathlib import Path
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from fontTools.ttLib import TTFont, TTCollection, TTLibError

FRENCH = set(map(ord, "\xc0\xc2\xc6\xc7\xc9\xc8\xca\xcb\xce\xcf\xd4\u0152\xd9\xdb\xdc\u0178"
                      "\xe0\xe2\xe6\xe7\xe9\xe8\xea\xeb\xee\xef\xf4\u0153\xf9\xfb\xfc\xff"))
PROMPT = set(map(ord, "\uf17a\uf07c\uf0ad\uf017\ue0b0\ue0b2\u2713\u256d\u256e\u2570\u2500"))
KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
TYPES = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}
META = "https://fonts.google.com/metadata/fonts"
RAW = "https://raw.githubusercontent.com/google/fonts/main/ofl/"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def installed_paths():
    if os.name != "nt":
        raise ValueError("Use --directory for a local font folder outside Windows")
    import winreg
    for hive, base in [(winreg.HKEY_CURRENT_USER, Path(os.environ["LOCALAPPDATA"])/"Microsoft/Windows/Fonts"),
                       (winreg.HKEY_LOCAL_MACHINE, Path(os.environ["WINDIR"])/"Fonts")]:
        try:
            with winreg.OpenKey(hive, KEY) as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    _, value, kind = winreg.EnumValue(key, i)
                    if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                        yield base / os.path.expandvars(value)
        except FileNotFoundError:
            continue


def describe(font, source):
    names = font["name"]
    family = names.getBestFamilyName()
    if not family or not family.isprintable():
        raise ValueError("Missing or invalid font family")
    cmap = font.getBestCmap() or {}
    sample = "Wi0 1._@"
    mono = all(ord(c) in cmap for c in sample) and len({
        font["hmtx"][cmap[ord(c)]][0] for c in sample}) == 1
    os2 = font.get("OS/2")
    panose = getattr(os2, "panose", None)
    serif = getattr(panose, "bSerifStyle", 0) if getattr(panose, "bFamilyType", 0) == 2 else 0
    if "nerd font propo" in family.lower():
        mono = False
    category = "monospace" if mono else "serif" if 2 <= serif <= 10 else "sans" if 11 <= serif <= 15 else "other"
    return dict(family=family, face=names.getDebugName(4) or family,
                weight=getattr(os2, "usWeightClass", 400),
                italic=bool(getattr(os2, "fsSelection", 0) & 1),
                category=category, french=FRENCH.issubset(cmap),
                prompt=PROMPT.issubset(cmap), source=source,
                license=names.getDebugName(14) or "Check vendor terms")


def inspect_file(path, source):
    collection = path.suffix.lower() in (".ttc", ".otc")
    with (TTCollection(path, lazy=True) if collection else TTFont(path, lazy=True)) as handle:
        return [describe(font, source) for font in (handle.fonts if collection else [handle])]


def local(directory=None):
    if directory and not directory.is_dir():
        raise ValueError("Choose an existing font directory")
    paths = directory.rglob("*") if directory else installed_paths()
    result, skipped = {}, 0
    for path in sorted(set(paths)):
        if path.suffix.lower() not in TYPES or not path.is_file():
            continue
        try:
            for info in inspect_file(path, "folder" if directory else "installed"):
                name = info["family"].casefold()
                rank = (info["italic"], abs(info["weight"] - 400))
                if name not in result or rank < result[name][0]:
                    result[name] = (rank, info)
        except (OSError, ValueError, TTLibError, KeyError, ImportError, AssertionError, IndexError):
            skipped += 1
    return sorted((entry for _, entry in result.values()), key=lambda e:e["family"].casefold()), skipped


def fetch(url, limit=12_000_000):
    request = urllib.request.Request(url, headers={"User-Agent": "FontDesigner/1.0"})
    with urllib.request.urlopen(request, timeout=18) as response:
        if urllib.parse.urlsplit(response.url).hostname != urllib.parse.urlsplit(url).hostname:
            raise ValueError("Unexpected provider redirect")
        data = response.read(limit+1)
    if not data or len(data) > limit:
        raise ValueError("Invalid resource size")
    return data


def google():
    data = json.loads(fetch(META).decode("utf-8").removeprefix(")]}'"))
    for item in data["familyMetadataList"]:
        name = item["family"]
        yield dict(family=name, category=item["category"].lower().replace("sans serif", "sans"),
                   source="google", subsets=item.get("subsets", []), weights=list(item.get("fonts", {})),
                   url="https://fonts.google.com/specimen/" + urllib.parse.quote_plus(name))


def nerd():
    data = json.loads(fetch("https://api.github.com/repos/ryanoasis/nerd-fonts/releases/latest"))
    for asset in data["assets"]:
        if asset["name"].endswith(".zip") and not asset["name"].startswith("FontPatcher"):
            yield dict(family=asset["name"][:-4], category="collection", source="nerd",
                       url="https://www.nerdfonts.com/font-downloads", version=data["tag_name"])


def specimen(name, root):
    slug = re.sub("[^a-z0-9]", "", name.lower())
    if not slug or len(slug) > 80:
        raise ValueError("Invalid family")
    url = RAW + slug + "/"
    meta = fetch(url+"METADATA.pb", 500_000).decode()
    if not re.search(r'^license: "OFL"$', meta, re.M):
        raise ValueError("Only verified Google Fonts OFL specimens are supported")
    filenames = re.findall(r'^\s*filename: "([a-zA-Z0-9_,.\[\]-]+\.ttf)"', meta, re.M)
    upright = [f for f in filenames if "italic" not in f.lower()]
    if not upright:
        raise ValueError("No supported upright TTF found")
    filename = min(upright, key=lambda x: ("Regular" not in x, "[" not in x, len(x)))
    license_file = fetch(url+"OFL.txt", 150_000)
    if b"SIL OPEN FONT LICENSE" not in license_file.upper():
        raise ValueError("License text unavailable")
    source = url+urllib.parse.quote(filename)
    data = fetch(source)
    folder = root/"Fonts"/slug
    folder.mkdir(parents=True)
    file = folder/"regular.ttf"
    file.write_bytes(data)
    info = inspect_file(file, "google")[0]
    if info["family"].casefold() != name.casefold() or info["italic"]:
        raise ValueError("Downloaded family or style mismatch")
    (folder/"OFL.txt").write_bytes(license_file)
    info.update(file=file.relative_to(root).as_posix(), sha256=digest(data),
                license="SIL OFL 1.1", licenseHash=digest(license_file), url=source)
    return info
