"""Start the local account gate and authenticated workstation."""
import sys

from voxaview import __version__
from .diagnostics import DiagnosticLog, diagnostic_hooks
from .icons import create_medical_imaging_app_icon
from .main_window import Workstation
from .qt import QApplication, QDialog, QMessageBox
from .session import LocalAuthManager, VoxaViewAuthDialog
from .splash import (VoxaViewSplashScreen, center_voxaview_splash,
                     create_fallback_voxaview_splash_pixmap, scale_voxaview_splash_pixmap)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("VoxaView")
    app.setApplicationDisplayName("VoxaView")
    app.setOrganizationName("VoxaView")
    app.setWindowIcon(create_medical_imaging_app_icon())
    try:
        manager = LocalAuthManager()
        log = DiagnosticLog(manager.auth_root.parent / "Logs")
        manager.has_users()
    except (OSError, RuntimeError, ValueError):
        QMessageBox.critical(None, "VoxaView Sign In",
                             "The local account or log directory could not be opened.")
        return 1
    with diagnostic_hooks(log):
        dialog = VoxaViewAuthDialog(manager, __version__)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0
        username = dialog.authenticated_username
        app.setProperty("voxaview_authenticated_user", username)
        dialog.deleteLater()
        splash = VoxaViewSplashScreen(scale_voxaview_splash_pixmap(create_fallback_voxaview_splash_pixmap()))
        center_voxaview_splash(splash)
        splash.show()
        splash.set_status("Preparing workspace...")
        app.processEvents()
        viewer = Workstation(manager, username, log)
        viewer.show()
        splash.finish(viewer)
        log.append("INFO", "Workspace opened.", source="Session")
        return app.exec()
