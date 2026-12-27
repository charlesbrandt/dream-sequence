"""YAML loading with a precise error when PyYAML is absent.

Every machine in the workspace needs PyYAML. Rather than shipping a subset
parser that can silently misread a config, we fail loudly and say how to fix it.
"""

from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - environment-dependent
    yaml = None

_HINT = (
    "PyYAML is required by the dreams toolkit but is not importable.\n"
    "Install it with:  python3 -m pip install --user pyyaml"
)


def load(path: Path) -> dict:
    """Load a YAML mapping from *path*. Returns {} for an empty file."""
    if yaml is None:
        raise RuntimeError(_HINT)
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping, got {type(data).__name__}")
    return data


def scalar_text(path: Path, *keys: str) -> str | None:
    """The scalar at *keys* exactly as written, before YAML types it.

    YAML reads an unquoted ``0423163`` as an octal number, which destroys a
    commit id. None when the path does not lead to a scalar.
    """
    if yaml is None:
        raise RuntimeError(_HINT)
    node = yaml.compose(path.read_text(encoding="utf-8"), Loader=yaml.SafeLoader)
    for key in keys:
        if not isinstance(node, yaml.MappingNode):
            return None
        node = next((v for k, v in node.value if k.value == key), None)
    if not isinstance(node, yaml.ScalarNode) or node.tag == "tag:yaml.org,2002:null":
        return None
    return node.value


def dump(path: Path, data: dict) -> None:
    if yaml is None:
        raise RuntimeError(_HINT)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
