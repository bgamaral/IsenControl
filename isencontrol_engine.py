"""Independent sensor/display and direct-HID RGB workers."""
import copy
import threading
import time

import isengard_smart as driver
from i18n import Message, UserError
from isencontrol_core import ColorTransition, effect_color, validate_config
from rgb_backends import AsusBackend


def sample_sensors(settings):
    result = {"temperature": None, "pump": None, "fan": None, "errors": []}
    for key, selector in (("temperature", settings.cpu_sensor), ("pump", settings.pump_sensor), ("fan", settings.fan_sensor)):
        if not selector:
            continue
        try:
            path = driver.resolve_sensor(selector, "temp") if key == "temperature" else driver.resolve_rpm_sensor(selector, key)
            value = int(path.read_text().strip())
            result[key] = value / 1000 if key == "temperature" else value
        except (OSError, ValueError):
            result["errors"].append(key)
    return result


def error_message(error, fallback="hardware_error"):
    if isinstance(error, UserError):
        return error.message
    if isinstance(error, PermissionError):
        return Message("permission_denied")
    return Message(fallback)


class Engine:
    def __init__(self, config, events, preview=False):
        self.events, self.preview = events, preview
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.config = copy.deepcopy(validate_config(config))
        self.thread = None
        self.sample = {"temperature": None, "pump": None, "fan": None}

    def apply(self, config):
        with self.lock:
            self.config = copy.deepcopy(validate_config(config))
        self.wake.set()

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True, name="IsenControl-workers")
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake.set()

    def run(self):
        workers = [threading.Thread(target=self.run_display, daemon=True), threading.Thread(target=self.run_rgb, daemon=True)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.events.put(("stopped", Message("paused")))

    def config_copy(self):
        with self.lock:
            return copy.deepcopy(self.config)

    def wait(self, seconds):
        self.wake.wait(max(0.01, min(0.1, seconds)))
        self.wake.clear()

    def run_display(self):
        display, signature = None, None
        next_sample = retry = keepalive = 0.0
        try:
            while not self.stop_event.is_set():
                config = self.config_copy()["display"]
                current = tuple(config.items())
                if current != signature:
                    if display:
                        display.close()
                    display, signature = None, current
                    settings = driver.Settings(**{key: value for key, value in config.items() if key != "enabled"})
                    next_sample, retry, keepalive = time.monotonic(), 0, 0
                now = time.monotonic()
                if now < next_sample:
                    self.wait(next_sample-now)
                    continue
                sample = sample_sensors(settings)
                with self.lock:
                    self.sample = sample
                self.events.put(("sample", sample))
                self.events.put(("sensor_status", Message("sensor_partial" if sample["errors"] else "sensor_ready")))
                if not config["enabled"]:
                    self.events.put(("display_status", Message("display_disabled")))
                elif self.preview:
                    self.events.put(("display_status", Message("preview_label")))
                elif now >= retry:
                    try:
                        if sample["temperature"] is None:
                            raise UserError("manual_sensor")
                        for role in ("pump", "fan"):
                            if config[role+"_sensor"] not in ("", "auto") and sample[role] is None:
                                raise UserError("manual_sensor")
                        pump, fan = sample["pump"], sample["fan"]
                        if pump is None or fan is None:
                            pump = fan = None  # No fabricated RPM; temperature still updates.
                        try:
                            packet = driver.build_packet(sample["temperature"], pump, fan)
                        except ValueError as error:
                            raise UserError("invalid_measurement") from error
                        if display is None:
                            try:
                                port = driver.resolve_port(settings.port)
                            except (ValueError, OSError) as error:
                                raise UserError("port_required") from error
                            display = driver.Display(port)
                            keepalive = 0
                        if now >= keepalive:
                            display.command(driver.DISPLAY_ON, driver.ACK_ON)
                            keepalive = now+60
                        display.command(packet, driver.ACK_STATUS)
                        self.events.put(("display_status", Message("display_connected")))
                    except Exception as error:
                        if display:
                            display.close()
                        display = None
                        retry = time.monotonic()+5
                        self.events.put(("display_status", error_message(error, "ack_error")))
                next_sample += settings.interval
                finished = time.monotonic()
                if next_sample < finished:
                    next_sample += (int((finished-next_sample)//settings.interval)+1)*settings.interval
        finally:
            if display:
                display.close()

    def run_rgb(self):
        backend, connection_signature, effect_signature, output_signature = None, None, None, None
        transition = ColorTransition()
        tick, next_effect, retry, refresh, last_color = 0, 0.0, 0.0, 0.0, None
        desired = None
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                rgb = self.config_copy()["rgb"]
                signature = (rgb["interface"], rgb["asus_channel"], rgb["enabled"])
                if signature != connection_signature:
                    if backend:
                        backend.close()
                    backend, connection_signature = None, signature
                    retry = refresh = 0
                    last_color = None
                output = (rgb["color_profile"], rgb["brightness"])
                if output != output_signature:
                    output_signature = output
                    if backend: backend.configure_output(rgb)
                    last_color, refresh = None, 0
                effect = (rgb["mode"], rgb["color"], rgb["interval"], tuple(rgb["colors"]))
                if effect != effect_signature:
                    effect_signature, tick, next_effect = effect, 0, 0
                with self.lock:
                    temperature = self.sample.get("temperature")
                try:
                    if rgb["mode"] in ("static", "temperature") or now >= next_effect:
                        desired = effect_color(rgb, tick, temperature)
                        tick += 1
                        next_effect = now+rgb["interval"]
                    transition.request(desired, now, 0 if rgb["mode"] == "blink" else min(1.0, rgb["interval"]))
                    color = transition.color(now)
                    self.events.put(("color", color))
                    self.events.put(("brightness", rgb["brightness"]))
                    if self.preview or not rgb["enabled"]:
                        self.events.put(("rgb_status", Message("rgb_disabled")))
                    elif now >= retry and (color != last_color or now >= refresh):
                        if backend is None:
                            backend = AsusBackend(rgb)
                        backend.set_color(color)
                        last_color, refresh = color, time.monotonic()+10
                        self.events.put(("rgb_status", Message("rgb_sent")))
                except Exception as error:
                    if backend:
                        backend.close()
                    backend, last_color = None, None
                    retry = time.monotonic()+5
                    self.events.put(("rgb_status", error_message(error)))
                self.wait(0.05)
        finally:
            if backend:
                backend.close()
