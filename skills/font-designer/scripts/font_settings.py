"""Lossless targeted JSONC edits and guarded, byte-exact rollback."""
import json
import os
from pathlib import Path
import re
import tempfile
from font_catalog import digest

TOKEN = re.compile(r'\s+|//[^\r\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[{}\[\],:]|true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?', re.S)


class Document:
    def __init__(self, text):
        self.text = text
        self.spans = {}
        self.pos = 0
        self.data = self.value(())
        if self.token() or not isinstance(self.data, dict):
            raise ValueError("Expected one settings object")

    def token(self, consume=False):
        while self.pos < len(self.text):
            match = TOKEN.match(self.text, self.pos)
            if not match:
                raise ValueError("Invalid JSONC token")
            token = match[0]
            skip = token.isspace() or token.startswith("/")
            if skip or consume:
                self.pos = match.end()
            if not skip:
                return token
        return ""

    def value(self, path):
        if len(path) > 100:
            raise ValueError("Settings nested too deeply")
        self.token()
        start = self.pos
        token = self.token(True)
        if token in ("{", "["):
            obj = token == "{"
            data, end = ({}, "}") if obj else ([], "]")
            while self.token() != end:
                if obj:
                    name = json.loads(self.token(True))
                    if not isinstance(name, str) or name in data or self.token(True) != ":":
                        raise ValueError("Invalid or duplicate settings key")
                    data[name] = self.value(path+(name,))
                else:
                    data.append(self.value(path+(len(data),)))
                if self.token() == end:
                    break
                if self.token(True) != ",":
                    raise ValueError("Expected comma")
            self.token(True)
        else:
            data = json.loads(token)
        self.spans[path] = start, self.pos
        return data

    def assign(self, path, value):
        node = self.data
        for index, key in enumerate(path):
            if isinstance(node, dict) and key not in node:
                for part in reversed(path[index:]):
                    value = {part: value}
                at = self.spans[path[:index]][0]+1
                fragment = json.dumps(value, ensure_ascii=False)[1:-1]
                return self.text[:at]+fragment+(", " if node else "")+self.text[at:]
            if not isinstance(node, (dict, list)):
                raise ValueError("Cannot edit a non-object setting")
            node = node[key]
        if not isinstance(node, str):
            raise ValueError("Unexpected font setting type")
        start, end = self.spans[path]
        return self.text[:start]+json.dumps(value, ensure_ascii=False)+self.text[end:]


def candidate(raw, app, family, profile):
    text = raw.decode("utf-8-sig")
    doc = Document(text)
    if app == "terminal":
        entries = doc.data["profiles"]["list"]
        matches = [i for i, p in enumerate(entries) if profile and profile in (p.get("name"), p.get("guid"))]
        if len(matches) != 1:
            raise ValueError("Specify a unique terminal profile name or GUID")
        path = ("profiles", "list", matches[0], "font", "face")
    else:
        if profile or app not in ("vscode-editor", "vscode-terminal"):
            raise ValueError("Select an editor or terminal target")
        path = ("editor.fontFamily" if app == "vscode-editor" else "terminal.integrated.fontFamily",)
        family = json.dumps(family, ensure_ascii=False)+", monospace"
    result = doc.assign(path, family)
    Document(result)
    return (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"")+result.encode()


def regular(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected a regular, unlinked file")
    return path.read_bytes()


def replace(path, before, after):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(after)
    try:
        if regular(path) != before:
            raise ValueError("Concurrent settings edit")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def change(path, backup, write, app=None, family=None, profile=None):
    if path.name.lower() != "settings.json":
        raise ValueError("Select the target application's settings.json")
    before = regular(path)
    if backup.is_symlink():
        raise ValueError("Use a private backup folder")
    identity = str(path.resolve())
    if app:
        after = candidate(before, app, family, profile)
        if before == after:
            return "Font setting already active"
        if backup.exists():
            raise ValueError("Select a new backup folder")
        description = f"{app} {profile or ''} -> {family}"
        if write:
            backup.mkdir(parents=True)
            (backup/"original.bin").write_bytes(before)
            record = dict(target=identity, before=digest(before), after=digest(after), app=app)
            (backup/"restore.json").write_text(json.dumps(record), encoding="utf-8")
    else:
        record = json.loads(regular(backup/"restore.json"))
        after = regular(backup/"original.bin")
        if (record["target"] != identity or record["after"] != digest(before)
                or record["before"] != digest(after)):
            raise ValueError("Target, settings or backup changed. Review manually.")
        description = "Restore original settings"
    if write:
        replace(path, before, after)
    return f"{'Applied' if write else 'Preview only'} | {description} | {identity} | {backup}"
