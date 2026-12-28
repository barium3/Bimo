"""Asset manifests and integrity checks. No network, torch, or data at import."""
import hashlib
import json
import os
from pathlib import Path
from .errors import ResourceError

FAMILY = "bimo-1"
FILES = {
    "base": ("base.safetensors", "vocabulary.json", "config.json"),
    "style": ("default.json",),
    "symbols": ("ids.json", "strokes.json"),
    "structure": ("planner.safetensors",),
    "extended": ("ids.json",),
}
REQUIRES = {
    "base": (), "style": (), "symbols": (), "structure": ("base", "symbols"),
    "extended": ("symbols",),
}


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise ResourceError(f"Cannot read {path.name}: {exc}") from exc


class Resources:
    """Verify only requested packs. Paths and checksums belong to one installation."""

    def __init__(self, root=None):
        root = root or os.environ.get("BIMO_HOME")
        if not root:
            raise ResourceError("Specify an asset directory or set BIMO_HOME.")
        self.root = Path(root).expanduser().resolve()
        self._checked = {}

    def available(self, name):
        return (self.root / name / "manifest.json").is_file()

    def revision(self, name):
        """The verified manifest hash, including the pack's dependency hashes."""
        self.require(name)
        return self._checked[name]

    def require(self, name):
        if name not in FILES:
            raise ResourceError(f"Unknown Bimo pack: {name}")
        folder = self.root / name
        if name in self._checked:
            return folder
        if not self.available(name):
            raise ResourceError(f"缺少资源包 {name}。请检查 BIMO_HOME 或 --assets。")
        path = folder / "manifest.json"
        manifest = read_json(path)
        if (not isinstance(manifest, dict) or manifest.get("schema") != 1
                or manifest.get("family") != FAMILY or manifest.get("pack") != name
                or not isinstance(manifest.get("files"), dict)
                or set(manifest["files"]) != set(FILES[name])):
            raise ResourceError(f"Invalid manifest for {name}")
        for dep in REQUIRES[name]:
            self.require(dep)
        if manifest.get("requires") != {k: self._checked[k] for k in REQUIRES[name]}:
            raise ResourceError(f"Incompatible dependencies for {name}")
        for key in FILES[name]:
            target = folder / key
            if not target.is_file() or digest(target) != manifest["files"][key]:
                raise ResourceError(f"Missing or damaged resource: {name}/{key}")
        self._checked[name] = digest(path)
        return folder

    def verify(self):
        """Recheck every installed pack, including optional packs if present."""
        self._checked.clear()
        for name in FILES:
            if (self.root / name).exists():
                self.require(name)
        if not self._checked:
            raise ResourceError("No Bimo packs found.")
        return dict(self._checked)
