"""Direct ASUS HID control, derived from the validated standalone utility.

No RGB SDK, server, subprocess command or network connection is required.
Competing OpenRGB processes belonging to this user are briefly paused during
transactions and always resumed in finally, as in the reference utility.
"""
import contextlib
import fcntl
import os
import re
import select
import signal
import time
from pathlib import Path

from i18n import UserError
from isencontrol_core import encode_led_color

ASUS_BOARD = "ProArt X870E-CREATOR WIFI"
ASUS_FIRMWARE = "AULA3-AR32-0309"
HID_ROOT = Path("/sys/class/hidraw")
BOARD_FILE = Path("/sys/class/dmi/id/board_name")
LEDS = 120


def is_compatible_interface(path):
    node = Path(path).resolve().name
    if not re.fullmatch(r"hidraw\d+", node):
        return False
    try:
        info = (HID_ROOT/node/"device/uevent").read_text()
    except OSError:
        return False
    return "HID_ID=0003:00000B05:000019AF" in info and "AURA LED Controller" in info


def available_interfaces():
    return [str(Path("/dev")/item.name) for item in sorted(HID_ROOT.glob("hidraw*"))
            if is_compatible_interface(Path("/dev")/item.name)]


def find_asus(interface="auto"):
    if BOARD_FILE.read_text().strip() != ASUS_BOARD:
        raise UserError("unsupported_board")
    if interface == "auto":
        matches = available_interfaces()
        if len(matches) != 1:
            raise UserError("rgb_interface_missing")
        return Path(matches[0])
    path = Path(interface)
    if not path.is_absolute() or not is_compatible_interface(path):
        raise UserError("wrong_interface")
    return path


def process_start(proc):
    text = (proc/"stat").read_text()
    return text[text.rfind(")")+2:].split()[19]


@contextlib.contextmanager
def coordinate_writers():
    paused = []
    try:
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                name = (proc/"comm").read_text().strip().casefold()
            except OSError:
                continue
            if name != "openrgb":
                continue
            try:
                if proc.stat().st_uid != os.getuid():
                    raise UserError("other_user_rgb")
                state = re.search(r"^State:\s+(\S)", (proc/"status").read_text(), re.M)
                if state and state.group(1) not in ("T", "t"):
                    started = process_start(proc)
                    os.kill(int(proc.name), signal.SIGSTOP)
                    paused.append((int(proc.name), started))
            except (FileNotFoundError, ProcessLookupError):
                continue
        yield
    finally:
        for pid, started in paused:
            try:
                if process_start(Path("/proc")/str(pid)) == started:
                    os.kill(pid, signal.SIGCONT)
            except (FileNotFoundError, ProcessLookupError):
                pass


class AsusBackend:
    def __init__(self, options=None):
        options = options or {}
        self.channel = options.get("asus_channel", 0)
        self.interface = options.get("interface", "auto")
        self.configure_output(options)
        self.fd = self.lockfd = None
        self.device = None
        if type(self.channel) is not int or not 0 <= self.channel <= 2:
            raise UserError("invalid_channel")

    def connect(self):
        self.device = find_asus(self.interface)
        flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
        self.lockfd = os.open(f"/tmp/asus-pump-{os.getuid()}.lock", flags, 0o600)
        try:
            try:
                fcntl.flock(self.lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise UserError("busy_device") from error
            self.fd = os.open(self.device, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
            response = self.query(self.fd, 0x82, 0x02)
            firmware = response[2:18].rstrip(b"\0").decode("ascii")
            if firmware != ASUS_FIRMWARE:
                raise UserError("wrong_firmware")
            response = self.query(self.fd, 0xB0, 0x30)
            if len(response) < 64 or response[6] != 3 or response[31] != 0:
                raise UserError("rgb_table")
            # Initialize ARGB streaming explicitly before selecting Direct.
            # The controller's existing mode is not assumed.
            self.send(self.fd, 0x52, bytes([0x53, 0, 1]))
            self.send(self.fd, 0x35, bytes([self.channel, 0, 0, 255]))
        except Exception:
            self.close()
            raise

    def set_color(self, color):
        rgb = encode_led_color(color, self.color_profile, self.brightness)
        try:
            with coordinate_writers():
                if self.fd is None:
                    self.connect()
                # No mode reset or black frame between colors.
                for start in range(0, LEDS, 20):
                    count = min(20, LEDS-start)
                    channel = self.channel | (0x80 if start+count == LEDS else 0)
                    self.send(self.fd, 0x40, bytes([channel, start, count])+rgb*count)
        except Exception:
            self.close()
            raise

    def configure_output(self, options):
        self.color_profile = options.get("color_profile", "isengard")
        self.brightness = options.get("brightness", 100.0)

    @staticmethod
    def send(fd, command, tail=b""):
        if command not in (0x82, 0xB0, 0x35, 0x40, 0x52):
            raise ValueError("Unsupported HID command")
        if command == 0x52 and bytes(tail) != bytes([0x53, 0, 1]):
            raise ValueError("Only the documented Gen1 initialization is supported")
        packet = bytes([0xEC, command])+bytes(tail)
        if len(packet) > 65:
            raise ValueError("HID packet too large")
        if os.write(fd, packet.ljust(65, b"\0")) != 65:
            raise UserError("short_write")

    @staticmethod
    def receive(fd, timeout):
        if not select.select([fd], [], [], timeout)[0]:
            return b""
        try:
            return os.read(fd, 65)
        except BlockingIOError:
            return b""

    @classmethod
    def query(cls, fd, command, reply):
        for _ in range(10):
            if not cls.receive(fd, 0.02):
                break
        cls.send(fd, command)
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            data = cls.receive(fd, 0.25)
            if data[:2] == bytes([0xEC, reply]):
                return data
        raise UserError("rgb_timeout")

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self.lockfd is not None:
            os.close(self.lockfd)
            self.lockfd = None
