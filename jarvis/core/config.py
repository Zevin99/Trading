"""Registry loader for Jarvis.

Reads jarvis.config.json (next to jarvis.py) and resolves every path so the rest
of the code can use absolute paths regardless of the current working directory.
"""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the jarvis/ dir
CONFIG_PATH = os.path.join(HERE, "jarvis.config.json")


class Component:
    def __init__(self, name, spec, farm_root):
        self.name = name
        self.label = spec.get("label", name)
        self.kind = spec.get("kind", "feed")          # "feed" or "bot"
        self.cmd = list(spec.get("cmd", []))
        self.port = spec.get("port")
        self.health = spec.get("health")
        self._farm_root = farm_root
        self.cwd = os.path.join(farm_root, spec["cwd"]) if spec.get("cwd") else farm_root
        self.state_file = (
            os.path.join(farm_root, spec["state_file"]) if spec.get("state_file") else None
        )
        self.halt_file = (
            os.path.join(farm_root, spec["halt_file"]) if spec.get("halt_file") else None
        )

    def as_dict(self):
        return {
            "name": self.name,
            "label": self.label,
            "kind": self.kind,
            "port": self.port,
            "health": self.health,
        }


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.settings = raw.get("settings", {})
        self.host = self.settings.get("host", "127.0.0.1")
        self.jarvis_port = int(self.settings.get("jarvis_port", 8788))
        self.model = self.settings.get("model", "claude-opus-5-5")
        # farm_root is relative to the config file's directory
        fr = self.settings.get("farm_root", "..")
        self.farm_root = os.path.abspath(os.path.join(os.path.dirname(path), fr))
        self.components = {
            name: Component(name, spec, self.farm_root)
            for name, spec in raw.get("components", {}).items()
        }
        self.groups = raw.get("groups", {})
        # run/ holds pidfiles + logs
        self.run_dir = os.path.join(os.path.dirname(path), "run")
        os.makedirs(self.run_dir, exist_ok=True)

    def resolve(self, target):
        """A target name is a single component, a group, or 'all' -> list of component names."""
        if target in self.groups:
            return list(self.groups[target])
        if target in self.components:
            return [target]
        if target == "all":
            return list(self.components.keys())
        raise KeyError(target)

    def component(self, name):
        return self.components[name]


_CACHE = {}


def load(path=CONFIG_PATH):
    if path not in _CACHE:
        _CACHE[path] = Config(path)
    return _CACHE[path]
