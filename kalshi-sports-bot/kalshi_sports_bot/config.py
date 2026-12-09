"""Config loader. Uses PyYAML when available, else a small built-in parser good for
config.yaml's shape (top-level scalars, one level of nested maps, and a list of maps).
"""
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(HERE, "config.yaml")


def _scalar(v):
    v = v.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    low = v.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def _mini_yaml(text):
    raw = []
    for line in text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        raw.append((indent, line.strip()))

    def parse(lines, i, indent):
        # list?
        if i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            items = []
            while i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
                body = lines[i][1][2:]
                sub = [(indent + 2, body)]
                i += 1
                while i < len(lines) and lines[i][0] > indent:
                    sub.append(lines[i]); i += 1
                val, _ = parse(sub, 0, indent + 2)
                items.append(val)
            return items, i
        # map
        node = {}
        while i < len(lines) and lines[i][0] == indent:
            key, _, rest = lines[i][1].partition(":")
            key = key.strip(); rest = rest.strip()
            if rest:
                node[key] = _scalar(rest); i += 1
            else:
                i += 1
                child_indent = lines[i][0] if i < len(lines) and lines[i][0] > indent else indent + 2
                val, i = parse(lines, i, child_indent)
                node[key] = val
        return node, i

    val, _ = parse(raw, 0, 0)
    return val


def load(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        import yaml  # optional
        return yaml.safe_load(text)
    except Exception:
        return _mini_yaml(text)


def enabled_sports(cfg):
    return [s for s in cfg.get("sports", []) if s.get("enabled")]


def env(cfg, dotted, default=None):
    """Read a nested config value by 'a.b.c'."""
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur
