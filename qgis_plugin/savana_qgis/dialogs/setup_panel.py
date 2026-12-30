"""Setup panel: environment, Earth Engine and the study folder.

1. **Environment**: creates a separate Python environment and installs
   ``savana[rainfall,agent]`` in it (QGIS's own Python is left untouched).
2. **Earth Engine**: the Cloud project, a one-time browser sign-in and a test.
3. **Study folder**: where the session file, tables and figures of a study go.
"""

from __future__ import annotations

from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core import settings, venv_manager
from ..workers import subprocess_worker
from .ui_helpers import PanelScaffold, make_status_label, set_status


class SetupDockWidget(QDockWidget):
    """Dockable Setup panel."""

    def __init__(self, iface, parent=None):
        super().__init__("Savana - Setup", parent)
        self.iface = iface
        self.setObjectName("SavanaSetupDock")

        self._thread = None
        self._worker = None

        scaffold = PanelScaffold(
            title="Savana setup",
            subtitle=("Do 1–3 once. Then open the Workflow panel and follow the numbered steps of a theme."),
            link="https://github.com/desmond-lartey/savana",
        )

        env_tab = QWidget()
        env_v = QVBoxLayout(env_tab)
        env_v.addWidget(self._build_env_group())
        env_v.addWidget(self._build_ee_group())
        env_v.addWidget(self._build_study_group())
        env_v.addStretch(1)
        scaffold.add_tab(env_tab, "Setup")

        log_tab = QWidget()
        log_v = QVBoxLayout(log_tab)
        log_v.addWidget(QLabel("Log:"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        log_v.addWidget(self.log)
        scaffold.add_tab(log_tab, "Log")

        self.progress = scaffold.progress
        self.setWidget(scaffold.finish())

        self._refresh_status()

    # -- UI construction ------------------------------------------------

    def _build_env_group(self) -> QGroupBox:
        group = QGroupBox("1. Python environment")
        v = QVBoxLayout(group)

        self.env_status = make_status_label()
        v.addWidget(self.env_status)

        row = QHBoxLayout()
        self.install_btn = QPushButton("Install / Repair environment")
        self.install_btn.clicked.connect(self._on_install_clicked)
        row.addWidget(self.install_btn)

        self.remove_btn = QPushButton("Remove")
        self.remove_btn.clicked.connect(self._on_remove_clicked)
        row.addWidget(self.remove_btn)
        v.addLayout(row)

        # Developer option: install savana from a local source tree
        # (editable) instead of from PyPI, so repo edits reach the
        # plugin with no reinstall. Leave blank for a normal install.
        dev_row = QHBoxLayout()
        dev_row.addWidget(QLabel("Local source (dev):"))
        self.local_path_edit = QLineEdit()
        detected = venv_manager.detect_local_source()
        self.local_path_edit.setPlaceholderText(
            "blank = install from PyPI; or path to your savana repo"
        )
        self.local_path_edit.setText(venv_manager.get_local_source_path())
        if detected:
            self.local_path_edit.setToolTip(
                f"Auto-detected from the plugin's location: {detected}\n"
                "Clear this field and click Save to force a PyPI install instead."
            )
        dev_row.addWidget(self.local_path_edit)

        self.save_path_btn = QPushButton("Save")
        self.save_path_btn.clicked.connect(self._on_save_local_path)
        dev_row.addWidget(self.save_path_btn)
        v.addLayout(dev_row)

        return group

    def _on_save_local_path(self):
        path = self.local_path_edit.text().strip()
        venv_manager.set_local_source_path(path)
        if path:
            self._append_log(
                f"Local source set: {path}\n"
                "Click 'Install / Repair environment' to install it (editable)."
            )
        else:
            self._append_log("Local source cleared - installs will use PyPI.")

    def _build_ee_group(self) -> QGroupBox:
        group = QGroupBox("2. Google Earth Engine")
        v = QVBoxLayout(group)

        self.ee_status = make_status_label()
        v.addWidget(self.ee_status)

        row = QHBoxLayout()
        row.addWidget(QLabel("Project id:"))
        self.project_edit = QLineEdit()
        self.project_edit.setPlaceholderText("your-gcp-project-id")
        self.project_edit.setText(settings.ee_project())
        row.addWidget(self.project_edit)
        v.addLayout(row)

        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("Save project")
        self.save_btn.clicked.connect(self._on_save_project)
        btn_row.addWidget(self.save_btn)

        self.auth_btn = QPushButton("Sign in (browser)")
        self.auth_btn.clicked.connect(self._on_authenticate)
        btn_row.addWidget(self.auth_btn)

        self.test_btn = QPushButton("Test connection")
        self.test_btn.clicked.connect(self._on_test_connection)
        btn_row.addWidget(self.test_btn)
        v.addLayout(btn_row)

        return group

    def _build_study_group(self) -> QGroupBox:
        group = QGroupBox("3. Study folder")
        v = QVBoxLayout(group)
        v.addWidget(QLabel("Tables, figures and the session file of one study area are kept here."))
        row = QHBoxLayout()
        self.workdir_edit = QLineEdit(settings.workdir())
        row.addWidget(self.workdir_edit)
        browse = QPushButton("…")
        browse.clicked.connect(self._on_browse_workdir)
        row.addWidget(browse)
        save = QPushButton("Save")
        save.clicked.connect(self._on_save_workdir)
        row.addWidget(save)
        v.addLayout(row)
        return group

    def _on_browse_workdir(self):
        path = QFileDialog.getExistingDirectory(self, "Study folder", self.workdir_edit.text())
        if path:
            self.workdir_edit.setText(path)
            self._on_save_workdir()

    def _on_save_workdir(self):
        import os

        path = self.workdir_edit.text().strip()
        if path:
            os.makedirs(path, exist_ok=True)
            settings.put("workdir", path)
            self._append_log(f"Study folder: {path}")

    # -- status ---------------------------------------------------------

    def _refresh_status(self):
        ready, msg = venv_manager.get_venv_status()
        set_status(self.env_status, msg, "ok" if ready else "idle")
        project = settings.ee_project()
        set_status(self.ee_status, f"Earth Engine project: {project}" if project else
                   "No Earth Engine project yet: enter it, Save, then Sign in once.", "ok" if project else "idle")
        # EE actions only make sense once the env is installed.
        for b in (self.auth_btn, self.test_btn):
            b.setEnabled(ready)

    def _append_log(self, line: str):
        self.log.appendPlainText(line)

    def _set_busy(self, busy: bool):
        self.progress.setVisible(busy)
        for b in (
            self.install_btn,
            self.remove_btn,
            self.save_btn,
            self.save_path_btn,
            self.auth_btn,
            self.test_btn,
        ):
            b.setEnabled(not busy)
        if not busy:
            self._refresh_status()

    # -- environment actions -------------------------------------------

    def _on_install_clicked(self):
        self._append_log("Starting environment install...")
        self._set_busy(True)
        # venv_manager runs its own subprocesses internally; run the whole
        # create+install+verify on a worker thread so the UI stays live.
        from qgis.PyQt.QtCore import QObject, QThread, pyqtSignal

        class _InstallWorker(QObject):
            progress = pyqtSignal(str)
            finished = pyqtSignal(bool, str)

            def run(self):
                ok, msg = venv_manager.create_venv_and_install(
                    log_callback=lambda line: self.progress.emit(line)
                )
                self.finished.emit(ok, msg)

        self._thread = QThread()
        self._worker = _InstallWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._append_log)
        self._worker.finished.connect(self._on_install_finished)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _on_install_finished(self, ok: bool, msg: str):
        self._append_log(("SUCCESS: " if ok else "FAILED: ") + msg)
        self._set_busy(False)

    def _on_remove_clicked(self):
        ok, msg = venv_manager.remove_venv()
        self._append_log(msg)
        self._refresh_status()

    # -- Earth Engine actions ------------------------------------------

    def _on_save_project(self):
        project = self.project_edit.text().strip()
        if not project:
            self._append_log("Enter a project id before saving.")
            return
        settings.put("ee_project", project)
        self._append_log(f"Saved Earth Engine project: {project}")
        self._refresh_status()

    def _on_authenticate(self):
        self._append_log(
            "Launching Earth Engine authentication (check your browser)..."
        )
        self._run_ee(["auth", "--authenticate", "--project", self.project_edit.text().strip() or settings.ee_project()])

    def _on_test_connection(self):
        project = self.project_edit.text().strip() or settings.ee_project()
        if not project:
            self._append_log("Set a project id first.")
            return
        self._append_log(f"Testing Earth Engine connection for {project}...")
        self._run_ee(["auth", "--project", project])

    def _run_ee(self, args):
        self._set_busy(True)
        self._thread, self._worker = subprocess_worker.start(
            venv_manager.get_venv_python_path(), args, self._append_log, self._on_ee_finished,
            env=settings.worker_env())

    def _on_ee_finished(self, ok: bool, result):
        self._append_log("Earth Engine works with this project." if ok else f"FAILED: {result}")
        self._set_busy(False)
