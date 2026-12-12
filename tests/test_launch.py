"""Launch python -m voxaview and drive its real event loop in a child process."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


DRIVER = '''
import atexit
import importlib.abc
import os
import sys
from pathlib import Path

class DenyModelRuntimes(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, *args):
        if fullname.split(".")[0] in {"torch", "tensorflow", "onnxruntime", "transformers", "monai"}:
            raise RuntimeError("AI runtime import attempted")
sys.meta_path.insert(0, DenyModelRuntimes())

from PySide6 import QtCore, QtWidgets
class DrivenApplication(QtWidgets.QApplication):
    def __init__(self, *args):
        super().__init__(*args)
        QtCore.QTimer.singleShot(0, self.drive_login)
    def drive_login(self):
        dlg=self.activeModalWidget()
        assert dlg is not None
        if os.environ["TEST_LOGIN_MODE"] == "cancel":
            dlg.reject()
            print("login cancelled",flush=True)
            return
        dlg.username_edit.setText("Synthetic")
        dlg.password_edit.setText("test-account")
        dlg.confirm_edit.setText("test-account")
        dlg._submit()
        QtCore.QTimer.singleShot(150, self.drive_window)
    def drive_window(self):
        wins=[w for w in self.topLevelWidgets() if w.isVisible() and hasattr(w,"open_paths")]
        if not wins:
            QtCore.QTimer.singleShot(75,self.drive_window)
            return
        assert wins[0].windowTitle()=="VoxaView"
        assert self.property("voxaview_authenticated_user")=="Synthetic"
        assert wins[0].image_widget.isVisible()
        wins[0].close()
        print("authenticated workstation closed",flush=True)
QtWidgets.QApplication=DrivenApplication
'''


class LaunchTests(unittest.TestCase):
    def run_entry(self, mode, marker):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            (base/"sitecustomize.py").write_text(textwrap.dedent(DRIVER))
            # The child uses the parent's source checkout for editable tests,
            # or its actual installed package when there is no source path.
            pp=os.pathsep.join(filter(None,(str(base),os.environ.get("PYTHONPATH",""))))
            env=dict(os.environ, PYTHONPATH=pp, LOCALAPPDATA=d,
                     XDG_CONFIG_HOME=d, TEST_LOGIN_MODE=mode, QT_QPA_PLATFORM="offscreen")
            result=subprocess.run([sys.executable,"-m","voxaview"],env=env,
                                  capture_output=True,text=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(marker,result.stdout)
            self.assertNotIn("Traceback",result.stderr)

    def test_authenticate_launch_and_exit(self):
        self.run_entry("create","authenticated workstation closed")

    def test_cancel_before_workstation(self):
        self.run_entry("cancel","login cancelled")

    def test_unsupported_binding_explained(self):
        result=subprocess.run([sys.executable,"-c","import voxaview.app.qt"],
            env=dict(os.environ,VOXAVIEW_QT_BINDING="invalid"),capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn("Unsupported VOXAVIEW_QT_BINDING",result.stderr)
