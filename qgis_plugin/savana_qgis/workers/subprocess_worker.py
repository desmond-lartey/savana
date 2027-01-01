"""Run ``python -m savana …`` in the managed environment, off the UI thread.

savana and Earth Engine live in a separate virtual environment (see
:mod:`..core.venv_manager`), so the plugin talks to them through the
command line of savana. The command prints progress lines and ends with
``SAVANA_RESULT: {json}``, which is parsed and handed back.
"""

from __future__ import annotations

import contextlib
import json
import os

# subprocess only runs savana in this plugin's own Python environment (fixed argv, no shell).
import subprocess  # nosec B404
from typing import Optional

from qgis.PyQt.QtCore import QObject, QThread, pyqtSignal

MARK = "SAVANA_RESULT: "


class SavanaWorker(QObject):
    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, object)  # (ok, result dict or error text)

    def __init__(self, python_exe: str, args: list, stdin_text: str = "", env: Optional[dict] = None,
                 cwd: Optional[str] = None):
        super().__init__()
        self._cmd = [python_exe, "-u", "-m", "savana", *args]
        self._stdin = stdin_text
        self._env = env
        self._cwd = cwd
        self._proc: Optional[subprocess.Popen] = None
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        if self._proc and self._proc.poll() is None:
            with contextlib.suppress(OSError):
                self._proc.kill()

    def run(self) -> None:
        kw: dict = {}
        if os.name == "nt":
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            kw["startupinfo"] = si
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._proc = subprocess.Popen(  # nosec B603
                self._cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", bufsize=1, env=self._env, cwd=self._cwd, **kw)
        except OSError as exc:
            self.finished.emit(False, f"Could not start the savana environment: {exc}")
            return
        try:
            self._proc.stdin.write(self._stdin or "")
            self._proc.stdin.close()
        except OSError:
            pass
        result, tail = None, []
        for line in self._proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            if line.startswith(MARK):
                try:
                    result = json.loads(line[len(MARK):])
                except json.JSONDecodeError:
                    result = None
                continue
            tail = (tail + [line])[-30:]
            self.progress.emit(line)
        self._proc.wait()
        self._proc.stdout.close()
        if self._cancelled:
            self.finished.emit(False, "Cancelled.")
        elif result is None:
            self.finished.emit(False, "\n".join(tail[-15:]) or f"Exit code {self._proc.returncode}")
        elif result.get("ok", True) is False:
            self.finished.emit(False, result.get("error") or "\n".join(tail[-15:]))
        else:
            self.finished.emit(True, result)


def start(python_exe: str, args: list, on_progress, on_finished, stdin_text: str = "", env=None, cwd=None):
    """Start a worker in a QThread. Keep the returned (thread, worker) referenced."""
    thread = QThread()
    worker = SavanaWorker(python_exe, args, stdin_text, env, cwd)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.progress.connect(on_progress)
    worker.finished.connect(on_finished)
    worker.finished.connect(thread.quit)
    worker.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread, worker
