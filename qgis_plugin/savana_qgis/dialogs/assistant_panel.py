"""AI assistant panel (GeoAgent).

Each question runs one turn of ``savana.agent.chat_turn`` in the savana
environment: a GeoAgent with the savana tools (list themes, explain a step,
run a step, read result tables, check tasks). The assistant only reports
numbers that a step produced. Running a step needs the "allow" box.

The API key is taken from the environment, from the OpenGeoAgent plugin's
settings, or typed here; it reaches the worker only through its environment.
"""

from __future__ import annotations

import html
import json

from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core import layers, settings, venv_manager
from ..workers import subprocess_worker
from .ui_helpers import PanelScaffold, make_status_label, set_status

EXAMPLES = [
    "Which steps do I need to map land systems of my park, and in what order?",
    "Explain the Intensity Analysis step in simple words.",
    "Which category results of the last Intensity Analysis are active?",
    "Have my Earth Engine tasks finished?",
]


class AssistantDockWidget(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("Savana - AI assistant", parent)
        self.iface = iface
        self.setObjectName("SavanaAssistantDock")
        self._history: list[dict] = []
        self._thread = self._worker = None

        sc = PanelScaffold("Savana AI assistant (GeoAgent)",
                           "Ask about the methods, your study's results, or let it run a step for you.")
        sc.add_tab(self._build_chat(), "Chat")
        sc.add_tab(self._build_settings(), "Model")
        self.progress = sc.progress
        self.setWidget(sc.finish())

    def _build_chat(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.setHtml("<p style='color:gray'>Examples:<br>" + "<br>".join(html.escape(e) for e in EXAMPLES)
                          + "</p>")
        v.addWidget(self.chat, 1)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Type a question …")
        self.input.setMaximumHeight(80)
        v.addWidget(self.input)
        row = QHBoxLayout()
        self.allow_run = QCheckBox("Allow it to run steps")
        self.allow_run.setToolTip("Running a step may start Earth Engine tasks in your account.")
        row.addWidget(self.allow_run)
        row.addStretch(1)
        clear = QPushButton("New chat")
        clear.clicked.connect(self._on_clear)
        row.addWidget(clear)
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self._on_send)
        row.addWidget(self.send_btn)
        v.addLayout(row)
        self.status = make_status_label()
        v.addWidget(self.status)
        return w

    def _build_settings(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Provider:"))
        self.provider = QComboBox()
        for pid, (label, _env, _k) in settings.PROVIDERS.items():
            self.provider.addItem(label, pid)
        i = self.provider.findData(settings.get("provider", "anthropic"))
        self.provider.setCurrentIndex(max(i, 0))
        self.provider.currentIndexChanged.connect(self._refresh_key_status)
        row.addWidget(self.provider, 1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Model:"))
        self.model = QLineEdit(settings.get("model", ""))
        self.model.setPlaceholderText("empty = GeoAgent's default for the provider")
        row.addWidget(self.model, 1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("API key:"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("only if not found below")
        row.addWidget(self.key, 1)
        v.addLayout(row)
        self.remember = QCheckBox("Remember the key on this computer (stored unencrypted in QGIS settings)")
        v.addWidget(self.remember)
        save = QPushButton("Save")
        save.clicked.connect(self._on_save)
        v.addWidget(save)
        self.key_status = make_status_label()
        v.addWidget(self.key_status)
        note = QLabel("Do not paste personal, confidential or unpublished data into the chat: questions and "
                      "tool results are sent to the model provider.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        v.addWidget(note)
        v.addStretch(1)
        self._refresh_key_status()
        return w

    # -------------------------------------------------------------- settings
    def _provider(self) -> str:
        return self.provider.currentData()

    def _key(self) -> tuple[str, str]:
        typed = self.key.text().strip()
        return (typed, "typed") if typed else settings.api_key(self._provider())

    def _refresh_key_status(self, *_):
        key, where = self._key()
        set_status(self.key_status, f"Key found ({where})." if key else
                   f"No key for {self.provider.currentText()}: set {settings.PROVIDERS[self._provider()][1]}, "
                   "or type it above.", "ok" if key else "error")

    def _on_save(self):
        settings.put("provider", self._provider())
        settings.put("model", self.model.text().strip())
        if self.remember.isChecked() and self.key.text().strip():
            settings.put(f"{self._provider()}_api_key", self.key.text().strip())
        self._refresh_key_status()

    # ------------------------------------------------------------------ chat
    def _append(self, who: str, text: str):
        color = "#1a6b1a" if who == "You" else "#333"
        self.chat.append(f"<p><b style='color:{color}'>{who}:</b><br>"
                         f"{html.escape(text).replace(chr(10), '<br>')}</p>")

    def _on_clear(self):
        self._history = []
        self.chat.clear()

    def _on_send(self):
        msg = self.input.toPlainText().strip()
        if not msg:
            return
        ok, status = venv_manager.get_venv_status()
        if not ok:
            set_status(self.status, status + " Open Savana → Setup first.", "error")
            return
        key, _ = self._key()
        if not key:
            set_status(self.status, "No API key: see the Model tab.", "error")
            return
        if len(self._history) == 0:
            self.chat.clear()
        self._append("You", msg)
        self.input.clear()
        req = {"message": msg, "history": self._history, "provider": self._provider(),
               "model": self.model.text().strip() or None, "allow_run": self.allow_run.isChecked()}
        self._history.append({"role": "user", "text": msg})
        self.send_btn.setEnabled(False)
        self.progress.setVisible(True)
        set_status(self.status, "Thinking …", "busy")
        self._thread, self._worker = subprocess_worker.start(
            venv_manager.get_venv_python_path(), ["chat", "--workdir", settings.workdir()],
            lambda _line: None, self._on_answer, stdin_text=json.dumps(req),
            env=settings.worker_env(self._provider(), key))

    def _on_answer(self, ok, result):
        self.send_btn.setEnabled(True)
        self.progress.setVisible(False)
        if not ok:
            set_status(self.status, "The assistant failed.", "error")
            self._append("Savana", str(result))
            return
        answer = result.get("answer") or result.get("error") or "(no answer)"
        self._history.append({"role": "assistant", "text": answer})
        self._append("Savana", answer)
        for lyr in result.get("layers", []):
            layers.add_tile_layer(lyr["url"], lyr["name"], "AI assistant")
        note = []
        if result.get("tools"):
            note.append("used: " + ", ".join(result["tools"]))
        if result.get("cancelled"):
            note.append("not allowed to run: " + ", ".join(result["cancelled"]) + " (tick 'Allow it to run steps')")
        set_status(self.status, "; ".join(note), "idle")
