"""Configuration, immutable temperature bands and smooth RGB effects."""
import bisect
import copy
import json
import math
import os
import random
import re
import tempfile
from pathlib import Path

from i18n import LANGUAGES, UserError, tr

APP_DIR = Path(__file__).resolve().parent
VERSION = "1.0.0"

STARTUP_READY = b"READY\n"


def notify_ready(fd):
    """Tell the detached installer the window is ready, then release its pipe."""
    if fd is None:
        return
    try:
        os.write(fd, STARTUP_READY)
    except OSError:
        pass  # A closed installer must not prevent the application from running.
    finally:
        os.close(fd)


TEMPERATURE_BOUNDS = (30, 40, 50, 60, 70, 80, 90, 100)
DEFAULT_COLORS = ("#22C55E", "#FACC15", "#FBBF24", "#FB923C", "#F97316", "#F05252", "#EF4444", "#DC2626", "#991B1B")
DEFAULT_CONFIG = {
    "version": 1, "language": "en",
    "display": {"enabled": True, "port": "auto", "cpu_sensor": "auto",
                "pump_sensor": "auto", "fan_sensor": "auto", "interval": 2.0},
    "rgb": {"enabled": False, "interface": "auto", "mode": "static", "color": "#00CCFF",
            "interval": 1.0, "asus_channel": 0, "color_profile": "isengard", "brightness": 100.0, "colors": list(DEFAULT_COLORS)}}


def xdg_path(variable, fallback):
    value = os.environ.get(variable)
    return Path(value) if value and Path(value).is_absolute() else Path.home() / fallback


def config_path():
    return xdg_path("XDG_CONFIG_HOME", ".config") / "isencontrol/config.json"


def data_path():
    return xdg_path("XDG_DATA_HOME", ".local/share") / "isencontrol"


def atomic_write(path, text, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".isencontrol-", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def normalize_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        raise UserError("invalid_color")
    return "#" + value.lstrip("#").upper()


def validate_config(config):
    if not isinstance(config, dict) or set(config) != set(DEFAULT_CONFIG) or config.get("version") != 1:
        raise UserError("invalid_config")
    if config["language"] not in LANGUAGES:
        raise UserError("invalid_config")
    values, rgb = config["display"], config["rgb"]
    if set(values) != set(DEFAULT_CONFIG["display"]) or set(rgb) != set(DEFAULT_CONFIG["rgb"]):
        raise UserError("invalid_config")
    for key in ("port", "cpu_sensor", "pump_sensor", "fan_sensor"):
        if not isinstance(values[key], str):
            raise UserError("invalid_config")
    if not values["port"] or not values["cpu_sensor"]:
        raise UserError("invalid_config")
    interval = values["interval"]
    if type(interval) not in (int, float) or not math.isfinite(interval) or interval < 1:
        raise UserError("invalid_interval")
    if type(values["enabled"]) is not bool or type(rgb["enabled"]) is not bool:
        raise UserError("invalid_config")
    if not isinstance(rgb["interface"], str) or not rgb["interface"] or rgb["mode"] not in ("static", "random", "blink", "temperature"):
        raise UserError("invalid_config")
    normalize_color(rgb["color"])
    if rgb["color_profile"] not in ("isengard", "raw"):
        raise UserError("invalid_config")
    if type(rgb["brightness"]) not in (int, float) or not math.isfinite(rgb["brightness"]) or not 0 <= rgb["brightness"] <= 100:
        raise UserError("invalid_config")
    if type(rgb["interval"]) not in (int, float) or not math.isfinite(rgb["interval"]) or not 0.25 <= rgb["interval"] <= 60:
        raise UserError("invalid_effect_interval")
    if type(rgb["asus_channel"]) is not int or not 0 <= rgb["asus_channel"] <= 2:
        raise UserError("invalid_channel")
    if not isinstance(rgb["colors"], list) or len(rgb["colors"]) != 9:
        raise UserError("invalid_ranges")
    for color in rgb["colors"]:
        normalize_color(color)
    return config


def normalize_config(data):
    """Fill optional settings and validate the configuration schema.

    The schema marker is independent of the application release number.
    Compatible settings with marker 2 are also accepted without changing
    their selected sensors, connections, colors or brightness.
    """
    if not isinstance(data, dict) or set(data) - set(DEFAULT_CONFIG):
        raise UserError("invalid_config")
    marker = data.get("version", 1)
    if type(marker) is not int or marker not in (1, 2):
        raise UserError("invalid_config")
    result = copy.deepcopy(DEFAULT_CONFIG)
    for section in ("display", "rgb"):
        values = data.get(section, {})
        if not isinstance(values, dict) or set(values) - set(result[section]):
            raise UserError("invalid_config")
        result[section].update(values)
    if not result["display"]["cpu_sensor"]:
        result["display"]["cpu_sensor"] = "auto"
    result["language"] = data.get("language", "en")
    return validate_config(result)


def load_config(path=None):
    path = Path(path) if path else config_path()
    if not path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    return normalize_config(json.loads(path.read_text(encoding="utf-8")))


def save_config(config, path=None):
    validate_config(config)
    atomic_write(path or config_path(), json.dumps(config, indent=2, ensure_ascii=False) + "\n")


def temperature_band(temperature):
    if temperature is None or not math.isfinite(temperature):
        raise UserError("missing_temperature")
    return bisect.bisect_right(TEMPERATURE_BOUNDS, round(temperature * 10) / 10)


def effect_color(rgb, tick, temperature, rng=None):
    mode = rgb["mode"]
    if mode == "static":
        return normalize_color(rgb["color"])
    if mode == "blink":
        return normalize_color(rgb["color"]) if tick % 2 == 0 else "#000000"
    if mode == "random":
        import colorsys
        r, g, b = colorsys.hsv_to_rgb((rng or random).random(), 1, 1)
        return "#%02X%02X%02X" % (round(r*255), round(g*255), round(b*255))
    return normalize_color(rgb["colors"][temperature_band(temperature)])


def encode_led_color(color, profile="isengard", brightness=100.0):
    """Map logical sRGB to the pump's LED output; raw keeps all byte values.

    The pump preset is an approximate visual balance, not colorimetric
    calibration. Blue compensation was compared on the supported pump.
    """
    values = bytes.fromhex(normalize_color(color)[1:])
    if type(brightness) not in (int, float) or not math.isfinite(brightness) or not 0 <= brightness <= 100:
        raise UserError("invalid_config")
    factor = brightness/100
    if profile == "raw":
        return bytes(round(value*factor) for value in values)
    if profile != "isengard":
        raise UserError("invalid_config")
    linear = [value/255/12.92 if value/255 <= 0.04045 else ((value/255+0.055)/1.055)**2.4
              for value in values]
    # Fixed channel gains preserve the brightness differences between colors.
    # Normalizing each color to its brightest channel would erase those
    # differences and turn muted colors into unnecessarily bright ones.
    gains = (1/3, 1/3, 1.0)
    return bytes(round(255*value*gain*factor) for value,gain in zip(linear,gains))


def range_label(index, language=None):
    if index == 0:
        return tr("range_below", language)
    if index == 8:
        return tr("range_above", language)
    low = f"{TEMPERATURE_BOUNDS[index-1]:.1f}"
    high = f"{TEMPERATURE_BOUNDS[index]-0.1:.1f}"
    if language in ("pt_BR", "pt_PT", "de", "es", "fr", "it"):
        low, high = low.replace(".", ","), high.replace(".", ",")
    return tr("range_between", language, low=low, high=high)


class ColorTransition:
    """Gamma-aware interpolation. The initial color is never an implicit black."""
    def __init__(self):
        self.start = self.target = None
        self.started, self.duration = 0.0, 1.0

    def color(self, now):
        if self.target is None:
            return None
        if self.duration <= 0:
            return self.target
        progress = min(1.0, max(0.0, (now-self.started)/self.duration))
        progress = progress*progress*(3-2*progress)
        a, b = bytes.fromhex(self.start[1:]), bytes.fromhex(self.target[1:])
        values = [round(255*((x/255)**2.2*(1-progress)+(y/255)**2.2*progress)**(1/2.2)) for x, y in zip(a, b)]
        return "#%02X%02X%02X" % tuple(values)

    def request(self, target, now, duration=1.0):
        target = normalize_color(target)
        if target == self.target:
            return
        current = self.color(now)
        self.start = current or target
        self.target, self.started = target, now
        self.duration = duration if current else 0.0


def desktop_quote(value):
    value = str(value)
    if any(char in value for char in "\n\r\0"):
        raise ValueError("Caminho inválido para um atalho desktop.")
    escaped = "".join("\\"+char if char in '\\"$`' else char for char in value)
    return '"' + escaped.replace("\\", "\\\\").replace("%", "%%") + '"'


def desktop_entry(python, script, icon, arguments=()):
    icon = str(icon).replace("\\", "\\\\")
    if "\n" in icon or "\r" in icon:
        raise ValueError("Caminho de ícone inválido.")
    return ("[Desktop Entry]\nType=Application\nVersion=1.0\nName=IsenControl\n"
            "Comment=Isengard display, sensors and lighting on Linux\n"
            f"Exec={desktop_quote(python)} {desktop_quote(script)}" + (" " + " ".join(desktop_quote(arg) for arg in arguments) if arguments else "") + f"\nIcon={icon}\n"
            "Terminal=false\nCategories=Utility;System;\nStartupNotify=false\n")


def autostart_path():
    return xdg_path("XDG_CONFIG_HOME", ".config") / "autostart/isencontrol.desktop"


def set_autostart(enabled, python, script, icon):
    path = autostart_path()
    if enabled:
        atomic_write(path, desktop_entry(python, script, icon, ("--start-hidden",)), 0o644)
    else:
        path.unlink(missing_ok=True)
