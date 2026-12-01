"""PIN gate for the kiosk admin panel."""

from __future__ import annotations

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.admin_pin import AdminPinStore, PinAuth, PinFormatError
from src.database import DatabaseError

from . import theme
from .i18n import tr


class PinDialog(QDialog):
    """Unlock with six digits, or create the first PIN on a new installation."""

    def __init__(
        self,
        store: AdminPinStore,
        parent: QWidget | None = None,
        language: str = "id",
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._language = language
        self._setup = not store.exists
        self.setWindowTitle(tr("pin.unlock_title", self._language))
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumWidth(380)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel(
            tr("pin.create_title" if self._setup else "pin.unlock_title", self._language)
        )
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 22px;")
        root.addWidget(title)
        hint = QLabel(
            tr(
                "pin.create_hint" if self._setup else "pin.unlock_hint",
                self._language,
            )
        )
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self._pin = self._pin_field(
            tr("pin.new" if self._setup else "pin.label", self._language)
        )
        root.addWidget(self._pin)
        self._confirm = (
            self._pin_field(tr("pin.confirm", self._language)) if self._setup else None
        )
        if self._confirm is not None:
            root.addWidget(self._confirm)

        root.addLayout(self._keypad())

        self._message = QLabel()
        self._message.setObjectName("KioskDetail")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = QPushButton(tr("common.cancel", self._language))
        cancel.setObjectName("ToolButton")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        submit = QPushButton(
            tr("pin.save" if self._setup else "pin.unlock", self._language)
        )
        submit.setObjectName("ToolPrimary")
        submit.clicked.connect(self._submit)
        actions.addWidget(submit)
        theme.equalise(cancel, submit)
        root.addLayout(actions)

        self._pin.setFocus()

    def _say(self, text: str, tone: str = "neutral") -> None:
        self._message.setText(text)
        theme.apply_tone(self._message, tone)

    def _pin_field(self, placeholder: str) -> QLineEdit:
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        field.setMaxLength(6)
        field.setPlaceholderText(placeholder)
        field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        field.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,6}")))
        field.setInputMethodHints(
            Qt.InputMethodHint.ImhDigitsOnly | Qt.InputMethodHint.ImhHiddenText
        )
        field.setAccessibleName(placeholder)
        return field

    def _keypad(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, digit in enumerate("123456789", start=1):
            button = self._key_button(digit)
            button.clicked.connect(lambda _=False, value=digit: self._append(value))
            grid.addWidget(button, (index - 1) // 3, (index - 1) % 3)
        clear = self._key_button(tr("pin.clear", self._language))
        clear.clicked.connect(self._clear)
        grid.addWidget(clear, 3, 0)
        zero = self._key_button("0")
        zero.clicked.connect(lambda: self._append("0"))
        grid.addWidget(zero, 3, 1)
        ok = self._key_button(tr("pin.ok", self._language))
        ok.clicked.connect(self._submit)
        grid.addWidget(ok, 3, 2)
        return grid

    def _key_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("PinKey")
        return button

    def _focused_field(self) -> QLineEdit:
        widget = self.focusWidget()
        return widget if isinstance(widget, QLineEdit) else self._pin

    def _append(self, digit: str) -> None:
        field = self._focused_field()
        if len(field.text()) < 6:
            field.setText(field.text() + digit)

    def _clear(self) -> None:
        self._focused_field().clear()

    def _submit(self) -> None:
        if self._setup:
            pin = self._pin.text()
            if pin != (self._confirm.text() if self._confirm else ""):
                self._say(tr("pin.mismatch", self._language), "warning")
                return
            try:
                self._store.set_pin(pin)
            except (PinFormatError, DatabaseError) as exc:
                self._say(str(exc), "danger")
                return
            self.accept()
            return
        result = self._store.verify(self._pin.text())
        if result is PinAuth.OK:
            self.accept()
            return
        if result is PinAuth.LOCKED:
            remaining = max(1, int(self._store.locked_for()) + 1)
            self._say(
                tr("pin.locked", self._language, seconds=remaining), "warning"
            )
        elif result is PinAuth.NOT_SET:
            self._say(tr("pin.not_set", self._language), "warning")
        elif result is PinAuth.CORRUPT:
            self._say(tr("pin.corrupt", self._language), "danger")
        else:
            self._say(tr("pin.wrong", self._language), "danger")
        self._pin.clear()
        self._pin.setFocus()
