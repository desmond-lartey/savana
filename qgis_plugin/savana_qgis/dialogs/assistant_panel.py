"""AI assistant panel.

Each question runs one turn of ``savana.agent.chat_turn`` in the savana
environment: an agent with the savana tools (list themes, explain a step,
run a step, read result tables, check tasks). The assistant only reports
numbers that a step produced. Running a step needs the "allow" box.

The API key is taken from the environment, from the OpenGeoAgent plugin's
settings, or typed here; it reaches the worker only through its environment.

Keys: Enter sends, Shift+Enter starts a new line, Up/Down recall earlier questions.
"""

from __future__ import annotations

import html
import json
import re

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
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

SAMPLE_PROMPTS = [
    "Which steps do I need to map land systems of my park, and in what order?",
    "Explain the Intensity Analysis step in simple words.",
    "What does the automatic-labels step do, and which open datasets does it use?",
    "What is the difference between the accuracy sample and my own reference points?",
    "Which steps have I already run in this study, and what comes next?",
    "Show me the class areas from the last change step.",
    "Which category results of the last Intensity Analysis are active?",
    "Could map errors explain the category results of the last interval?",
    "Have my Earth Engine tasks finished?",
    "Run step 0 of the land-change theme with the current study settings.",
]
READY = "Ready. Enter sends, Shift+Enter starts a new line, Up/Down recall earlier questions."


class PromptEdit(QPlainTextEdit):
    """Question box: Enter sends, Shift+Enter new line, Up/Down history."""

    send_requested = pyqtSignal()
    previous_requested = pyqtSignal()
    next_requested = pyqtSignal()

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        key, mods = event.key(), event.modifiers()
        shift = Qt.KeyboardModifier.ShiftModifier
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & shift):
            self.send_requested.emit()
            return
        cursor = self.textCursor()
        if key == Qt.Key.Key_Up and not mods and cursor.blockNumber() == 0:
            self.previous_requested.emit()
            return
        if key == Qt.Key.Key_Down and not mods and cursor.blockNumber() == self.blockCount() - 1:
            self.next_requested.emit()
            return
        super().keyPressEvent(event)


class AssistantDockWidget(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("Savana - AI assistant", parent)
        self.iface = iface
        self.setObjectName("SavanaAssistantDock")
        self._history: list[dict] = []
        self._asked: list[str] = []
        self._ask_pos = 0
        self._thread = self._worker = None

        sc = PanelScaffold("Savana AI assistant",
                           "Ask about the methods, your study's results, or let it run a step for you.")
        sc.add_tab(self._build_chat(), "Chat")
        sc.add_tab(self._build_settings(), "Model")
        self.progress = sc.progress
        self.setWidget(sc.finish())

    # ------------------------------------------------------------------ UI
    def _build_chat(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.samples = QComboBox()
        self.samples.addItem("Sample questions…")
        for p in SAMPLE_PROMPTS:
            self.samples.addItem(p)
        self.samples.activated.connect(self._on_sample)
        v.addWidget(self.samples)

        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.setPlaceholderText("The conversation appears here.")
        v.addWidget(self.chat, 1)

        self.input = PromptEdit()
        self.input.setPlaceholderText("Ask about the steps, the methods or your results …")
        self.input.setMaximumHeight(90)
        self.input.send_requested.connect(self._on_send)
        self.input.previous_requested.connect(lambda: self._recall(-1))
        self.input.next_requested.connect(lambda: self._recall(1))
        v.addWidget(self.input)

        self.allow_run = QCheckBox("Allow it to run steps")
        self.allow_run.setToolTip("Running a step may start Earth Engine tasks in your account.")
        v.addWidget(self.allow_run)

        row = QHBoxLayout()
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self._on_send)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._on_cancel)
        clear_btn = QPushButton("Clear")
        clear_btn.setToolTip("Start a new conversation")
        clear_btn.clicked.connect(self._on_clear)
        for b in (self.send_btn, self.cancel_btn, clear_btn):
            row.addWidget(b)
        v.addLayout(row)

        row = QHBoxLayout()
        export_btn = QPushButton("Export")
        export_btn.setToolTip("Save the conversation as a Markdown file")
        export_btn.clicked.connect(self._on_export)
        import_btn = QPushButton("Import")
        import_btn.setToolTip("Continue a conversation saved with Export")
        import_btn.clicked.connect(self._on_import)
        copy_btn = QPushButton("Copy answer")
        copy_btn.setToolTip("Copy the last answer to the clipboard")
        copy_btn.clicked.connect(self._on_copy)
        for b in (export_btn, import_btn, copy_btn):
            row.addWidget(b)
        v.addLayout(row)

        self.status = make_status_label(READY)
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
        row.addWidget(self.provider, 1)
        v.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Model:"))
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setToolTip("Pick a model or type any model ID of the provider")
        row.addWidget(self.model, 1)
        v.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("API key:"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("only if not found below")
        self.key.textChanged.connect(self._refresh_key_status)
        row.addWidget(self.key, 1)
        v.addLayout(row)
        self.key_link = QLabel()
        self.key_link.setOpenExternalLinks(True)
        v.addWidget(self.key_link)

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

        self.provider.currentIndexChanged.connect(self._on_provider)
        self._on_provider()
        saved = settings.get("model", "")
        if saved and settings.get("provider", "") == self._provider():
            self.model.setEditText(saved)
        return w

    # -------------------------------------------------------------- settings
    def _provider(self) -> str:
        return self.provider.currentData() or "anthropic"

    def _model_id(self) -> str:
        text = self.model.currentText().strip()
        return "" if text.startswith("(") else text

    def _on_provider(self, *_):
        self.model.clear()
        for m in settings.MODELS.get(self._provider(), [""]):
            self.model.addItem(m or "(default model of the provider)", m)
        url = settings.KEY_URLS.get(self._provider(), "")
        self.key_link.setText(f'No key? <a href="{url}">Get an API key for {self.provider.currentText()}</a>'
                              if url else "")
        self._refresh_key_status()

    def _key(self) -> tuple[str, str]:
        typed = self.key.text().strip()
        return (typed, "typed here") if typed else settings.api_key(self._provider())

    def _refresh_key_status(self, *_):
        key, where = self._key()
        env = settings.PROVIDERS[self._provider()][1]
        set_status(self.key_status, f"Key found ({where})." if key else
                   f"No key for {self.provider.currentText()}: use the link above, then paste the key here "
                   f"(or set {env}).", "ok" if key else "error")

    def _on_save(self):
        settings.put("provider", self._provider())
        settings.put("model", self._model_id())
        if self.remember.isChecked() and self.key.text().strip():
            settings.put(f"{self._provider()}_api_key", self.key.text().strip())
        self._refresh_key_status()
        set_status(self.status, "Model settings saved.", "ok")

    # ------------------------------------------------------------------ chat
    def _append(self, who: str, text: str, note: str = ""):
        color = "#1a6b1a" if who == "You" else "#333"
        extra = f"<br><span style='color:gray'>{html.escape(note)}</span>" if note else ""
        self.chat.append(f"<p><b style='color:{color}'>{who}:</b><br>"
                         f"{html.escape(text).replace(chr(10), '<br>')}{extra}</p>")

    def _on_sample(self, index: int):
        if index > 0:
            self.input.setPlainText(self.samples.itemText(index))
            self.input.setFocus()
        self.samples.setCurrentIndex(0)

    def _recall(self, step: int):
        if not self._asked:
            return
        self._ask_pos = max(0, min(len(self._asked), self._ask_pos + step))
        self.input.setPlainText(self._asked[self._ask_pos] if self._ask_pos < len(self._asked) else "")
        self.input.moveCursor(self.input.textCursor().MoveOperation.End)

    def _busy(self, busy: bool):
        self.send_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.progress.setVisible(busy)

    def _on_clear(self):
        self._history = []
        self.chat.clear()
        set_status(self.status, READY, "idle")

    def _on_cancel(self):
        if self._worker is not None:
            self._worker.cancel()

    def _on_send(self):
        msg = self.input.toPlainText().strip()
        if not msg or not self.send_btn.isEnabled():
            return
        ok, status = venv_manager.get_venv_status()
        if not ok:
            set_status(self.status, status + " Open Savana → Setup first.", "error")
            return
        key, _ = self._key()
        if not key:
            set_status(self.status, "No API key: see the Model tab (there is a link to get one).", "error")
            return
        self._append("You", msg)
        self._asked.append(msg)
        self._ask_pos = len(self._asked)
        self.input.clear()
        req = {"message": msg, "history": list(self._history), "provider": self._provider(),
               "model": self._model_id() or None, "allow_run": self.allow_run.isChecked()}
        self._history.append({"role": "user", "text": msg})
        self._busy(True)
        set_status(self.status, "Thinking … (a step the assistant runs may take a while)", "busy")
        self._thread, self._worker = subprocess_worker.start(
            venv_manager.get_venv_python_path(), ["chat", "--workdir", settings.workdir()],
            lambda _line: None, self._on_answer, stdin_text=json.dumps(req),
            env=settings.worker_env(self._provider(), key))

    def _on_answer(self, ok, result):
        self._busy(False)
        self._worker = None
        if not ok:
            set_status(self.status, "Stopped." if result == "Cancelled." else "The assistant failed.", "error")
            self._append("Savana", str(result))
            return
        answer = result.get("answer") or result.get("error") or "(no answer)"
        self._history.append({"role": "assistant", "text": answer})
        note = []
        if result.get("tools"):
            note.append("used: " + ", ".join(result["tools"]))
        if result.get("cancelled"):
            note.append("not allowed to run: " + ", ".join(result["cancelled"]) + " (tick 'Allow it to run steps')")
        self._append("Savana", answer, "; ".join(note))
        for lyr in result.get("layers", []):
            layers.add_tile_layer(lyr["url"], lyr["name"], "AI assistant")
        set_status(self.status, READY, "idle")

    # ------------------------------------------------------ export / import
    def _markdown(self) -> str:
        parts = ["# Savana AI assistant conversation\n"]
        for h in self._history:
            parts.append(f"## {'You' if h['role'] == 'user' else 'Savana'}\n\n{h['text']}\n")
        return "\n".join(parts)

    def _on_export(self):
        if not self._history:
            set_status(self.status, "Nothing to export yet.", "idle")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export conversation", "savana_chat.md", "Markdown (*.md)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._markdown())
            set_status(self.status, f"Saved {path}", "ok")

    def _on_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import conversation", "", "Markdown (*.md)")
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            text = f.read()
        turns = re.split(r"^## (You|Savana)\s*$", text, flags=re.M)[1:]
        self._on_clear()
        for who, body in zip(turns[0::2], turns[1::2]):
            body = body.strip()
            self._history.append({"role": "user" if who == "You" else "assistant", "text": body})
            self._append(who, body)
        set_status(self.status, f"Imported {len(self._history)} messages; you can continue the conversation.", "ok")

    def _on_copy(self):
        last = next((h["text"] for h in reversed(self._history) if h["role"] == "assistant"), "")
        if last:
            QApplication.clipboard().setText(last)
            set_status(self.status, "Last answer copied.", "ok")
