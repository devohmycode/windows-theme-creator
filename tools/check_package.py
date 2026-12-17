"""Verify the plugin catalogs and optionally compare isolated skills CLI installations."""
import argparse
import json
from pathlib import Path
import re
from check_skills import divergence


def verify(root, installs):
    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    plugin = read("plugin.json")
    name = plugin["name"]
    version = plugin["version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Expected a release version")
    codex = read(".codex-plugin/plugin.json")
    claude = read(".claude-plugin/plugin.json")
    for manifest in (codex, claude):
        for key in ("name", "version", "description", "author", "repository", "license"):
            require(manifest[key] == plugin[key], f"Inconsistent plugin field: {key}")
    require(codex["skills"] == "./skills/", "Check Codex skills directory")
    ui = plugin["extensions"]["com.openai"]["interface"]
    require(ui == codex["interface"], "Inconsistent Codex UI metadata")
    for key in ("composerIcon", "logo"):
        require((root / ui[key]).is_file(), f"Missing plugin image: {key}")

    catalogs = [read(".agents/plugins/marketplace.json"), read(".claude-plugin/marketplace.json")]
    require(catalogs[0]["name"] == catalogs[1]["name"], "Inconsistent marketplace names")
    for catalog, source in zip(catalogs, ({"source": "local", "path": "./"}, "./")):
        entry, = catalog["plugins"]
        require(entry["name"] == name and entry["source"] == source, "Invalid plugin location")
    skills = {f.parent.name for f in (root / "skills").glob("*/SKILL.md")}
    require(bool(skills), "No skills found")
    for file in ("icon-wallpaper/.env.example", "icon-creator/evals/files/_source/series.json"):
        require((root / "skills" / file).is_file(), f"Missing package file: {file}")
    for path in installs:
        actual = {f.parent.name for f in path.glob("*/SKILL.md")}
        require(actual == skills, f"{path}: unexpected or missing skills: {actual ^ skills}")
        for folder in sorted(skills):
            differences = divergence(root / "skills" / folder, path / folder)
            require(not differences, "\n".join(differences))
    print(f"{name} {version}: {len(skills)} skills, {len(installs)} installations verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="append", type=Path, default=[])
    args = parser.parse_args()
    verify(Path(__file__).resolve().parents[1], args.installed)
