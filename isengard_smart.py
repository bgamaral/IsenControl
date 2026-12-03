#!/usr/bin/env python3
"""Atualiza os valores do Isengard Smart com sensores hwmon do Linux.

Sem --send, simula os pacotes. Não controla motores, PWM, ARGB ou firmware.
"""

import argparse
import math
import re
import signal
import sys
import threading
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

__version__ = "1.0.0"
HWMON_ROOT = Path("/sys/class/hwmon")
TTY_ROOT = Path("/sys/class/tty")
BOARD_NAME_PATH = Path("/sys/class/dmi/id/board_name")
RPM_PROFILES = {"ProArt X870E-CREATOR WIFI": {"fan": "hwmon:nct6799:fan1_input",
                                           "pump": "hwmon:nct6799:fan7_input"}}
USB_ID = ("1a86", "7523")
DISPLAY_ON = bytes.fromhex("02 01 00")
ACK_ON = b"\x31"
ACK_STATUS = b"\x21"
DEFAULTS = {"port": "auto", "cpu_sensor": "auto", "pump_sensor": "",
            "fan_sensor": "", "interval": 2.0}


@dataclass(frozen=True)
class Settings:
    port: str = "auto"
    cpu_sensor: str = "auto"
    pump_sensor: str = ""
    fan_sensor: str = ""
    interval: float = 2.0


def load_settings(path, overrides):
    values = dict(DEFAULTS)
    if path:
        with Path(path).open("rb") as file:
            configured = tomllib.load(file)
        unknown = set(configured) - set(DEFAULTS)
        if unknown:
            raise ValueError("Chaves desconhecidas no TOML: " + ", ".join(sorted(unknown)))
        values.update(configured)
    values.update({key: value for key, value in overrides.items() if value is not None})
    for key in ("port", "cpu_sensor", "pump_sensor", "fan_sensor"):
        if not isinstance(values[key], str):
            raise ValueError(f"{key} deve ser uma string.")
    if not values["port"] or not values["cpu_sensor"]:
        raise ValueError("port e cpu_sensor não podem estar vazios; use auto.")
    interval = values["interval"]
    if isinstance(interval, bool) or not isinstance(interval, (int, float)):
        raise ValueError("interval deve ser um número.")
    if not math.isfinite(interval) or interval < 1:
        raise ValueError("interval deve ser finito e pelo menos 1 segundo.")
    if bool(values["pump_sensor"]) != bool(values["fan_sensor"]):
        raise ValueError("Configure pump_sensor e fan_sensor juntos, ou deixe ambos vazios.")
    return Settings(**values)


def hwmon_chips():
    for chip in sorted(HWMON_ROOT.glob("hwmon*")):
        name = chip / "name"
        if name.is_file():
            try:
                yield chip, name.read_text().strip()
            except OSError:
                continue


def resolve_rpm_sensor(selector, role):
    """Resolve explicit labels first, then an exact verified board/header map."""
    if selector != "auto":
        return resolve_sensor(selector, "fan")
    matches = []
    for chip, _ in hwmon_chips():
        for label in chip.glob("fan*_label"):
            try:
                title = re.sub(r"[^a-z0-9]", "", label.read_text().casefold())
            except OSError:
                continue
            is_pump = any(word in title for word in ("pump", "waterpump", "aiopump"))
            is_cpu_fan = title in ("cpufan", "cpufan1", "fancpu", "processorfan")
            path = label.with_name(label.name.replace("_label", "_input"))
            if path.is_file() and ((role == "pump" and is_pump) or (role == "fan" and is_cpu_fan and not is_pump)):
                matches.append(path)
    if not matches:
        # Public board/header wiring, verified for this exact model. This is
        # independent of hwmon numbering and never infers a role from RPM.
        try:
            board = BOARD_NAME_PATH.read_text().strip()
        except OSError:
            board = ""
        if board in RPM_PROFILES and role in RPM_PROFILES[board]:
            return resolve_sensor(RPM_PROFILES[board][role], "fan")
    if len(matches) != 1:
        raise ValueError("Automatic RPM identification is unavailable or ambiguous.")
    return matches[0]


def resolve_sensor(selector, kind):
    pattern = r"temp\d+_input" if kind == "temp" else r"fan\d+_input"
    if selector == "auto":
        if kind != "temp":
            raise ValueError("RPM exige um sensor explícito; não há associação automática de canais.")
        matches = []
        for chip, name in hwmon_chips():
            for label in chip.glob("temp*_label"):
                title = label.read_text().strip()
                if (name == "k10temp" and title == "Tctl") or (
                    name == "coretemp" and title.startswith("Package id")):
                    sensor = label.with_name(label.name.replace("_label", "_input"))
                    if sensor.is_file():
                        matches.append(sensor)
        if len(matches) != 1:
            raise ValueError("CPU ausente ou ambígua: use --list-sensors e informe --sensor.")
        return matches[0]
    if selector.startswith("hwmon:"):
        parts = selector.split(":")
        if len(parts) != 3 or not parts[1] or not re.fullmatch(pattern, parts[2]):
            raise ValueError(f"Seletor inválido: {selector}; use hwmon:DRIVER:CANAL_input.")
        chips = [chip for chip, name in hwmon_chips() if name == parts[1]]
        if len(chips) != 1:
            raise ValueError(f"Driver {parts[1]} ausente ou ambíguo; use um caminho absoluto.")
        sensor = chips[0] / parts[2]
    else:
        sensor = Path(selector)
        if not sensor.is_absolute() or not re.fullmatch(pattern, sensor.name):
            raise ValueError(f"Sensor inválido: {selector}; informe um caminho absoluto {pattern}.")
    if not sensor.is_file():
        raise FileNotFoundError(f"Sensor não encontrado: {sensor}")
    return sensor


def build_packet(temperature, pump=None, fan=None):
    if isinstance(temperature, bool) or not math.isfinite(temperature) or not 0 <= temperature <= 99.9:
        raise ValueError("Temperatura fora de 0–99,9 °C; envio interrompido.")
    if (pump is None) != (fan is None):
        raise ValueError("Os dois campos de RPM devem ser informados juntos.")
    packet = b"\x01\x01" + round(temperature * 10).to_bytes(2, "big")
    if pump is not None:
        for value in (pump, fan):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 9999:
                raise ValueError("RPM fora de 0–9999; envio interrompido.")
        packet += pump.to_bytes(2, "big") + fan.to_bytes(2, "big")
    return packet


def read_status(settings, temperature_only=False):
    temperature = int(resolve_sensor(settings.cpu_sensor, "temp").read_text().strip()) / 1000
    pump = fan = None
    if settings.pump_sensor and not temperature_only:
        pump = int(resolve_sensor(settings.pump_sensor, "fan").read_text().strip())
        fan = int(resolve_sensor(settings.fan_sensor, "fan").read_text().strip())
    packet = build_packet(temperature, pump, fan)
    label = f"CPU {temperature:.1f} °C"
    if pump is not None:
        label += f" | PUMP {pump} RPM | FAN {fan} RPM"
    return packet, label


def usb_identity(port):
    node = Path(port).resolve()
    device = TTY_ROOT / node.name / "device"
    if not device.exists():
        raise ValueError(f"Porta não encontrada no sysfs: {port}")
    device = device.resolve()
    for parent in (device, *device.parents):
        if (parent / "idVendor").is_file():
            return tuple((parent / field).read_text().strip().lower()
                         for field in ("idVendor", "idProduct"))
    raise ValueError(f"Não foi possível identificar o USB de {port}.")


def available_ports():
    result = []
    for tty in sorted(TTY_ROOT.glob("ttyUSB*")):
        port = str(Path("/dev") / tty.name)
        try:
            if usb_identity(port) == USB_ID:
                result.append(port)
        except (OSError, ValueError):
            continue
    return result


def resolve_port(selector):
    if selector == "auto":
        ports = available_ports()
        if len(ports) != 1:
            raise ValueError("USB 1a86:7523 ausente ou ambíguo; use --list-ports e --port CAMINHO.")
        selector = ports[0]
    if not Path(selector).is_absolute():
        raise ValueError("A porta deve ser um caminho absoluto, como /dev/ttyUSB0.")
    identity = usb_identity(selector)
    if identity != USB_ID:
        raise ValueError(f"USB inesperado {identity}; esperado {USB_ID}.")
    return selector


def list_sensors():
    for chip, name in hwmon_chips():
        for sensor in sorted(chip.glob("*_input")):
            if not re.fullmatch(r"(?:temp|fan)\d+_input", sensor.name):
                continue
            label_file = sensor.with_name(sensor.name.replace("_input", "_label"))
            label = label_file.read_text().strip() if label_file.is_file() else "sem rótulo"
            try:
                raw = int(sensor.read_text().strip())
                value = f"{raw / 1000:.3f} °C" if sensor.name.startswith("temp") else f"{raw} RPM"
            except (OSError, ValueError) as error:
                value = f"indisponível: {error}"
            print(f"hwmon:{name}:{sensor.name} | {label} | {value} | {sensor}", flush=True)


class Display:
    def __init__(self, port):
        # Importação tardia: descoberta, testes e simulação não exigem pyserial.
        try:
            import serial
        except ImportError as error:
            raise RuntimeError("Instale as dependências: python -m pip install -r requirements.txt") from error
        self.connection = serial.Serial(port, 115200, bytesize=8, parity="N", stopbits=1,
                                        timeout=0.5, write_timeout=1, exclusive=True,
                                        xonxoff=False, rtscts=False, dsrdtr=False)
        # The bridge/display needs a settling interval after the port opens.
        # Sending immediately can miss the first ACK and create a reopen loop.
        self.ready_at = time.monotonic()+1.0

    def command(self, packet, expected):
        if self.ready_at is not None:
            time.sleep(max(0.0, self.ready_at-time.monotonic()))
            self.ready_at = None
        self.connection.reset_input_buffer()
        if self.connection.write(packet) != len(packet):
            raise RuntimeError("Escrita serial incompleta.")
        self.connection.flush()
        response = self.connection.read(1)
        if response != expected:
            raise RuntimeError(f"ACK inesperado: {response.hex() or 'vazio'}; esperado {expected.hex()}.")

    def close(self):
        self.connection.close()


def run_updates(settings, stop, display=None, count=1, probe=False,
                temperature_only=False, clock=time.monotonic):
    deadline = clock()
    next_keepalive = deadline
    completed = 0
    while not stop.is_set():
        packet, label = (DISPLAY_ON, "reativar/keepalive") if probe else read_status(settings, temperature_only)
        if display and not probe and clock() >= next_keepalive:
            display.command(DISPLAY_ON, ACK_ON)
            next_keepalive = clock() + 60
        print(f"{label} | TX {packet.hex(' ')}", flush=True)
        if display:
            display.command(packet, ACK_ON if probe else ACK_STATUS)
        completed += 1
        if count is not None and completed >= count:
            break
        deadline += settings.interval
        now = clock()
        if deadline < now:
            # Pula ciclos perdidos em vez de fazer envios acumulados em rajada.
            deadline += (math.floor((now - deadline) / settings.interval) + 1) * settings.interval
        stop.wait(max(0.0, deadline - now))


def argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", type=Path, help="Arquivo TOML; opções CLI têm prioridade")
    parser.add_argument("--port", help="Porta serial absoluta; padrão: auto, apenas se houver um candidato")
    parser.add_argument("--sensor", help="Temperatura: auto, hwmon:DRIVER:tempN_input ou caminho absoluto")
    parser.add_argument("--pump-sensor", help="RPM de PUMP: hwmon:DRIVER:fanN_input ou caminho absoluto")
    parser.add_argument("--fan-sensor", help="RPM de FAN: hwmon:DRIVER:fanN_input ou caminho absoluto")
    parser.add_argument("--interval", type=float, help="Intervalo entre inícios de ciclos; padrão: 2 s, mínimo: 1 s")
    parser.add_argument("--temperature-only", action="store_true", help="Omite os dois campos de RPM, mesmo se configurados")
    parser.add_argument("--send", action="store_true", help="Abre a serial e envia; sem esta opção apenas simula")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--list-sensors", action="store_true", help="Lista temperaturas e RPM sem abrir a serial")
    actions.add_argument("--list-ports", action="store_true", help="Lista candidatos USB 1a86:7523 sem abrir a serial")
    actions.add_argument("--probe", action="store_true", help="Envia somente reativar/keepalive; não lê sensores")
    repeat = parser.add_mutually_exclusive_group()
    repeat.add_argument("--count", type=int, help="Quantidade de atualizações, padrão: 1")
    repeat.add_argument("--forever", action="store_true", help="Executa até Ctrl+C ou SIGTERM")
    return parser


def main(argv=None):
    parser = argument_parser()
    args = parser.parse_args(argv)
    if args.count is not None and args.count < 1:
        parser.error("--count deve ser positivo.")
    try:
        settings = load_settings(args.config, {"port": args.port, "cpu_sensor": args.sensor,
                                 "pump_sensor": args.pump_sensor, "fan_sensor": args.fan_sensor,
                                 "interval": args.interval})
    except (OSError, ValueError) as error:
        parser.error(str(error))
    stop = threading.Event()
    display = None
    previous_handlers = {}
    try:
        if args.list_ports:
            for port in available_ports():
                print(f"{port} | USB 1a86:7523 (confirme fisicamente qual é o visor)")
            return 0
        if args.list_sensors:
            list_sensors()
            return 0
        if not args.probe:
            read_status(settings, args.temperature_only)  # Valida antes de abrir a serial.
        if args.send:
            port = resolve_port(settings.port)
            print(f"Porta {port} | 115200 8N1", flush=True)
            display = Display(port)
        else:
            print("SIMULAÇÃO: nenhum dado será enviado à serial.", flush=True)
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.signal(signum, lambda *_: stop.set())
        run_updates(settings, stop, display, None if args.forever else (args.count or 1),
                    args.probe, args.temperature_only)
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Erro: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        if display:
            display.close()
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    raise SystemExit(main())
