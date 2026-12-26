# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''ventana de inicio de sesión y pantalla de "conectando..."'''

import base64
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QMovie, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QComboBox, QLineEdit, QCheckBox, QPushButton,
                               QToolButton, QCompleter, QStyle, QSizePolicy)

import e3
import gui
import extension
from gui.base import stock
from gui.base.LoginBase import service_label, default_service

from . import utils
from .StatusButton import StatusButton

log = logging.getLogger('qt6ui.Login')


class LoginBaseUI(QWidget):
    '''los controles de la ventana (sin la lógica)

    Nota: en las clases que mezclan una de Qt con una de gui.base, la de
    gui.base va primero; si no, PySide6 llama a su __init__ sin argumentos.
    '''

    def __init__(self, callback, args=None):
        QWidget.__init__(self)
        self.dialog = extension.get_default('dialog')
        Avatar = extension.get_default('avatar')
        NiceBar = extension.get_default('nice bar')

        self.nicebar = NiceBar()
        self.avatar = Avatar(cell_dimension=96)

        # cuenta
        self.cmb_account = QComboBox()
        self.cmb_account.setEditable(True)
        self.cmb_account.setInsertPolicy(QComboBox.NoInsert)
        self.cmb_account.setToolTip(_('Account'))
        self.cmb_account.lineEdit().setPlaceholderText(_('Account'))
        self.cmb_account.setSizePolicy(QSizePolicy.Expanding,
                                       QSizePolicy.Fixed)
        self.forget_me = QToolButton()
        self.forget_me.setToolTip(_('Delete user'))
        self.forget_me.setIcon(self.style().standardIcon(
            QStyle.SP_DialogDiscardButton))
        self.forget_me.setAutoRaise(True)
        self.forget_me.setEnabled(False)

        # contraseña y estado
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setToolTip(_('Password'))
        self.txt_password.setPlaceholderText(_('Password'))
        self.txt_password.setEnabled(False)
        self.btn_status = StatusButton()
        self.btn_status.setToolTip(_('Status'))

        # red (servicio) y preferencias de conexión
        self.session_combo = QComboBox()
        self.session_combo.setToolTip(_('Choose your network'))
        self.session_combo.setSizePolicy(QSizePolicy.Expanding,
                                         QSizePolicy.Fixed)
        self.b_preferences = QToolButton()
        self.b_preferences.setToolTip(_('Preferences'))
        self.b_preferences.setIcon(self.style().standardIcon(
            QStyle.SP_FileDialogDetailedView))
        self.b_preferences.setAutoRaise(True)

        self.remember_account = QCheckBox(_('Remember me'))
        self.remember_password = QCheckBox(_('Remember password'))
        self.auto_login = QCheckBox(_('Auto-login'))
        for check in (self.remember_account, self.remember_password,
                      self.auto_login):
            check.setEnabled(False)

        self.b_connect = QPushButton(_('Connect'))
        self.b_connect.setEnabled(False)
        self.b_connect.setDefault(True)
        self.b_cancel = QPushButton(_('Cancel'))
        self.b_cancel.clicked.connect(self._on_cancel_clicked)

        self.throbber = QLabel()
        self.throbber.setAlignment(Qt.AlignCenter)
        self._throbber_movie = QMovie(gui.theme.image_theme.throbber)
        self.throbber.setMovie(self._throbber_movie)
        self._throbber_movie.start()
        self.label_timer = QLabel()
        self.label_timer.setAlignment(Qt.AlignCenter)

        def row(icon_path, *widgets):
            box = QHBoxLayout()
            box.setSpacing(6)
            icon = QLabel()
            icon.setFixedWidth(22)
            if icon_path:
                icon.setPixmap(utils.pixmap(icon_path, 18))
            box.addWidget(icon)
            for widget in widgets:
                box.addWidget(widget)
            return box

        entries = QVBoxLayout()
        entries.setSpacing(10)
        entries.addLayout(row(gui.theme.image_theme.user, self.cmb_account,
                              self.forget_me))
        entries.addLayout(row(gui.theme.image_theme.password,
                              self.txt_password, self.btn_status))
        entries.addLayout(row(gui.theme.image_theme.connect,
                              self.session_combo, self.b_preferences))

        checks = QVBoxLayout()
        checks.setSpacing(4)
        checks.addWidget(self.remember_account)
        checks.addWidget(self.remember_password)
        checks.addWidget(self.auto_login)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.b_connect)
        buttons.addWidget(self.b_cancel)

        center = QVBoxLayout()
        center.setContentsMargins(16, 8, 16, 8)
        center.addStretch(1)
        center.addWidget(self.avatar, 0, Qt.AlignHCenter)
        center.addStretch(1)
        center.addLayout(entries)
        center.addSpacing(8)
        center.addLayout(checks)
        center.addSpacing(12)
        center.addWidget(self.label_timer)
        center.addWidget(self.throbber)
        center.addLayout(buttons)
        center.addStretch(2)

        content = QWidget()
        content.setMaximumWidth(340)
        content.setLayout(center)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.nicebar)
        middle = QHBoxLayout()
        middle.addStretch(1)
        middle.addWidget(content, 3)
        middle.addStretch(1)
        layout.addLayout(middle, 1)

    def unsubscribe_signals(self):
        pass

    def _on_cancel_clicked(self, *args):
        pass

    def set_accels(self, parent, quit_cb):
        '''Ctrl+Q y Esc cierran'''
        for key in (QKeySequence('Ctrl+Q'), QKeySequence(Qt.Key_Escape)):
            shortcut = QShortcut(key, self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(quit_cb)

    def account_text(self):
        return self.cmb_account.currentText().strip()

    def set_account_text(self, text):
        self.cmb_account.setEditText(text)


class Login(gui.LoginBase, LoginBaseUI):
    '''ventana de inicio de sesión'''

    def __init__(self, callback, on_preferences_changed,
                 config, config_dir, config_path, proxy=None,
                 use_http=None, use_ipv6=None, session_id=None,
                 cancel_clicked=False, no_autologin=False):
        LoginBaseUI.__init__(self, callback)
        gui.LoginBase.__init__(self, callback, on_preferences_changed,
                               config, config_dir, config_path,
                               proxy, use_http, use_ipv6, session_id,
                               no_autologin)
        self.cancel_clicked = cancel_clicked
        self._filling = False

        account = self.config.get_or_set('last_logged_account', '')

        self.new_combo_session()
        self._reload_account_list()
        self._apply_service_hints()

        self.avatar.set_from_file(
            self.current_avatar_path(account.rpartition('|')[0]))

        self.nicebar.hide()
        self.throbber.hide()
        self.label_timer.hide()
        self.b_cancel.hide()

        self.b_connect.clicked.connect(self._on_connect_clicked)
        self.cmb_account.editTextChanged.connect(self._on_account_changed)
        self.cmb_account.lineEdit().returnPressed.connect(
            self._on_account_return)
        self.txt_password.textChanged.connect(self._on_password_changed)
        self.txt_password.returnPressed.connect(self._on_password_return)
        self.forget_me.clicked.connect(self._on_forget_me_clicked)
        self.remember_account.toggled.connect(
            self._on_remember_account_toggled)
        self.remember_password.toggled.connect(
            self._on_remember_password_toggled)
        self.auto_login.toggled.connect(self._on_auto_login_toggled)
        self.b_preferences.clicked.connect(self._on_preferences_selected)

        if account != '':
            self.set_account_text(account.rpartition('|')[0])
        else:
            self.set_account_text('')
            self._update_fields('')

    def check_autologin(self):
        '''si la cuenta tiene inicio automático, conectar'''
        if self.cancel_clicked:
            return
        account = self.config.get_or_set('last_logged_account', '')
        if account != '' and \
                int(self.config.d_remembers.get(account, 0)) == 3 and \
                self.service_available(account.rpartition('|')[2]):
            self.set_account_text(account.rpartition('|')[0])
            self.txt_password.setText(self.decode_password(account))
            if not self.no_autologin:
                QTimer.singleShot(0, self.do_connect)

    def _get_active_service(self):
        return self.session_combo.currentData()

    def _service_info(self):
        '''(servicio, clase de la sesión, datos del servicio) elegidos'''
        service = self._get_active_service()
        ext = self.service2id.get(service, (None, None))[1]
        data = getattr(ext, 'SERVICES', {}).get(service, {}) if ext else {}
        return service, ext, data

    def _password_optional(self):
        '''Telegram: la contraseña solo es la de verificación en dos
        pasos, se puede dejar vacía'''
        return bool(self._service_info()[2].get('password_optional'))

    def _apply_service_hints(self):
        '''textos de ayuda de Cuenta y Contraseña según el servicio'''
        service, ext, _data = self._service_info()
        hints = getattr(ext, 'login_hints', None)
        texts = list(hints(service)) if callable(hints) else []
        texts += [_('Account'), _('Password')][len(texts):]
        account_hint, password_hint = texts[0], texts[1]
        password_tip = texts[2] if len(texts) > 2 else password_hint
        self.cmb_account.lineEdit().setPlaceholderText(account_hint)
        self.cmb_account.setToolTip(account_hint)
        self.txt_password.setPlaceholderText(password_hint)
        self.txt_password.setToolTip(password_tip)
        # solo los estados que entiende el protocolo (Telegram: disponible
        # e invisible)
        self.btn_status.set_statuses(getattr(ext, 'STATUSES', None))
        self._update_connect_button()

    def _update_connect_button(self):
        has_password = self.txt_password.text() != ''
        has_account = self.account_text().strip() != ''
        self.b_connect.setEnabled(has_password or (
            self._password_optional() and has_account))

    def service_add_cb(self, s_name, service_name):
        self.session_combo.addItem(utils.icon(s_name),
                                   service_label(service_name), service_name)

    def new_combo_session(self):
        index = gui.LoginBase.new_combo_session(self, self.service_add_cb)
        self.session_combo.setCurrentIndex(index)
        self.session_combo.currentIndexChanged.connect(
            self._on_session_changed)

    def _on_session_changed(self, index):
        if self._filling:
            return
        service = self._get_active_service()
        if service is None:
            return
        self._apply_service_hints()
        ext = self.service2id[service][1]
        self._on_new_preferences(
            self.use_http, self.use_ipv6, self.proxy, service,
            ext.SERVICES[service]['host'], ext.SERVICES[service]['port'])

    def do_connect(self):
        '''conectar con lo que hay en los campos'''
        self.nicebar.empty_queue()
        user = self.account_text().lower()
        password = self.txt_password.text()
        if user == '' or (password == '' and not self._password_optional()):
            self.show_error(_('user or password fields are empty'))
            return
        account = e3.Account(user, password, self.btn_status.status,
                             self.server_host)
        self.config_account(account, self._get_active_service(),
                            self.remember_account.isChecked(),
                            self.remember_password.isChecked(),
                            self.auto_login.isChecked())
        account.uuid = self.account_uuid
        self.callback(account, self.session_id, self.proxy, self.use_http,
                      self.use_ipv6, self.server_host, self.server_port)

    def _on_account_changed(self, text):
        self._update_fields(text.strip())
        self._update_connect_button()

    def _on_account_return(self):
        self.nicebar.empty_queue()
        if self.txt_password.isEnabled() and not self.txt_password.text():
            self.txt_password.setFocus()
        else:
            self.do_connect()

    def _update_fields(self, account, from_preferences=False,
                       from_dialog=False):
        '''ajusta los demás campos según la cuenta escrita'''
        if from_dialog:
            return
        self._filling = True
        try:
            self._update_fields_inner(account, from_preferences)
        finally:
            self._filling = False

    def _update_fields_inner(self, account, from_preferences):
        self._clear_all()

        if self.txt_password.text() == '' and not self._password_optional():
            self.remember_password.setEnabled(False)
            self.auto_login.setEnabled(False)

        if account == '':
            self.remember_account.setEnabled(False)
            self.txt_password.setText('')
            self.txt_password.setEnabled(False)
            return

        self.remember_account.setEnabled(True)
        service = self.config.d_user_service.get(account,
                                                 default_service()[0])
        if not from_preferences:
            self.session_combo.setCurrentIndex(
                self.session_name_to_index.get(service, 0))
        else:
            service = self._get_active_service()

        if not self.service_available(service):
            self.show_error(_('%s service is not supported on your system')
                            % service)
            return

        self.update_service(service)
        self._apply_service_hints()
        ext_id, ext = self.service2id[service]
        self.btn_status.setEnabled(ext.SERVICE_STATUS in ext.CAPABILITIES)

        account_and_service = account + '|' + service
        if account_and_service in self.accounts:
            attr = int(self.remembers[account_and_service])
            self.remember_account.setEnabled(False)
            self.forget_me.setEnabled(True)
            self.btn_status.set_status(int(self.status[account_and_service]))
            password = self.decode_password(account_and_service)
            self.avatar.set_from_file(self.current_avatar_path(account))

            if attr == 3:
                self.txt_password.setText(password)
                self.txt_password.setEnabled(False)
                self.auto_login.setChecked(True)
            elif attr == 2:
                self.txt_password.setText(password)
                self.txt_password.setEnabled(False)
                self.remember_password.setChecked(True)
            elif attr == 1:
                self.remember_account.setChecked(True)
                self.remember_account.setEnabled(True)
                self.remember_password.setEnabled(False)
                self.auto_login.setEnabled(False)
            else:
                self.show_error(_('Error while reading user config'))
                self._clear_all()
        else:
            self.avatar.set_from_file(gui.theme.image_theme.logo)

    def _clear_all(self):
        for check in (self.remember_account, self.remember_password,
                      self.auto_login):
            check.blockSignals(True)
            check.setChecked(False)
            check.blockSignals(False)
        self.remember_account.setEnabled(True)
        self.remember_password.setEnabled(True)
        self.auto_login.setEnabled(True)
        self.forget_me.setEnabled(False)
        self.btn_status.set_status(e3.status.ONLINE)
        self.txt_password.setEnabled(True)

    def clear_all(self):
        self._clear_all()
        self.set_account_text('')

    def show_error(self, reason, login_failed=False):
        if login_failed:
            self.auto_login.setChecked(False)
        self.nicebar.new_message(reason)

    def _reload_account_list(self, *args):
        current = self.cmb_account.currentText()
        self.cmb_account.blockSignals(True)
        self.cmb_account.clear()
        mails = []
        for account in sorted(self.accounts):
            mail = account.rpartition('|')[0]
            if mail not in mails:
                mails.append(mail)
        for mail in mails:
            self.cmb_account.addItem(utils.icon(gui.theme.image_theme.user),
                                     mail)
        completer = QCompleter(mails, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.cmb_account.setCompleter(completer)
        self.cmb_account.setEditText(current)
        self.cmb_account.blockSignals(False)

    def _on_password_return(self):
        self.nicebar.empty_queue()
        self.do_connect()

    def _on_password_changed(self, text):
        state = text != '' or self._password_optional()
        self.remember_password.setEnabled(state)
        self.auto_login.setEnabled(state)
        self._update_connect_button()

    def _on_forget_me_clicked(self, *args):
        account = self.account_text()

        def answer(response, *args):
            if response == stock.YES:
                self.forget_user(account, self._get_active_service())
                self._reload_account_list()
                self.set_account_text('')

        self.dialog.yes_no(
            _('Are you sure you want to delete the account %s ?') % account,
            answer)

    def _on_connect_clicked(self, *args):
        self.avatar.stop()
        self.do_connect()

    def _on_remember_account_toggled(self, checked):
        if not checked:
            self.remember_password.setChecked(False)

    def _on_remember_password_toggled(self, checked):
        if checked:
            self.remember_account.setChecked(True)
            self.remember_account.setEnabled(False)
            self.txt_password.setEnabled(False)
        else:
            self.remember_account.setEnabled(True)
            self.txt_password.setEnabled(True)
            self.txt_password.setText('')

    def _on_auto_login_toggled(self, checked):
        if checked:
            self.remember_password.setChecked(True)
            self.remember_account.setEnabled(False)
            self.remember_password.setEnabled(False)
        else:
            self.remember_password.setEnabled(True)

    def _on_preferences_selected(self, *args):
        self._on_preferences_open(self.account_text(),
                                  self._on_new_preferences)

    def _on_new_preferences(self, use_http, use_ipv6, proxy, service,
                            server_host, server_port, from_dialog=False):
        '''se aceptaron las preferencias de conexión (o cambió la red)'''
        self.session_id = self.service2id[service][0]
        self.use_http = use_http
        self.use_ipv6 = use_ipv6
        self.server_host = server_host
        self.server_port = server_port
        self.proxy = proxy
        self.on_preferences_changed(self.use_http, self.use_ipv6, self.proxy,
                                    self.session_id, service)
        self._update_fields(self.account_text(), True, from_dialog)
        index = self.session_combo.findData(service)
        if index >= 0 and index != self.session_combo.currentIndex():
            self._filling = True
            self.session_combo.setCurrentIndex(index)
            self._filling = False


class ConnectingWindow(LoginBaseUI):
    '''lo que se ve mientras se conecta (y la cuenta regresiva para volver
    a conectar)'''

    def __init__(self, callback, avatar_path, config):
        LoginBaseUI.__init__(self, callback)
        self.callback = callback
        self.cancel_clicked = False
        self.avatar.set_from_file(avatar_path)
        self.reconnect_timer = None
        self._reconnect_args = None

        account = config.get_or_set('last_logged_account', '')
        remembers = config.get_or_set('d_remembers', {})
        if account:
            attr = int(remembers.get(account, 0))
            self.auto_login.setChecked(attr == 3)
            self.remember_password.setChecked(attr in (2, 3))
            self.remember_account.setChecked(attr in (1, 2, 3))
            password = base64.b64decode(
                config.d_accounts.get(account, '')).decode('utf-8')
            self.set_account_text(account.rpartition('|')[0])
            self.txt_password.setText(password)

        for widget in (self.cmb_account, self.b_preferences, self.btn_status,
                       self.txt_password, self.session_combo, self.forget_me,
                       self.remember_account, self.remember_password,
                       self.auto_login):
            widget.setEnabled(False)
        self.nicebar.hide()
        self.throbber.show()
        self.label_timer.hide()
        self.b_connect.setText(_('Connect now'))
        self.b_connect.setEnabled(True)
        self.b_connect.hide()
        self.b_connect.clicked.connect(self._on_connect_now_clicked)

    def _stop_timer(self):
        if self.reconnect_timer is not None:
            self.reconnect_timer.stop()
            self.reconnect_timer = None

    def _on_cancel_clicked(self, *args):
        self.cancel_clicked = True
        self.avatar.stop()
        self._stop_timer()
        self.callback()

    def _on_connect_now_clicked(self, *args):
        self.b_connect.hide()
        self.avatar.stop()
        self._stop_timer()
        self._reconnect_now()

    def _reconnect_now(self):
        if self._reconnect_args is None:
            return
        callback, account, session_id, proxy, use_http, use_ipv6, service = \
            self._reconnect_args
        callback(account, session_id, proxy, use_http, use_ipv6,
                 service[0], service[1], on_reconnect=True)

    def clear_connect(self):
        self.label_timer.hide()
        self.throbber.show()

    def on_reconnect(self, callback, account, session_id, proxy, use_http,
                     use_ipv6, service):
        '''cuenta regresiva de 30 segundos para volver a conectar'''
        self._reconnect_args = (callback, account, session_id, proxy,
                                use_http, use_ipv6, service)
        self.label_timer.show()
        self.b_connect.show()
        self.throbber.hide()
        self.reconnect_after = 30
        if self.reconnect_timer is None:
            self.reconnect_timer = QTimer(self)
            self.reconnect_timer.timeout.connect(self.update_reconnect_timer)
            self.reconnect_timer.start(1000)
        self.update_reconnect_timer()

    def update_reconnect_timer(self):
        self.reconnect_after -= 1
        self.label_timer.setText(_('Reconnecting in %d seconds')
                                 % self.reconnect_after)
        if self.reconnect_after <= 0:
            self._stop_timer()
            self.b_connect.hide()
            self._reconnect_now()

    def clear_all(self):
        pass

    def show_error(self, reason, login_failed=False):
        self.nicebar.new_message(reason)
