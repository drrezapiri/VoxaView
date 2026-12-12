# Copyright (c) 2026 Reza Piri.
"""Load one Qt 6 binding for the workstation."""
from __future__ import annotations

import os
import sys

QT_BINDING = ""
QT_BINDING_VERSION = ""


def _requested_binding() -> str:
    value = os.environ.get("VOXAVIEW_QT_BINDING", "auto").strip().lower()
    if value in {"pyside6", "pyside"}:
        return "PySide6"
    if value in {"pyqt6", "pyqt"}:
        return "PyQt6"
    if value not in {"auto", ""}:
        raise ImportError("Unsupported VOXAVIEW_QT_BINDING. Choose PySide6 or PyQt6.")
    return "auto"


def _prefer_pyside() -> bool:
    requested = _requested_binding()
    if requested == "PySide6":
        return True
    if requested == "PyQt6":
        return False

    # Never mix bindings inside one Python process. If one binding is already
    # imported, follow that binding. This keeps current v307/v308 safe while
    # helper modules are gradually migrated.
    if "PySide6" in sys.modules:
        return True
    if "PyQt6" in sys.modules:
        return False

    # Default migration direction when no binding has been loaded yet.
    return True


def _load_binding(prefer_pyside: bool):
    global QT_BINDING, QT_BINDING_VERSION
    if prefer_pyside:
        import PySide6 as binding_package
        from PySide6 import QtCore, QtGui, QtWidgets
        signal = QtCore.Signal
        slot = QtCore.Slot
        prop = QtCore.Property
        QT_BINDING = "PySide6"
    else:
        import PyQt6 as binding_package
        from PyQt6 import QtCore, QtGui, QtWidgets
        signal = QtCore.pyqtSignal
        slot = QtCore.pyqtSlot
        prop = QtCore.pyqtProperty
        QT_BINDING = "PyQt6"
    QT_BINDING_VERSION = getattr(binding_package, "__version__", "")
    return binding_package, QtCore, QtGui, QtWidgets, signal, slot, prop


requested = _requested_binding()
loaded = [name for name in ("PySide6", "PyQt6") if name in sys.modules]
if len(loaded) > 1 or (loaded and requested not in ("auto", loaded[0])):
    raise ImportError("Conflicting Qt bindings in the current Python process.")
try:
    _binding_package, QtCore, QtGui, QtWidgets, Signal, Slot, Property = _load_binding(_prefer_pyside())
except ImportError as error:
    if requested != "auto" or loaded or "PySide6" in sys.modules:
        raise ImportError("The selected Qt 6 binding could not be loaded.") from error
    try:
        _binding_package, QtCore, QtGui, QtWidgets, Signal, Slot, Property = _load_binding(False)
    except ImportError as fallback_error:
        raise ImportError("Install VoxaView with its Qt 6 runtime to launch the workstation.") from fallback_error

def binding_summary() -> str:
    """Return a compact human-readable Qt binding summary."""

    if QT_BINDING_VERSION:
        return f"{QT_BINDING} {QT_BINDING_VERSION}"
    return QT_BINDING


__all__ = [
    "QT_BINDING",
    "QT_BINDING_VERSION",
    "QtCore",
    "QtGui",
    "QtWidgets",
    "Signal",
    "Slot",
    "Property",
    "binding_summary",
]

for _module in (QtCore, QtGui, QtWidgets):
    for _name in dir(_module):
        if _name.startswith("_"):
            continue
        if _name not in globals():
            globals()[_name] = getattr(_module, _name)
        if _name not in __all__:
            __all__.append(_name)

del _module, _name, _binding_package
