from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory


WHITE_KEYS = {
    "C": (0, "#D72F3C"),
    "D": (2, "#E77419"),
    "E": (4, "#E6AE00"),
    "F": (5, "#239540"),
    "G": (7, "#2DA7CF"),
    "A": (9, "#2754C5"),
    "H": (11, "#8547AE"),
}


@dataclass(frozen=True)
class NotationSettings:
    colors: dict[str, str] = field(default_factory=lambda: {name: color for name, (_, color) in WHITE_KEYS.items()})
    mark_middle_c: bool = True

    def palette(self):
        return {
            pitch: tuple(bytes.fromhex(self.colors[name][1:]))
            for name, (pitch, _) in WHITE_KEYS.items()
        }


def settings_path():
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "BunteKlaviernoten" / "settings.json"


def load_settings(path):
    defaults = NotationSettings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(data, dict):
        return defaults

    colors = defaults.colors.copy()
    saved_colors = data.get("colors")
    if isinstance(saved_colors, dict):
        for name in colors:
            color = saved_colors.get(name)
            if isinstance(color, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                colors[name] = color.upper()
    mark_middle_c = data.get("mark_middle_c")
    return NotationSettings(colors, mark_middle_c if isinstance(mark_middle_c, bool) else defaults.mark_middle_c)


def save_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"colors": settings.colors, "mark_middle_c": settings.mark_middle_c}
    with TemporaryDirectory(prefix="settings-", dir=path.parent) as directory:
        pending = Path(directory) / path.name
        pending.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        pending.replace(path)
