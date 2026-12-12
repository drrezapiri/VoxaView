# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTimer,
    QVBoxLayout,
    Qt,
)

import glob
import warnings
from contextlib import contextmanager
from .qt import QtCore
import os
import sys
import threading
import subprocess
from datetime import datetime
from voxaview import __version__ as APP_VERSION

class DiagnosticLog:
    """Thread-safe in-memory + on-disk debug stream for the current session."""

    def __init__(self, directory):
        self._lock = threading.RLock()
        self._entries = []
        self._sequence = 0
        self._last_error_sequence = 0
        self._max_entries = 5000

        self.log_directory = str(directory)
        os.makedirs(directory, mode=0o700, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.log_path = os.path.join(
            self.log_directory,
            f"VoxaView_{timestamp}.log"
        )

        # Retain a bounded number of prior session logs so a long-running
        # development installation does not accumulate files indefinitely.
        try:
            prior_logs = sorted(
                glob.glob(os.path.join(self.log_directory, "VoxaView_*.log")),
                key=os.path.getmtime,
                reverse=True
            )
            for old_path in prior_logs[20:]:
                try:
                    os.remove(old_path)
                except Exception:
                    pass
        except Exception:
            pass

        self.append(
            "INFO",
            f"Debug session started for VoxaView {APP_VERSION}",
            source="VoxaView"
        )
        self.append(
            "INFO",
            f"Python {sys.version.split()[0]}",
            source="Runtime"
        )

    @property
    def last_sequence(self):
        with self._lock:
            return int(self._sequence)

    @property
    def last_error_sequence(self):
        with self._lock:
            return int(self._last_error_sequence)

    def append(self, level, message, source="VoxaView"):
        level = str(level or "INFO").upper()
        source = str(source or "VoxaView")
        message = str(message or "")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        lines = message.rstrip("\n").splitlines() or [""]
        entry_lines = [
            f"[{timestamp}] [{level}] [{source}] {lines[0]}"
        ]
        entry_lines.extend(
            f"    {line}" for line in lines[1:]
        )
        entry = "\n".join(entry_lines)

        with self._lock:
            self._sequence += 1
            sequence = int(self._sequence)
            self._entries.append((sequence, entry))
            if len(self._entries) > self._max_entries:
                self._entries = self._entries[-self._max_entries:]

            if level in {"ERROR", "CRITICAL", "FATAL"}:
                self._last_error_sequence = sequence

            try:
                with open(self.log_path, "a", encoding="utf-8") as handle:
                    handle.write(entry + "\n")
            except Exception:
                # Logging must never become a second application failure.
                pass

        return sequence

    def entries_after(self, sequence):
        with self._lock:
            return [
                (seq, entry)
                for seq, entry in self._entries
                if seq > int(sequence)
            ]

    def clear_console_history(self):
        """Clear only the live in-memory console; the disk log remains intact."""
        with self._lock:
            self._entries = []
        self.append(
            "INFO",
            "Live Debug Console history cleared (disk log preserved).",
            source="Debug"
        )

class VoxaViewDebugConsoleDialog(QDialog):
    """Live application debug console backed by the current session log."""

    def __init__(self, log, parent=None):
        super().__init__(parent)
        self.log = log
        self.setWindowTitle(f"VoxaView Debug Console — {APP_VERSION}")
        self.resize(1000, 600)
        self._last_sequence = 0

        layout = QVBoxLayout(self)

        intro = QLabel(
            "Live application diagnostics. Uncaught Python errors are shown "
            "here automatically and are also written to disk."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.log_path_label = QLabel(
            "Log file: " + self.log.log_path
        )
        self.log_path_label.setWordWrap(True)
        self.log_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self.log_path_label)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.NoWrap
        )
        self.console.setMaximumBlockCount(10000)
        self.console.setPlaceholderText(
            "No diagnostics have been recorded yet."
        )
        layout.addWidget(self.console, 1)

        button_row = QHBoxLayout()

        self.copy_button = QPushButton("Copy")
        self.copy_button.clicked.connect(self.copy_console)
        button_row.addWidget(self.copy_button)

        self.clear_button = QPushButton("Clear Console")
        self.clear_button.setToolTip(
            "Clear the live view only. The on-disk session log is preserved."
        )
        self.clear_button.clicked.connect(self.clear_console)
        button_row.addWidget(self.clear_button)

        self.open_log_folder_button = QPushButton("Open Log Folder")
        self.open_log_folder_button.clicked.connect(self.open_log_folder)
        button_row.addWidget(self.open_log_folder_button)

        button_row.addStretch()

        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        button_row.addWidget(close_button)

        layout.addLayout(button_row)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_console)
        self.refresh_timer.start(350)
        self.refresh_console()

    def refresh_console(self):
        entries = self.log.entries_after(self._last_sequence)
        if not entries:
            return

        scrollbar = self.console.verticalScrollBar()
        was_at_bottom = (
            scrollbar.value() >= scrollbar.maximum() - 4
        )

        for sequence, entry in entries:
            self.console.appendPlainText(entry)
            self._last_sequence = max(
                self._last_sequence,
                int(sequence)
            )

        if was_at_bottom:
            scrollbar.setValue(scrollbar.maximum())

    def copy_console(self):
        QApplication.clipboard().setText(
            self.console.toPlainText()
        )

    def clear_console(self):
        self.log.clear_console_history()
        self.console.clear()
        self._last_sequence = 0
        self.refresh_console()

    def open_log_folder(self):
        folder = self.log.log_directory
        try:
            if os.name == "nt":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as error:
            QMessageBox.warning(
                self,
                "Open Log Folder",
                "Could not open the log folder.\n\n"
                f"{folder}\n\n{error}"
            )


@contextmanager
def diagnostic_hooks(log):
    """Report categories only. Parser messages, traceback locals and paths may be identifying."""
    python_hook, thread_hook, warning_hook = sys.excepthook, threading.excepthook, warnings.showwarning

    def qt_message(kind, context, message):
        if kind in (QtCore.QtMsgType.QtCriticalMsg, QtCore.QtMsgType.QtFatalMsg):
            log.append("ERROR", "Qt reported a runtime error.", source="Qt")

    qt_hook = QtCore.qInstallMessageHandler(qt_message)
    try:
        sys.excepthook = lambda *exc: log.append("ERROR", "Unhandled application error.", source="Runtime")
        threading.excepthook = lambda exc: log.append("ERROR", "Unhandled worker error.", source="Runtime")
        warnings.showwarning = lambda *args, **kwargs: log.append("WARNING", "A runtime warning occurred.", source="Runtime")
        yield
    finally:
        QtCore.qInstallMessageHandler(qt_hook)
        sys.excepthook, threading.excepthook, warnings.showwarning = python_hook, thread_hook, warning_hook
