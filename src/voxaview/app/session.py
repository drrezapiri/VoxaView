# Copyright (c) 2026 Reza Piri.
"""Local authentication support for VoxaView.

This module intentionally implements a local-only account gate. Passwords are
never stored as plaintext. The account database lives under the user's local
VoxaView application-data directory and uses PBKDF2-HMAC-SHA256 with a unique
salt per account.

The login window is deliberately split into a large visual/branding area and a
compact credential panel. The visual side can later receive a custom image,
logo, gradient, or animation without changing authentication storage.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .qt import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPainter,
    QPixmap,
    QPushButton,
    Qt,
    QVBoxLayout,
    QWidget,
)


AUTH_SCHEMA_VERSION = 1
PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16
REMEMBER_TOKEN_BYTES = 32


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _default_auth_root() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    if local_appdata:
        return Path(local_appdata) / "VoxaView" / "Auth"
    return Path.home() / ".voxaview" / "Auth"


def _normalize_username(username: str) -> str:
    return str(username or "").strip().casefold()


def _display_username(username: str) -> str:
    return str(username or "").strip()


class LocalAuthManager:
    """Small local account database for the current Windows/user profile."""

    def __init__(self, auth_root: str | os.PathLike | None = None):
        self.auth_root = Path(auth_root) if auth_root is not None else _default_auth_root()
        self.auth_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.database_path = self.auth_root / "users.json"
        self.session_path = self.auth_root / "remembered_session.json"

    def _empty_database(self) -> dict:
        return {
            "schema_version": AUTH_SCHEMA_VERSION,
            "users": {},
            "last_username": "",
        }

    def _load(self) -> dict:
        if not self.database_path.exists():
            return self._empty_database()
        try:
            data = json.loads(self.database_path.read_text(encoding="utf-8"))
        except Exception as error:
            raise RuntimeError(f"VoxaView account database could not be read: {error}") from error
        if not isinstance(data, dict):
            raise RuntimeError("VoxaView account database is invalid.")
        if int(data.get("schema_version", 0) or 0) != AUTH_SCHEMA_VERSION:
            raise RuntimeError("VoxaView account database uses an unsupported schema version.")
        users = data.get("users", {})
        if not isinstance(users, dict):
            raise RuntimeError("VoxaView account database has an invalid users section.")
        data.setdefault("last_username", "")
        return data

    def _atomic_json_write(self, path: Path, data: dict) -> None:
        self.auth_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=path.stem + "_",
            suffix=".json.tmp",
            dir=str(self.auth_root),
            delete=False,
        )
        temp_path = Path(handle.name)
        try:
            with handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            try:
                os.chmod(temp_path, 0o600)
            except Exception:
                pass
            os.replace(temp_path, path)
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
        finally:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except Exception:
                pass

    def _save(self, data: dict) -> None:
        self._atomic_json_write(self.database_path, data)

    @staticmethod
    def _derive(password: str, salt: bytes, iterations: int) -> bytes:
        return hashlib.pbkdf2_hmac(
            "sha256",
            str(password).encode("utf-8"),
            salt,
            int(iterations),
            dklen=32,
        )

    def has_users(self) -> bool:
        return bool(self._load().get("users", {}))

    def usernames(self) -> list[str]:
        data = self._load()
        result = []
        for record in data.get("users", {}).values():
            name = str(record.get("username", "") or "").strip()
            if name:
                result.append(name)
        return sorted(result, key=str.casefold)

    def last_username(self) -> str:
        return str(self._load().get("last_username", "") or "")

    def create_user(self, username: str, password: str) -> str:
        display_name = _display_username(username)
        normalized = _normalize_username(username)
        if not normalized:
            raise ValueError("Enter a username.")
        if len(display_name) > 64:
            raise ValueError("Username must be 64 characters or fewer.")
        if any(ch in display_name for ch in "\r\n\t"):
            raise ValueError("Username contains unsupported characters.")

        # Deliberately no password-length or complexity requirement at this
        # development stage. Even an empty password is accepted if the user
        # explicitly chooses it; the value is still salted and hashed.
        password = str(password)

        data = self._load()
        users = data.setdefault("users", {})
        if normalized in users:
            raise ValueError("That username already exists.")

        salt = secrets.token_bytes(SALT_BYTES)
        password_hash = self._derive(password, salt, PBKDF2_ITERATIONS)
        users[normalized] = {
            "username": display_name,
            "password_scheme": "pbkdf2_hmac_sha256",
            "iterations": PBKDF2_ITERATIONS,
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "hash_b64": base64.b64encode(password_hash).decode("ascii"),
            "created_at": _utc_now_iso(),
            "last_login_at": "",
            "enabled": True,
        }
        data["last_username"] = display_name
        self._save(data)
        return display_name

    def authenticate(self, username: str, password: str) -> str | None:
        normalized = _normalize_username(username)
        if not normalized:
            return None
        data = self._load()
        record = data.get("users", {}).get(normalized)
        if not isinstance(record, dict) or not bool(record.get("enabled", True)):
            return None
        try:
            salt = base64.b64decode(record["salt_b64"], validate=True)
            expected = base64.b64decode(record["hash_b64"], validate=True)
            iterations = int(record.get("iterations", PBKDF2_ITERATIONS))
            candidate = self._derive(password, salt, iterations)
        except Exception:
            return None
        if not hmac.compare_digest(candidate, expected):
            return None

        display_name = str(record.get("username", username) or username).strip()
        record["last_login_at"] = _utc_now_iso()
        data["last_username"] = display_name
        self._save(data)
        return display_name

    def remember_user(self, username: str) -> None:
        """Create a random local sign-in token; the password is never cached."""
        normalized = _normalize_username(username)
        data = self._load()
        record = data.get("users", {}).get(normalized)
        if not isinstance(record, dict) or not bool(record.get("enabled", True)):
            raise ValueError("Cannot remember an unknown or disabled user.")

        token = secrets.token_bytes(REMEMBER_TOKEN_BYTES)
        token_hash = hashlib.sha256(token).digest()
        record["remember_token_hash_b64"] = base64.b64encode(token_hash).decode("ascii")
        record["remembered_at"] = _utc_now_iso()
        self._save(data)

        self._atomic_json_write(
            self.session_path,
            {
                "schema_version": 1,
                "username": normalized,
                "token_b64": base64.b64encode(token).decode("ascii"),
                "created_at": _utc_now_iso(),
            },
        )

    def clear_remembered_session(self) -> None:
        """Remove automatic local sign-in without touching the user account."""
        try:
            if self.session_path.exists():
                self.session_path.unlink()
        except Exception:
            pass

        try:
            data = self._load()
            changed = False
            for record in data.get("users", {}).values():
                if not isinstance(record, dict):
                    continue
                if "remember_token_hash_b64" in record:
                    record.pop("remember_token_hash_b64", None)
                    record.pop("remembered_at", None)
                    changed = True
            if changed:
                self._save(data)
        except Exception:
            pass

    def authenticate_remembered_session(self) -> str | None:
        """Return the remembered local user when the device token is valid."""
        if not self.session_path.exists():
            return None
        try:
            session = json.loads(self.session_path.read_text(encoding="utf-8"))
            normalized = _normalize_username(session.get("username", ""))
            token = base64.b64decode(session.get("token_b64", ""), validate=True)
            if not normalized or not token:
                raise ValueError("Invalid remembered-session data")

            data = self._load()
            record = data.get("users", {}).get(normalized)
            if not isinstance(record, dict) or not bool(record.get("enabled", True)):
                raise ValueError("Remembered user is unavailable")

            expected = base64.b64decode(
                record.get("remember_token_hash_b64", ""),
                validate=True,
            )
            candidate = hashlib.sha256(token).digest()
            if not hmac.compare_digest(candidate, expected):
                raise ValueError("Remembered sign-in token does not match")

            display_name = str(record.get("username", normalized) or normalized).strip()
            record["last_login_at"] = _utc_now_iso()
            data["last_username"] = display_name
            self._save(data)
            return display_name
        except Exception:
            try:
                if self.session_path.exists():
                    self.session_path.unlink()
            except Exception:
                pass
            return None


class _AuthBackgroundWidget(QWidget):
    """Paint the repository login artwork edge-to-edge behind the live controls."""

    BACKGROUND_RELATIVE_PATH = Path("assets") / "piriview_login_background_v307.png"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("authBackground")
        self._background_pixmap = QPixmap()
        self._scaled_background = QPixmap()
        self._background_path = self._resolve_background_path()
        if self._background_path is not None:
            self._background_pixmap.load(str(self._background_path))

    @classmethod
    def _resolve_background_path(cls):
        candidate = Path(__file__).parent / cls.BACKGROUND_RELATIVE_PATH
        return candidate if candidate.is_file() else None

    @property
    def background_pixmap(self):
        return self._background_pixmap

    @property
    def background_path(self):
        return self._background_path

    def _refresh_scaled_background(self):
        if self._background_pixmap.isNull() or self.width() <= 0 or self.height() <= 0:
            self._scaled_background = QPixmap()
            return
        self._scaled_background = self._background_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )

    def resizeEvent(self, event):
        self._refresh_scaled_background()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        if self._scaled_background.isNull():
            self._refresh_scaled_background()
        pixmap = self._scaled_background
        if pixmap.isNull():
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            return
        source_x = max(0, (pixmap.width() - self.width()) // 2)
        source_y = max(0, (pixmap.height() - self.height()) // 2)
        painter.drawPixmap(
            0,
            0,
            self.width(),
            self.height(),
            pixmap,
            source_x,
            source_y,
            self.width(),
            self.height(),
        )


class VoxaViewAuthDialog(QDialog):
    """First-run account creation and subsequent local login dialog."""

    def __init__(self, manager: LocalAuthManager, app_version: str = "", parent=None):
        super().__init__(parent)
        self.manager = manager
        self.app_version = str(app_version or "")
        self.authenticated_username = ""
        self.first_run = not manager.has_users()

        self.setObjectName("VoxaViewAuthDialog")
        self.setWindowTitle("VoxaView — Create Account" if self.first_run else "VoxaView — Sign In")
        self.setModal(True)
        self.resize(1040, 620)
        self.setMinimumSize(820, 520)

        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        self.auth_background = _AuthBackgroundWidget(self)
        shell.addWidget(self.auth_background)

        # v307: the user-supplied PNG background in assets/ spans the complete
        # authentication window. The live credential card remains translucent
        # on the right so the selected background stays visible behind it.
        overlay = QHBoxLayout(self.auth_background)
        overlay.setContentsMargins(38, 34, 38, 34)
        overlay.setSpacing(0)
        overlay.addStretch(3)

        credential_panel = QFrame(self.auth_background)
        credential_panel.setObjectName("authCredentialPanel")
        credential_outer = QVBoxLayout(credential_panel)
        credential_outer.setContentsMargins(10, 8, 10, 8)
        credential_outer.setSpacing(0)
        credential_outer.addStretch(1)

        card = QFrame(credential_panel)
        card.setObjectName("authCard")
        card.setMaximumWidth(440)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 28, 30, 26)
        card_layout.setSpacing(11)

        title = QLabel("Create account" if self.first_run else "Sign in")
        title.setObjectName("authTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        card_layout.addWidget(title)

        subtitle_text = (
            "Create the first local VoxaView account"
            if self.first_run
            else "Access your VoxaView workspace"
        )
        subtitle = QLabel(subtitle_text)
        subtitle.setObjectName("authSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignLeft)
        subtitle.setWordWrap(True)
        card_layout.addWidget(subtitle)

        if self.app_version:
            version = QLabel(self.app_version)
            version.setObjectName("authVersion")
            version.setAlignment(Qt.AlignmentFlag.AlignLeft)
            card_layout.addWidget(version)

        card_layout.addSpacing(5)

        username_label = QLabel("Username")
        username_label.setObjectName("authFieldLabel")
        card_layout.addWidget(username_label)

        self.username_edit = QLineEdit()
        self.username_edit.setObjectName("authUsernameEdit")
        self.username_edit.setPlaceholderText("Enter your username")
        self.username_edit.setClearButtonEnabled(True)
        if not self.first_run:
            self.username_edit.setText(manager.last_username())
        card_layout.addWidget(self.username_edit)

        password_label = QLabel("Password")
        password_label.setObjectName("authFieldLabel")
        card_layout.addWidget(password_label)

        self.password_edit = QLineEdit()
        self.password_edit.setObjectName("authPasswordEdit")
        self.password_edit.setPlaceholderText("Enter your password")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        card_layout.addWidget(self.password_edit)

        self.confirm_edit = None
        if self.first_run:
            confirm_label = QLabel("Confirm password")
            confirm_label.setObjectName("authFieldLabel")
            card_layout.addWidget(confirm_label)
            self.confirm_edit = QLineEdit()
            self.confirm_edit.setObjectName("authConfirmEdit")
            self.confirm_edit.setPlaceholderText("Confirm your password")
            self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
            card_layout.addWidget(self.confirm_edit)

        show_password = QCheckBox("Show password")
        show_password.setObjectName("authShowPassword")
        show_password.toggled.connect(self._toggle_password_visibility)
        card_layout.addWidget(show_password)

        self.remember_checkbox = QCheckBox("Keep me signed in on this computer")
        self.remember_checkbox.setObjectName("authRemember")
        self.remember_checkbox.setChecked(True)
        self.remember_checkbox.setToolTip(
            "When enabled, VoxaView stores a random local sign-in token so you do not need to type the password at every launch."
        )
        card_layout.addWidget(self.remember_checkbox)

        self.message_label = QLabel("")
        self.message_label.setObjectName("authMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.message_label.hide()
        card_layout.addWidget(self.message_label)

        self.primary_button = QPushButton("Create Account" if self.first_run else "Sign in")
        self.primary_button.setObjectName("authPrimaryButton")
        self.primary_button.setDefault(True)
        self.primary_button.clicked.connect(self._submit)
        card_layout.addWidget(self.primary_button)

        cancel_row = QHBoxLayout()
        cancel_row.addStretch(1)
        cancel_button = QPushButton("Exit VoxaView")
        cancel_button.setObjectName("authCancelButton")
        cancel_button.clicked.connect(self.reject)
        cancel_row.addWidget(cancel_button)
        card_layout.addLayout(cancel_row)

        privacy = QLabel(
            "Local account only · Password is salted and hashed · Saved sign-in stores a random token, not your password"
        )
        privacy.setObjectName("authPrivacy")
        privacy.setAlignment(Qt.AlignmentFlag.AlignLeft)
        privacy.setWordWrap(True)
        card_layout.addWidget(privacy)

        credential_outer.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        credential_outer.addStretch(1)
        overlay.addWidget(credential_panel, 2)

        self.setStyleSheet(
            """
            QDialog#VoxaViewAuthDialog {
                background: #050e18;
            }
            QFrame#authCredentialPanel {
                background: transparent;
                border: none;
            }
            QFrame#authCard {
                background-color: rgba(7, 23, 40, 188);
                border: 1px solid rgba(103, 166, 220, 155);
                border-radius: 18px;
            }
            QLabel#authTitle {
                font-size: 29px;
                font-weight: 700;
                color: #f6fbff;
                background: transparent;
            }
            QLabel#authSubtitle {
                font-size: 13px;
                color: #b9d3ea;
                background: transparent;
            }
            QLabel#authFieldLabel {
                color: #edf5fb;
                font-size: 12px;
                font-weight: 600;
                background: transparent;
                padding-top: 3px;
            }
            QLabel#authVersion, QLabel#authPrivacy {
                color: #8fa9c0;
                font-size: 10px;
                background: transparent;
            }
            QLabel#authMessage {
                color: #ffb8b8;
                font-size: 12px;
                background: transparent;
            }
            QLineEdit {
                min-height: 42px;
                padding: 0 12px;
                border-radius: 8px;
                border: 1px solid rgba(116, 157, 194, 165);
                background-color: rgba(8, 25, 43, 158);
                color: #f5f9fc;
                selection-background-color: #238fea;
            }
            QLineEdit:hover {
                background-color: rgba(10, 31, 52, 175);
                border: 1px solid rgba(131, 179, 219, 190);
            }
            QLineEdit:focus {
                background-color: rgba(10, 33, 56, 190);
                border: 1px solid #43a9ff;
            }
            QPushButton#authPrimaryButton {
                min-height: 43px;
                border-radius: 8px;
                border: 1px solid #55b7ff;
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #2e9cff,
                    stop:1 #0878e8
                );
                color: white;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton#authPrimaryButton:hover {
                border: 1px solid #8bcfff;
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #48adff,
                    stop:1 #1587f3
                );
            }
            QPushButton#authPrimaryButton:pressed {
                background: #0874d9;
            }
            QPushButton#authCancelButton {
                border: none;
                background: transparent;
                color: #a9bdd0;
                padding: 5px 8px;
            }
            QPushButton#authCancelButton:hover {
                color: white;
            }
            QCheckBox {
                color: #c6d8e7;
                background: transparent;
                spacing: 7px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
            """
        )

        self.password_edit.returnPressed.connect(self._submit)
        if self.confirm_edit is not None:
            self.confirm_edit.returnPressed.connect(self._submit)

        if self.username_edit.text().strip():
            self.password_edit.setFocus()
        else:
            self.username_edit.setFocus()

    def exec(self):
        """Skip the dialog entirely when a valid remembered session exists."""
        if not self.first_run:
            try:
                remembered = self.manager.authenticate_remembered_session()
            except Exception:
                remembered = None
            if remembered:
                self.authenticated_username = remembered
                return QDialog.DialogCode.Accepted
        return super().exec()

    def _toggle_password_visibility(self, visible: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        self.password_edit.setEchoMode(mode)
        if self.confirm_edit is not None:
            self.confirm_edit.setEchoMode(mode)

    def _set_error(self, text: str) -> None:
        self.message_label.setText(str(text or ""))
        self.message_label.setVisible(bool(text))

    def _apply_remember_choice(self, username: str) -> None:
        if self.remember_checkbox.isChecked():
            self.manager.remember_user(username)
        else:
            self.manager.clear_remembered_session()

    def _submit(self) -> None:
        username = self.username_edit.text().strip()
        password = self.password_edit.text()
        self._set_error("")

        if self.first_run:
            confirmation = self.confirm_edit.text() if self.confirm_edit is not None else ""
            if password != confirmation:
                self._set_error("Passwords do not match.")
                return
            try:
                self.authenticated_username = self.manager.create_user(username, password)
                self._apply_remember_choice(self.authenticated_username)
            except Exception as error:
                self._set_error(str(error))
                return
            self.accept()
            return

        try:
            authenticated = self.manager.authenticate(username, password)
        except Exception as error:
            QMessageBox.critical(self, "VoxaView Sign In", str(error))
            return
        if not authenticated:
            self.password_edit.clear()
            self.password_edit.setFocus()
            self._set_error("Incorrect username or password.")
            return

        self.authenticated_username = authenticated
        try:
            self._apply_remember_choice(authenticated)
        except Exception as error:
            self._set_error(str(error))
            return
        self.accept()
