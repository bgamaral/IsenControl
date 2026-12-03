#!/usr/bin/env python3
"""Install IsenControl for the current Linux user."""
import sys
if sys.version_info < (3, 11):
    raise SystemExit("IsenControl requires Python 3.11 or later.")

import argparse
import fcntl
import os
import queue
import select
import shutil
import subprocess
import threading
import time
from pathlib import Path

import isencontrol_core as core
from i18n import LANGUAGES, Message, UserError, set_language, tr

SOURCE = Path(__file__).resolve().parent
FILES = ("isengard_smart.py", "isencontrol_core.py", "rgb_backends.py", "isencontrol_engine.py",
         "isencontrol_gui.py", "qt_ui.py", "i18n.py", "requirements.txt", "LICENSE", "README.md",
         "install.py", "install.sh", "uninstall.sh", "permissions.sh", "config.example.toml")


def locations():
    share = core.xdg_path("XDG_DATA_HOME", ".local/share")
    return {"app": share/"isencontrol/app", "desktop": share/"applications/isencontrol.desktop",
            "icon": share/"icons/hicolor/128x128/apps/isencontrol.png"}


def app_lock():
    cache = core.xdg_path("XDG_CACHE_HOME", ".cache")/"isencontrol"
    cache.mkdir(parents=True, exist_ok=True)
    fd = os.open(cache/"app.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise UserError("close_app")
    return fd


def create_environment(target):
    # Enforce package isolation while preserving local dependencies and cache.
    subprocess.run([sys.executable, "-I", "-m", "venv", str(target)], check=True)
    return Path(target)/"bin/python"


def verify_dependencies(python, qt_only=False):
    subprocess.run([str(python), "-I", "-m", "pip", "check"], check=True)
    code = '''
import pathlib, site, sys
import PySide6, shiboken6
from PySide6 import QtCore, QtGui, QtWidgets, QtNetwork
root = pathlib.Path(sys.prefix).resolve()
assert sys.prefix != sys.base_prefix, "A virtual environment is required"
assert not site.ENABLE_USER_SITE, "User site-packages must be disabled"
versions = {PySide6.__version__, shiboken6.__version__, QtCore.__version__}
assert len(versions) == 1, "Qt/PySide6/Shiboken versions do not match"
for module in (PySide6, shiboken6, QtCore, QtGui, QtWidgets, QtNetwork):
    assert pathlib.Path(module.__file__).resolve().is_relative_to(root), "Qt must come from the application environment"
'''
    if not qt_only:
        code += '\nimport serial\nassert pathlib.Path(serial.__file__).resolve().is_relative_to(root)\n'
    subprocess.run([str(python), "-I", "-c", code], check=True)


def dependency_install(python, wheelhouse=None, offline=False, qt_only=False):
    command = [str(python), "-I", "-m", "pip", "install", "--no-user", "--disable-pip-version-check",
               "--find-links", str(SOURCE/"wheels")]
    if wheelhouse:
        command += ["--find-links", str(Path(wheelhouse).resolve())]
    if offline:
        command.append("--no-index")
    command += ["PySide6-Essentials>=6.4,<7"] if qt_only else ["-r", str(SOURCE/"requirements.txt")]
    environment = os.environ.copy()
    for variable in ("PYTHONPATH", "PYTHONHOME", "PIP_TARGET", "PIP_PREFIX", "PIP_USER"):
        environment.pop(variable, None)
    environment["PIP_CACHE_DIR"] = str(core.xdg_path("XDG_CACHE_HOME", ".cache")/"isencontrol/pip")
    subprocess.run(command, check=True, env=environment)
    verify_dependencies(python, qt_only)


def bootstrap_gui(args):
    target = core.xdg_path("XDG_CACHE_HOME", ".cache")/"isencontrol/installer-venv"
    if os.environ.get("ISENCONTROL_BOOTSTRAPPED") and Path(sys.prefix).resolve() == target.resolve():
        return
    if os.environ.get("ISENCONTROL_BOOTSTRAPPED"):
        raise UserError("dependencies_missing")
    print(tr("install_deps"), flush=True)
    python = create_environment(target)
    dependency_install(python, args.wheelhouse, args.offline, qt_only=True)
    environment = os.environ.copy()
    environment["ISENCONTROL_BOOTSTRAPPED"] = "1"
    raise SystemExit(subprocess.call([str(python), "-E", "-s", str(SOURCE/"install.py"), *sys.argv[1:]], env=environment))


def install(log=print, language=None, autostart=True, wheelhouse=None, offline=False):
    if os.geteuid() == 0:
        raise UserError("no_root")
    subprocess.run([sys.executable, "-c", "import venv, ensurepip"], check=True)
    config = core.load_config()
    config["language"] = language or config["language"]
    core.validate_config(config)
    paths = locations()
    target = paths["app"]
    if any("=" in str(path) for path in (target, Path(sys.executable))):
        raise ValueError("The desktop specification does not allow '=' in the executable path.")
    lock = app_lock()
    try:
        target.mkdir(parents=True, exist_ok=True)
        log(Message("install_copy"))
        for name in FILES:
            origin, destination = SOURCE/name, target/name
            if origin.resolve() != destination.resolve():
                shutil.copy2(origin, destination)
        for name in ("assets", "wheels", "locales", "fonts"):
            if (SOURCE/name).resolve() != (target/name).resolve():
                shutil.copytree(SOURCE/name, target/name, dirs_exist_ok=True)
        log(Message("install_env"))
        python = create_environment(target/".venv")
        log(Message("install_deps"))
        dependency_install(python, wheelhouse, offline)
        paths["icon"].parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target/"assets/logo-128.png", paths["icon"])
        core.atomic_write(paths["desktop"], core.desktop_entry(python, target/"isencontrol_gui.py", paths["icon"]), 0o644)
        core.save_config(config)
        core.set_autostart(autostart, python, target/"isencontrol_gui.py", paths["icon"])
        refresh = shutil.which("update-desktop-database")
        if refresh:
            subprocess.run([refresh, str(paths["desktop"].parent)], check=False, capture_output=True)
        log(Message("install_complete"))
        return paths
    finally:
        os.close(lock)


def uninstall(remove_config=False, log=print):
    paths = locations()
    lock = app_lock()
    try:
        core.autostart_path().unlink(missing_ok=True)
        paths["desktop"].unlink(missing_ok=True)
        paths["icon"].unlink(missing_ok=True)
        if paths["app"].exists():
            shutil.rmtree(paths["app"])
        if remove_config:
            core.config_path().unlink(missing_ok=True)
        log(tr("uninstalled") + " " + tr("config_removed" if remove_config else "config_preserved"))
    finally:
        os.close(lock)


def launch(paths):
    reader, writer = os.pipe()
    try:
        process = subprocess.Popen(
            [str(paths["app"]/".venv/bin/python"), str(paths["app"]/"isencontrol_gui.py"),
             "--ready-fd", str(writer)], pass_fds=(writer,), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(writer)
        writer = None
        deadline, response = time.monotonic()+15, b""
        while time.monotonic() < deadline:
            if select.select([reader], [], [], 0.1)[0]:
                data = os.read(reader, 64)
                if not data:
                    break
                response += data
                if response == core.STARTUP_READY:
                    return process
            if process.poll() is not None:
                break
        raise UserError("app_launch_failed")
    finally:
        os.close(reader)
        if writer is not None:
            os.close(writer)


def gui(args):
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
    from qt_ui import setup_style, ClickComboBox, Switch, label

    class Installer(W.QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowIcon(G.QIcon(str(SOURCE/"assets/logo-128.png")))
            self.setMinimumSize(550, 660)
            self.resize(620, 740)
            self.events, self.busy, self.finished = queue.Queue(), False, False
            layout = W.QVBoxLayout(self)
            layout.setContentsMargins(44, 28, 44, 32)
            layout.setSpacing(15)
            logo = W.QLabel()
            logo.setPixmap(G.QPixmap(str(SOURCE/"assets/logo-96.png")))
            logo.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo)
            title = label("IsenControl", heading=True)
            title.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(title)
            self.hint = label(muted=True)
            layout.addWidget(self.hint)
            self.language_label = label()
            layout.addWidget(self.language_label)
            self.language = ClickComboBox()
            for code, name in LANGUAGES.items():
                self.language.addItem(name, code)
            self.language.setCurrentIndex(self.language.findData(args.language or core.load_config()["language"]))
            layout.addWidget(self.language)
            self.autostart = Switch()
            self.autostart.setChecked(not args.no_autostart)
            layout.addWidget(self.autostart)
            self.open_after = Switch()
            self.open_after.setChecked(True)
            layout.addWidget(self.open_after)
            layout.addStretch()
            self.status = label()
            self.status.setMinimumHeight(76)
            layout.addWidget(self.status)
            self.button = W.QPushButton()
            self.button.setObjectName("Primary")
            self.button.setMinimumHeight(48)
            layout.addWidget(self.button)
            self.language.currentIndexChanged.connect(self.translate)
            self.button.clicked.connect(self.run_install)
            self.translate()
            self.timer = C.QTimer(self)
            self.timer.timeout.connect(self.poll)
            self.timer.start(80)

        def translate(self):
            set_language(self.language.currentData())
            self.setWindowTitle(tr("installer_title"))
            for widget, key in ((self.hint, "installer_hint"), (self.language_label, "language"),
                                (self.autostart, "auto_start"), (self.open_after, "install_launch"),
                                (self.button, "install_button")):
                widget.setText(tr(key))
            self.status.setText(tr("install_complete" if self.finished else "install_ready"))

        def run_install(self):
            if self.finished:
                self.close()
                return
            self.busy = True
            for widget in (self.button, self.language, self.autostart, self.open_after):
                widget.setEnabled(False)
            language, autostart = self.language.currentData(), self.autostart.isChecked()
            def worker():
                try:
                    paths = install(lambda value: self.events.put(("status", value)), language, autostart,
                                    args.wheelhouse, args.offline)
                    self.events.put(("done", paths))
                except Exception as error:
                    self.events.put(("error", str(error)))
            threading.Thread(target=worker, daemon=True).start()

        def poll(self):
            try:
                while True:
                    kind, value = self.events.get_nowait()
                    if kind == "status":
                        self.status.setText(str(value))
                    elif kind == "launched":
                        self.busy = False
                        self.timer.stop()
                        self.close()
                        if not getattr(args, "render_only", False):
                            W.QApplication.instance().quit()
                    else:
                        self.busy = False
                        self.button.setEnabled(True)
                        if kind == "done":
                            self.finished = True
                            self.status.setText(tr("install_complete"))
                            self.button.setText(tr("close"))
                            if self.open_after.isChecked():
                                self.busy = True
                                self.button.setEnabled(False)
                                self.status.setText(tr("opening_app"))
                                def open_app(paths=value):
                                    try:
                                        launch(paths)
                                        self.events.put(("launched", None))
                                    except Exception as error:
                                        self.events.put(("error", str(error)))
                                threading.Thread(target=open_app, daemon=True).start()
                        else:
                            for widget in (self.language, self.autostart, self.open_after):
                                widget.setEnabled(True)
                            self.status.setText(tr("app_launch_failed" if self.finished else "install_failed"))
                            W.QMessageBox.critical(self, tr("error_title"), value)
            except queue.Empty:
                pass

        def closeEvent(self, event):
            if self.busy:
                self.status.setText(tr("installer_wait"))
                event.ignore()
            else:
                event.accept()

    app = W.QApplication.instance() or W.QApplication(sys.argv)
    setup_style(app)
    window = Installer()
    window.show()
    # A factory hook permits isolated rendering tests without installing anything.
    if getattr(args, "render_only", False):
        return app, window
    return app.exec()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", action="store_true", help="Install without a graphical window")
    parser.add_argument("--language", choices=LANGUAGES, help="Initial language (default: English on first install)")
    parser.add_argument("--no-autostart", action="store_true", help="Disable launch at sign-in")
    parser.add_argument("--launch", action="store_true", help="Open the app after CLI installation")
    parser.add_argument("--wheelhouse", type=Path, help="Directory containing additional dependency wheels")
    parser.add_argument("--offline", action="store_true", help="Use local packages only")
    parser.add_argument("--uninstall", action="store_true", help="Remove this user's installation")
    parser.add_argument("--remove-config", action="store_true", help="Also remove saved settings")
    args = parser.parse_args()
    set_language(args.language or "en")
    try:
        if os.geteuid() == 0:
            raise UserError("no_root")
        if args.uninstall:
            uninstall(args.remove_config)
        elif args.cli:
            paths = install(language=args.language, autostart=not args.no_autostart,
                            wheelhouse=args.wheelhouse, offline=args.offline)
            if args.launch:
                launch(paths)
        else:
            bootstrap_gui(args)
            gui(args)
    except (Exception, KeyboardInterrupt) as error:
        raise SystemExit(tr("install_failed") + "\n" + str(error))


if __name__ == "__main__":
    main()
