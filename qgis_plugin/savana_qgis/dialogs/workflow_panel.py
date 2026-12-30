"""Workflow panel: the numbered steps of a theme, with their method and inputs.

The panel is built from savana's theme registry (``python -m savana
catalogue``), so a new theme or add-on appears here without changes to the
plugin. Each step shows what it does, the method of the paper, what it
needs and what it produces; the form holds the paper's default values.
"""

from __future__ import annotations

import html
import json
import os

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core import layers, settings, venv_manager
from ..workers import subprocess_worker
from .ui_helpers import PanelScaffold, make_status_label, set_status

SESSION_FILE = "savana_session.json"


def _read_session(workdir: str) -> dict:
    try:
        with open(os.path.join(workdir, SESSION_FILE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


class WorkflowDockWidget(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("Savana - Workflow", parent)
        self.iface = iface
        self.setObjectName("SavanaWorkflowDock")
        self._themes: list = []
        self._step = None
        self._widgets: dict = {}
        self._thread = self._worker = None
        self._links: list = []

        sc = PanelScaffold("Savana workflow",
                           "Pick a theme and run its steps in order. Each step follows the method of the paper "
                           "named below; the defaults are the paper's settings.")
        sc.add_tab(self._build_steps_tab(), "Steps")
        log_tab = QWidget()
        lv = QVBoxLayout(log_tab)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        lv.addWidget(self.log)
        sc.add_tab(log_tab, "Log")
        self.progress = sc.progress
        self.setWidget(sc.finish())
        self.load_catalogue()

    # ------------------------------------------------------------------ UI
    def _build_steps_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        self.theme_combo.currentIndexChanged.connect(self._on_theme)
        top.addWidget(self.theme_combo, 1)
        reload_btn = QPushButton("Reload")
        reload_btn.setToolTip("Read the themes again (e.g. after installing an add-on)")
        reload_btn.clicked.connect(self.load_catalogue)
        top.addWidget(reload_btn)
        v.addLayout(top)
        self.theme_info = QLabel()
        self.theme_info.setWordWrap(True)
        v.addWidget(self.theme_info)
        self.workdir_label = QLabel()
        self.workdir_label.setWordWrap(True)
        self.workdir_label.setStyleSheet("color: gray;")
        v.addWidget(self.workdir_label)

        split = QSplitter(Qt.Orientation.Vertical)
        self.step_list = QListWidget()
        self.step_list.currentRowChanged.connect(self._on_step)
        split.addWidget(self.step_list)

        detail = QWidget()
        dv = QVBoxLayout(detail)
        self.step_text = QTextBrowser()
        self.step_text.setOpenExternalLinks(True)
        self.step_text.setMinimumHeight(120)
        dv.addWidget(self.step_text)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        dv.addWidget(self.form_host)
        row = QHBoxLayout()
        self.run_btn = QPushButton("Run step")
        self.run_btn.clicked.connect(self._on_run)
        row.addWidget(self.run_btn)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._on_cancel)
        row.addWidget(self.cancel_btn)
        defaults_btn = QPushButton("Paper defaults")
        defaults_btn.clicked.connect(lambda: self._on_step(self.step_list.currentRow()))
        row.addWidget(defaults_btn)
        dv.addLayout(row)
        row2 = QHBoxLayout()
        tasks_btn = QPushButton("Earth Engine tasks")
        tasks_btn.clicked.connect(self._on_tasks)
        row2.addWidget(tasks_btn)
        open_btn = QPushButton("Open outputs folder")
        open_btn.clicked.connect(self._on_open_outputs)
        row2.addWidget(open_btn)
        dv.addLayout(row2)
        self.status = make_status_label()
        dv.addWidget(self.status)
        self.result = QTextBrowser()
        self.result.setOpenLinks(False)
        self.result.anchorClicked.connect(self._on_link)
        dv.addWidget(self.result)
        split.addWidget(detail)
        split.setStretchFactor(1, 3)
        v.addWidget(split, 1)
        return w

    # ------------------------------------------------------------- helpers
    def _python(self) -> str:
        return venv_manager.get_venv_python_path()

    def _ready(self) -> bool:
        ok, msg = venv_manager.get_venv_status()
        if not ok:
            set_status(self.status, msg + " Open Savana → Setup first.", "error")
        return ok

    def _start(self, args, on_finished):
        self.progress.setVisible(True)
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self._thread, self._worker = subprocess_worker.start(
            self._python(), args, self.log.appendPlainText, on_finished, env=settings.worker_env())

    def _done(self):
        self.progress.setVisible(False)
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

    def _on_cancel(self):
        if self._worker is not None:
            self._worker.cancel()

    # ------------------------------------------------------------ catalogue
    def load_catalogue(self):
        self.workdir_label.setText(f"Study folder: {settings.workdir()}  (change it in Setup)")
        if not self._ready():
            return
        set_status(self.status, "Reading themes …", "busy")
        self._start(["catalogue"], self._on_catalogue)

    def _on_catalogue(self, ok, result):
        self._done()
        if not ok:
            set_status(self.status, f"Could not read the themes: {result}", "error")
            return
        self._themes = result.get("themes", [])
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()
        for t in self._themes:
            self.theme_combo.addItem(t["title"], t["id"])
        self.theme_combo.blockSignals(False)
        set_status(self.status, "", "idle")
        self._on_theme(0)

    def _theme(self):
        i = self.theme_combo.currentIndex()
        return self._themes[i] if 0 <= i < len(self._themes) else None

    def _on_theme(self, _i):
        t = self._theme()
        self.step_list.clear()
        if not t:
            return
        self.theme_info.setText(f"{html.escape(t['description'])}<br><i>{html.escape(t['reference'])}</i>")
        done = _read_session(settings.workdir()).get("results", {})
        for s in t["steps"]:
            mark = "✓ " if s["id"] in done else "   "
            item = QListWidgetItem(f"{mark}{s['number']}. {s['title']}")
            item.setToolTip(s["summary"])
            self.step_list.addItem(item)
        self.step_list.setCurrentRow(0)

    # ---------------------------------------------------------------- step
    def _on_step(self, row):
        t = self._theme()
        if not t or not (0 <= row < len(t["steps"])):
            return
        s = self._step = t["steps"][row]
        titles = {x["id"]: f"{x['number']}. {x['title']}" for x in t["steps"]}
        needs = ", ".join(titles.get(r, r) for r in s.get("requires", []))
        parts = [f"<h3>Step {s['number']}: {html.escape(s['title'])}</h3>",
                 f"<p>{html.escape(s['summary'])}</p>",
                 f"<p><b>Method.</b> {html.escape(s['method'])}</p>"]
        if needs:
            parts.append(f"<p><b>Needs:</b> {html.escape(needs)}</p>")
        if s.get("outputs"):
            parts.append(f"<p><b>Produces:</b> {html.escape(s['outputs'])}</p>")
        if s.get("long_running"):
            parts.append("<p><i>Starts Earth Engine export tasks that can take hours; the next step can run "
                         "once they have finished (button 'Earth Engine tasks').</i></p>")
        self.step_text.setHtml("".join(parts))
        self._build_form(s)

    def _build_form(self, step):
        while self.form.rowCount():
            self.form.removeRow(0)
        self._widgets = {}
        session = _read_session(settings.workdir())
        for p in step["params"]:
            kind, val = p["kind"], p["default"]
            if step["id"].endswith(".study_area") and session.get(p["name"]):
                val = session[p["name"]]
            if kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(val))
            elif kind == "int":
                w = QSpinBox()
                w.setRange(-1_000_000, 10_000_000)
                w.setValue(int(val or 0))
            elif kind == "float":
                w = QDoubleSpinBox()
                w.setDecimals(3)
                w.setRange(-1e9, 1e9)
                w.setSingleStep(0.05)
                w.setValue(float(val or 0))
            elif kind == "choice":
                w = QComboBox()
                for c in p.get("choices", []):
                    w.addItem(str(c), c)
                idx = w.findData(val)
                w.setCurrentIndex(max(idx, 0))
            elif kind == "years":
                w = QLineEdit(", ".join(str(y) for y in (val or [])))
            elif kind == "file":
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                edit = QLineEdit(str(val or ""))
                h.addWidget(edit)
                for text, folder in (("File…", False), ("Folder…", True)):
                    btn = QPushButton(text)
                    btn.clicked.connect(lambda _=False, e=edit, f=folder: self._browse(e, f))
                    h.addWidget(btn)
                w.edit = edit
            else:
                w = QLineEdit(str(val or ""))
            tip = p.get("help") or ""
            w.setToolTip(tip)
            label = QLabel(p["label"])
            label.setToolTip(tip)
            self.form.addRow(label, w)
            self._widgets[p["name"]] = (kind, w)

    def _browse(self, edit, folder=False):
        start = edit.text() or os.path.join(settings.workdir(), "outputs")
        if folder:
            path = QFileDialog.getExistingDirectory(self, "Choose a folder", start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Choose a file", start)
        if path:
            edit.setText(path)

    def _values(self) -> dict:
        out = {}
        for name, (kind, w) in self._widgets.items():
            if kind == "bool":
                out[name] = w.isChecked()
            elif kind in ("int", "float"):
                out[name] = w.value()
            elif kind == "choice":
                out[name] = w.currentData()
            elif kind == "years":
                out[name] = [int(x) for x in w.text().replace(";", ",").split(",") if x.strip()]
            elif kind == "file":
                out[name] = w.edit.text().strip()
            else:
                out[name] = w.text().strip()
        return out

    # ----------------------------------------------------------------- run
    def _on_run(self):
        if not self._step or not self._ready():
            return
        try:
            params = self._values()
        except ValueError:
            set_status(self.status, "Years must be numbers separated by commas.", "error")
            return
        if self._step.get("earth_engine") and not settings.ee_project():
            set_status(self.status, "Set the Earth Engine project in Setup first.", "error")
            return
        if self._step.get("long_running"):
            ok = QMessageBox.question(self, "Savana", "This step starts Earth Engine tasks that may run for hours "
                                      "in your Earth Engine account. Continue?")
            if ok != QMessageBox.StandardButton.Yes:
                return
        wd = settings.workdir()
        os.makedirs(wd, exist_ok=True)
        set_status(self.status, f"Running step {self._step['number']} …", "busy")
        self.log.appendPlainText(f"\n=== {self._step['id']} {json.dumps(params)}")
        self._start(["run", self._step["id"], "--workdir", wd, "--params", json.dumps(params)], self._on_result)

    def _on_result(self, ok, result):
        self._done()
        if not ok:
            set_status(self.status, "The step failed (details below and in the Log tab).", "error")
            self.result.setPlainText(str(result))
            return
        set_status(self.status, f"Step {self._step['number']} done.", "ok")
        sub = f"{self._step['number']}. {self._step['title']}"
        added = [lyr["name"] for lyr in result.get("layers", []) if layers.add_tile_layer(lyr["url"], lyr["name"], sub)]
        parts = [f"<p>{html.escape(result.get('message', '')).replace(chr(10), '<br>')}</p>"]
        if added:
            parts.append("<p><b>Map layers added</b> (Earth Engine previews, refresh by running again): "
                         + html.escape(", ".join(added)) + "</p>")
        self._links = []

        def link(kind, path, text):
            self._links.append((kind, path))
            return f'<a href="savana:{len(self._links) - 1}">{html.escape(text)}</a>'

        vectors = result.get("vectors", {})
        shown = [n for n, path in vectors.items() if layers.add_vector(path, n, sub)]
        if shown:
            parts.append("<p><b>Point layers added:</b> " + html.escape(", ".join(shown)) + "</p>")
        tables = result.get("tables", {})
        if tables:
            parts.append("<p><b>Tables</b> (added to the project as tables without geometry):<br>" + "<br>".join(
                f"{html.escape(k)}: {link('table', v, 'add to project')} · {link('file', v, 'open')} · "
                f"{link('folder', v, 'show in folder')}" for k, v in tables.items()) + "</p>")
        files = result.get("files", {})
        if files:
            parts.append("<p><b>Files:</b><br>" + "<br>".join(
                f"{link('file', v, os.path.basename(v))} · {link('folder', v, 'show in folder')}"
                for v in files.values()) + "</p>")
        tasks = result.get("tasks", [])
        if tasks:
            parts.append("<p><b>Earth Engine tasks started:</b><br>" + "<br>".join(
                html.escape(f"{t.get('description')} → {t.get('target')}") for t in tasks) + "</p>")
        self.result.setHtml("".join(parts))
        self._on_theme(self.theme_combo.currentIndex())
        row = next((i for i, s in enumerate(self._theme()["steps"]) if s["id"] == self._step["id"]), 0)
        self.step_list.setCurrentRow(row)

    def _on_link(self, url: QUrl):
        # Links carry an index, not the path: Windows paths do not survive as URLs.
        try:
            kind, path = self._links[int(url.toString().split(":", 1)[1])]
        except (ValueError, IndexError, AttributeError):
            return
        if kind == "table":
            ok = layers.add_table(path, subgroup="Tables")
            set_status(self.status, f"Added table {os.path.basename(path)} (Layers → Savana → Tables; open its "
                       "attribute table)." if ok else f"Could not add {path}", "ok" if ok else "error")
        elif kind == "file":
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif kind == "folder":
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def _on_tasks(self):
        if not self._ready():
            return
        set_status(self.status, "Asking Earth Engine …", "busy")
        self._start(["tasks", "--workdir", settings.workdir()], self._on_tasks_result)

    def _on_tasks_result(self, ok, result):
        self._done()
        if not ok:
            set_status(self.status, str(result), "error")
            return
        rows = result.get("tasks", [])
        set_status(self.status, f"{len(rows)} task(s).", "ok")
        body = "<br>".join(html.escape(f"{t.get('description', t.get('id'))}: {t.get('state')} "
                                       f"{t.get('error_message') or ''}") for t in rows)
        self.result.setHtml("<p><b>Earth Engine tasks</b></p>" + (body or "No tasks started from this study yet."))

    def _on_open_outputs(self):
        path = os.path.join(settings.workdir(), "outputs")
        os.makedirs(path, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
