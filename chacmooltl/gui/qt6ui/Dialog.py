# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Diálogos de la interfaz de Qt.

Mismos métodos y mismas respuestas (gui.base.stock) que los de GTK, así el
resto del programa los usa sin saber cuál interfaz está en uso. Ninguno
bloquea: la respuesta llega al callback cuando la persona elige.
'''

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QComboBox,
                               QFormLayout, QCheckBox, QGroupBox, QStyle,
                               QFileDialog, QListWidget, QListWidgetItem,
                               QTabWidget, QPlainTextEdit)

import e3
import gui
from gui.base import stock

from . import utils

log = logging.getLogger('qt6ui.Dialog')

# ventanas abiertas (para no perder la referencia y para close_all)
dialogs = []

_ICONS = {
    'error': QStyle.SP_MessageBoxCritical,
    'warning': QStyle.SP_MessageBoxWarning,
    'info': QStyle.SP_MessageBoxInformation,
    'question': QStyle.SP_MessageBoxQuestion,
}

_LABELS = {
    stock.OK: lambda: _('OK'),
    stock.ACCEPT: lambda: _('OK'),
    stock.CANCEL: lambda: _('Cancel'),
    stock.CLOSE: lambda: _('Close'),
    stock.YES: lambda: _('Yes'),
    stock.NO: lambda: _('No'),
    stock.ADD: lambda: _('Add'),
    stock.CLEAR: lambda: _('Clear'),
    stock.SAVE: lambda: _('Save'),
    stock.OPEN: lambda: _('Open'),
}

# botones que van a la izquierda (los que cancelan) y el que se activa
# con Enter
_REJECT = (stock.CANCEL, stock.NO, stock.CLOSE)


class _Window(QDialog):
    '''ventana de diálogo con un área de contenido y una fila de botones.
    Al cerrarla con la X o Esc se llama a response_cb(stock.CLOSE, *args)'''

    def __init__(self, title, response_cb=None, close_args=(), parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.response_cb = response_cb
        self.close_args = close_args
        self._answered = False

        layout = QVBoxLayout(self)
        self.content = QHBoxLayout()
        self.content.setSpacing(12)
        layout.addLayout(self.content, 1)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        layout.addLayout(self.buttons)

        dialogs.append(self)
        self.finished.connect(self._on_finished)

    def add_icon(self, kind):
        label = QLabel()
        label.setPixmap(self.style().standardIcon(_ICONS[kind]).pixmap(48, 48))
        label.setAlignment(Qt.AlignTop)
        self.content.addWidget(label)

    def add_label(self, text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText if '<' not in text else Qt.AutoText)
        label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        label.setOpenExternalLinks(True)
        label.setMinimumWidth(280)
        self.content.addWidget(label, 1)
        return label

    def add_button(self, response, callback, default=False, text=None,
                   check=None):
        '''agrega un botón; al pulsarlo se llama callback(response) y se
        cierra la ventana. check(): si devuelve False, la ventana se queda
        abierta (p. ej. falta un dato)'''
        button = QPushButton(text or _LABELS.get(response, lambda: '')())
        if default:
            button.setDefault(True)
            button.setAutoDefault(True)
        else:
            button.setAutoDefault(False)

        def clicked():
            if check is not None and not check():
                return
            self._answered = True
            self.close()
            callback(response)
        button.clicked.connect(clicked)
        self.buttons.addWidget(button)
        return button

    def respond(self, *args):
        '''llama a response_cb (si hay) con args'''
        if self.response_cb is not None:
            self.response_cb(*args)

    def _on_finished(self, *args):
        if self in dialogs:
            dialogs.remove(self)
        if not self._answered and self.response_cb is not None:
            self._answered = True
            self.response_cb(stock.CLOSE, *self.close_args)

    def show(self):
        QDialog.show(self)
        self.raise_()
        self.activateWindow()


def _qr_matrix(text):
    '''módulos del código QR de text (lista de filas de bool), con la
    biblioteca qrcode o segno; None si no hay ninguna'''
    try:
        import qrcode
        code = qrcode.QRCode(border=4)
        code.add_data(text)
        code.make(fit=True)
        return code.get_matrix()
    except ImportError:
        pass
    try:
        import segno
        code = segno.make(text, error='m')
        return [[bool(cell) for cell in row]
                for row in code.matrix_iter(scale=1, border=4)]
    except ImportError:
        return None


def _qr_pixmap(text, size=280):
    from PySide6.QtGui import QImage, QPixmap, QColor
    matrix = _qr_matrix(text)
    if not matrix:
        return None
    count = len(matrix)
    image = QImage(count, count, QImage.Format_RGB32)
    black = QColor(0, 0, 0).rgb()
    white = QColor(255, 255, 255).rgb()
    for y, row in enumerate(matrix):
        for x, cell in enumerate(row):
            image.setPixel(x, y, black if cell else white)
    scale = max(1, size // count)
    return QPixmap.fromImage(image.scaled(count * scale, count * scale))


class Dialog(object):
    '''los diálogos del programa'''
    NAME = 'Dialog'
    DESCRIPTION = 'Class to show all the dialogs of the application'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    @classmethod
    def close_all(cls):
        '''cierra todas las ventanas de diálogo abiertas'''
        for window in list(dialogs):
            window._answered = True
            window.close()
        del dialogs[:]

    # --- mensajes ---

    @classmethod
    def _message(cls, kind, message, response_cb, title):
        window = _Window(title, response_cb)
        window.add_icon(kind)
        window.add_label(message)
        window.add_button(stock.CLOSE,
                          lambda response: window.respond(response),
                          default=True)
        window.setModal(True)
        window.show()
        return window

    @classmethod
    def error(cls, message, response_cb=None, title=None):
        return cls._message('error', message, response_cb,
                            title or _('Error!'))

    @classmethod
    def exc_error(cls, message, response_cb=None, title=None):
        import traceback
        details = traceback.format_exc()
        window = cls.error(message, response_cb, title)
        if details and details.strip() != 'NoneType: None':
            text = QPlainTextEdit(details)
            text.setReadOnly(True)
            window.layout().insertWidget(1, text)
        return window

    @classmethod
    def warning(cls, message, response_cb=None, title=None):
        return cls._message('warning', message, response_cb,
                            title or _('Warning'))

    @classmethod
    def information(cls, message, response_cb=None, title=None):
        return cls._message('info', message, response_cb,
                            title or _('Information'))

    @classmethod
    def exception(cls, message, response_cb=None, title=None):
        return cls._message('error', message, response_cb,
                            title or _('Exception'))

    # --- preguntas ---

    @classmethod
    def _question(cls, message, response_cb, responses, args, default):
        window = _Window(_('Confirm'), response_cb, args)
        window.add_icon('question')
        window.add_label(message)
        for response in responses:
            window.add_button(response,
                              lambda r: window.respond(r, *args),
                              default=(response == default))
        window.setModal(True)
        window.show()
        return window

    @classmethod
    def yes_no(cls, message, response_cb, *args):
        return cls._question(message, response_cb, (stock.NO, stock.YES),
                             args, stock.YES)

    @classmethod
    def yes_no_cancel(cls, message, response_cb, *args):
        return cls._question(message, response_cb,
                             (stock.CANCEL, stock.NO, stock.YES), args,
                             stock.YES)

    @classmethod
    def choice(cls, message, options, response_cb, title=None):
        '''pregunta con un botón por opción ([(clave, texto)]) y Cancelar;
        response_cb(clave), o response_cb(stock.CANCEL/stock.CLOSE)'''
        window = _Window(title or _('Question'), response_cb)
        window.add_icon('question')
        window.add_label(message)
        window.add_button(stock.CANCEL, response_cb)
        for index, (key, text) in enumerate(options):
            window.add_button(key, response_cb, text=text,
                              default=(index == len(options) - 1))
        window.setModal(True)
        window.show()
        return window

    @classmethod
    def accept_cancel(cls, message, response_cb, *args):
        return cls._question(message, response_cb,
                             (stock.CANCEL, stock.ACCEPT), args, stock.ACCEPT)

    # --- campos de texto ---

    @classmethod
    def entry_window(cls, message, text, response_cb, title, *args):
        '''ventana con una etiqueta y un campo de texto; response_cb recibe
        (respuesta, *args, texto)'''
        window = _Window(title, response_cb, args)
        box = QVBoxLayout()
        label = QLabel(message)
        label.setWordWrap(True)
        box.addWidget(label)
        entry = QLineEdit(text)
        entry.selectAll()
        box.addWidget(entry)
        window.content.addLayout(box, 1)
        window.entry = entry
        window.setMinimumWidth(320)

        def answer(response):
            window.respond(response, *(list(args) + [entry.text()]))

        window.add_button(stock.CANCEL, answer)
        window.add_button(stock.ACCEPT, answer, default=True)
        window._answer = answer
        return window

    @classmethod
    def add_group(cls, response_cb, title=None):
        window = cls.entry_window(_('Group name'), '', response_cb,
                                  title or _('Add group'))
        window.show()

    @classmethod
    def rename_group(cls, group, response_cb, title=None):
        window = cls.entry_window(_('New group name'), group.name,
                                  response_cb, title or _('Rename group'),
                                  group)
        window.show()

    @classmethod
    def set_contact_alias(cls, account, alias, response_cb, title=None):
        alias = alias or ''
        window = cls.entry_window(_('Contact alias'), alias, response_cb,
                                  title or _('Set alias'), account, alias)
        clear = window.add_button(stock.CLEAR, window._answer)
        # "Borrar" a la izquierda de Cancelar
        window.buttons.insertWidget(1, clear)
        window.show()

    @classmethod
    def add_contact(cls, groups, group_selected, response_cb, title=None,
                    account_hint=None, ask_name=False, name_required=False,
                    note=None, message=None, validate=None):
        '''pide la dirección del contacto y (opcional) el grupo y el
        nombre; response_cb recibe (respuesta, cuenta, grupo[, nombre]).
        groups None: sin selector de grupo.'''
        window = _Window(title or _('Add user'), response_cb, ('', ''))
        form = QFormLayout()
        if note:
            label = QLabel(note)
            label.setWordWrap(True)
            form.addRow(label)
        entry = QLineEdit()
        if account_hint:
            entry.setPlaceholderText(account_hint)
        combo = QComboBox()
        combo.addItem('')
        selected = 0
        for index, group in enumerate(sorted(groups or [],
                                             key=lambda g: g.name)):
            combo.addItem(group.name)
            if group.name == group_selected:
                selected = index + 1
        combo.setCurrentIndex(selected)
        form.addRow(_('Account'), entry)
        name_entry = None
        if ask_name:
            name_entry = QLineEdit()
            name_entry.setPlaceholderText(
                _('Required') if name_required else _('Optional'))
            form.addRow(_('Name'), name_entry)
        message_entry = None
        if message is not None:
            # primer mensaje para el contacto (Telegram), ya escrito
            message_entry = QPlainTextEdit(message)
            message_entry.setTabChangesFocus(True)
            message_entry.setFixedHeight(64)
            form.addRow(_('Message'), message_entry)
        if groups is not None:
            form.addRow(_('Group'), combo)
        window.content.addLayout(form, 1)
        window.setMinimumWidth(420 if message is not None else 380)

        def answer(response):
            args = [response, entry.text().strip().lower(),
                    combo.currentText()]
            if name_entry is not None:
                args.append(name_entry.text().strip())
            if message_entry is not None:
                if name_entry is None:
                    args.append('')
                args.append(message_entry.toPlainText().strip())
            window.respond(*args)

        def check():
            if validate is None:
                return True
            return validate(
                entry.text().strip().lower(),
                name_entry.text().strip() if name_entry is not None else '',
                message_entry.toPlainText().strip()
                if message_entry is not None else '', window)

        window.add_button(stock.CANCEL, answer)
        window.add_button(stock.ADD, answer, default=True, check=check)
        window.show()
        entry.setFocus()

    @classmethod
    def qr_window(cls, title, message, url, canceled):
        '''ventana con un código QR (inicio de sesión de Telegram);
        canceled() si el usuario la cierra. Devuelve la ventana, con
        set_url(url) para cambiar el código y close_quietly() para cerrarla
        sin avisar.'''
        window = _Window(title, None)
        label = QLabel(message)
        label.setWordWrap(True)
        image = QLabel()
        image.setAlignment(Qt.AlignCenter)
        image.setMinimumSize(280, 280)
        box = QVBoxLayout()
        box.addWidget(label)
        box.addWidget(image, 1)
        window.content.addLayout(box, 1)
        state = {'quiet': False}

        def set_url(new_url):
            pixmap = _qr_pixmap(new_url)
            if pixmap is None:
                image.setText(_('To show the code install the qrcode '
                                'library (package python3-qrcode, or: pip '
                                'install qrcode).'))
                image.setWordWrap(True)
            else:
                image.setPixmap(pixmap)

        def close_quietly():
            state['quiet'] = True
            window.close()

        def answer(response):
            if not state['quiet']:
                state['quiet'] = True
                canceled()

        window.finished.connect(lambda *args: answer(None))
        window.add_button(stock.CANCEL, answer)
        window.set_url = set_url
        window.close_quietly = close_quietly
        set_url(url)
        window.resize(380, 460)
        window.show()
        return window

    @classmethod
    def choose_contact(cls, title, items, callback):
        '''lista de contactos (y grupos) con búsqueda; callback(cuenta) al
        elegir uno, o callback(None) si se cancela. items: [(cuenta,
        nombre)]'''
        window = _Window(title, None)
        box = QVBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText(_('Search'))
        listing = QListWidget()
        for account, label in items:
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, account)
            listing.addItem(item)
        if listing.count():
            listing.setCurrentRow(0)
        box.addWidget(search)
        box.addWidget(listing, 1)
        window.content.addLayout(box, 1)
        window.resize(360, 420)
        state = {'done': False}

        def finish(account):
            if state['done']:
                return
            state['done'] = True
            callback(account)

        def filter_items(text):
            text = text.strip().lower()
            first = None
            for row in range(listing.count()):
                item = listing.item(row)
                hidden = bool(text) and text not in item.text().lower()
                item.setHidden(hidden)
                if not hidden and first is None:
                    first = row
            if first is not None:
                listing.setCurrentRow(first)

        def accept(*args):
            item = listing.currentItem()
            if item is None or item.isHidden():
                return False
            finish(item.data(Qt.UserRole))
            return True

        def answer(response):
            if response != stock.ACCEPT:
                finish(None)

        search.textChanged.connect(filter_items)
        search.returnPressed.connect(
            lambda: accept() and window.close())
        listing.itemActivated.connect(
            lambda item: accept() and window.close())
        window.finished.connect(lambda *args: finish(None))
        window.add_button(stock.CANCEL, answer)
        window.add_button(stock.ACCEPT, answer, default=True, check=accept)
        window.show()
        search.setFocus()

    @classmethod
    def contact_added_you(cls, accounts, response_cb, title=None):
        '''personas que te agregaron: se acepta o rechaza cada una;
        response_cb recibe un diccionario {'accepted': [...],
        'rejected': [...]}'''
        for window in list(dialogs):
            if getattr(window, 'is_invitation', False):
                window._answered = True
                window.close()

        window = _Window(title or _('User invitation'), None)
        window.is_invitation = True
        box = QVBoxLayout()
        box.addWidget(QLabel(
            _('These people added you to their contact list. Check the ones '
              'you want to add to yours:')))
        listing = QListWidget()
        for account, nick in accounts:
            text = account if not nick or nick == account else \
                '%s <%s>' % (nick, account)
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, account)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            listing.addItem(item)
        box.addWidget(listing)
        window.content.addLayout(box, 1)

        def collect(accept_checked):
            accepted, rejected = [], []
            for row in range(listing.count()):
                item = listing.item(row)
                account = item.data(Qt.UserRole)
                if accept_checked and item.checkState() == Qt.Checked:
                    accepted.append(account)
                else:
                    rejected.append(account)
            response_cb({'accepted': accepted, 'rejected': rejected})

        window.add_button(stock.CANCEL, lambda r: None,
                          text=_('Decide later'))
        window.add_button(stock.NO, lambda r: collect(False),
                          text=_('Reject all'))
        window.add_button(stock.ACCEPT, lambda r: collect(True),
                          default=True, text=_('Accept checked'))
        window.resize(420, 300)
        window.show()

    @classmethod
    def join_room(cls, recent_rooms, default_nick, response_cb, title=None,
                  discover_cb=None):
        '''unirse a una sala; response_cb recibe (respuesta, sala, apodo)'''
        window = _Window(title or _('Join group chat'), response_cb, ('', ''))
        last_nick = dict((room, nick) for room, nick in reversed(recent_rooms))
        form = QFormLayout()
        room = QComboBox()
        room.setEditable(True)
        room.lineEdit().setPlaceholderText(_('room@conference.server'))
        for address, _nick in recent_rooms:
            room.addItem(address)
        nick = QLineEdit(recent_rooms[0][1] if recent_rooms else
                         (default_nick or ''))
        if not recent_rooms:
            room.setEditText('')

        def on_room_changed(text):
            known = last_nick.get(text.strip())
            if known:
                nick.setText(known)
        room.editTextChanged.connect(on_room_changed)

        row = QHBoxLayout()
        row.addWidget(room, 1)
        if discover_cb is not None:
            discover = QPushButton(_('Discover rooms...'))

            def set_room(address):
                room.setEditText(address)
                window.raise_()
                nick.setFocus()
            discover.clicked.connect(lambda: discover_cb(window, set_room))
            row.addWidget(discover)
        form.addRow(_('Room'), row)
        form.addRow(_('Nickname'), nick)
        window.content.addLayout(form, 1)
        window.setMinimumWidth(480)

        def answer(response):
            window.respond(response, room.currentText().strip(),
                           nick.text().strip())

        window.add_button(stock.CANCEL, answer)
        window.add_button(stock.ACCEPT, answer, default=True)
        window.show()
        room.setFocus()
        return window

    @classmethod
    def discover_rooms(cls, session, default_server, on_room_chosen,
                       parent=None):
        from .MucRoomBrowser import MucRoomBrowser
        browser = MucRoomBrowser(session, default_server, on_room_chosen,
                                 parent)
        browser.start()
        return browser

    @classmethod
    def contact_information_dialog(cls, session, account):
        from .ContactInformation import ContactInformation
        ContactInformation(session, account).show()

    @classmethod
    def select_image(cls, path, response_cb):
        image, _filter = QFileDialog.getOpenFileName(
            None, _('Choose file'), path or '',
            'Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp)')
        if image:
            response_cb(stock.ACCEPT, image)
        else:
            response_cb(stock.CANCEL, None)

    # --- archivos ---

    @classmethod
    def choose_file(cls, current_path, response_cb, title=None):
        path, _filter = QFileDialog.getOpenFileName(
            None, title or _('Choose file'), current_path or '')
        if path:
            response_cb(stock.OPEN, path)
        else:
            response_cb(stock.CANCEL, None)

    @classmethod
    def save_as(cls, current_path, response_cb, title=None):
        path, _filter = QFileDialog.getSaveFileName(
            None, title or _('Save as'), current_path or '')
        if path:
            response_cb(stock.SAVE, path)
        else:
            response_cb(stock.CANCEL, None)

    # --- cuenta ---

    @classmethod
    def edit_profile(cls, handler, user_nick, user_message, last_avatar):
        '''cambiar el apodo y el mensaje personal'''
        window = _Window(_('Change profile'))
        Avatar = __import__('gui.qt6ui.Avatar', fromlist=['Avatar']).Avatar
        avatar = Avatar(cell_dimension=96)
        avatar.set_from_file(last_avatar)
        window.content.addWidget(avatar)
        form = QFormLayout()
        nick = QLineEdit(user_nick or '')
        message = QLineEdit(user_message or '')
        form.addRow(_('Nick:'), nick)
        form.addRow(_('Message:'), message)
        window.content.addLayout(form, 1)
        window.setMinimumWidth(420)

        def answer(response):
            handler.save_profile(nick.text(), message.text())

        window.add_button(stock.CANCEL, lambda r: None)
        window.add_button(stock.SAVE, answer, default=True)
        window.show()

    @classmethod
    def login_preferences(cls, service, ext, callback, use_http, use_ipv6,
                          proxy):
        '''servidor, puerto y proxy de la ventana de inicio de sesión'''
        from gui.base.LoginBase import service_label

        window = _Window(_('Preferences'))
        box = QVBoxLayout()
        header = QHBoxLayout()
        image = QLabel()
        image.setPixmap(utils.pixmap(
            getattr(gui.theme.image_theme, 'service_' + service, None), 24))
        header.addWidget(QLabel(_('Session:')))
        header.addWidget(image)
        header.addWidget(QLabel(service_label(service)))
        header.addStretch(1)
        box.addLayout(header)

        service_data = ext.SERVICES[service]
        server = QGroupBox(_('Server'))
        server_form = QFormLayout(server)
        server_host = QLineEdit(service_data.get('host', ''))
        server_port = QLineEdit(str(service_data.get('port', '')))
        server_form.addRow(_('Server'), server_host)
        server_form.addRow(_('Port'), server_port)
        box.addWidget(server)

        c_use_http = QCheckBox(_('Use HTTP method'))
        c_use_http.setChecked(bool(use_http))
        box.addWidget(c_use_http)

        proxy_box = QGroupBox(_('Use proxy'))
        proxy_box.setCheckable(True)
        proxy_box.setChecked(bool(proxy.use_proxy))
        proxy_form = QFormLayout(proxy_box)
        proxy_host = QLineEdit(proxy.host or '')
        proxy_port = QLineEdit(proxy.port or '')
        c_use_auth = QCheckBox(_('Use authentication'))
        c_use_auth.setChecked(bool(proxy.use_auth))
        user = QLineEdit(proxy.user or '')
        passwd = QLineEdit(proxy.passwd or '')
        passwd.setEchoMode(QLineEdit.Password)
        proxy_form.addRow(_('Host'), proxy_host)
        proxy_form.addRow(_('Port'), proxy_port)
        proxy_form.addRow(c_use_auth)
        proxy_form.addRow(_('User'), user)
        proxy_form.addRow(_('Password'), passwd)

        def auth_toggled(checked):
            user.setEnabled(checked)
            passwd.setEnabled(checked)
        c_use_auth.toggled.connect(auth_toggled)
        auth_toggled(c_use_auth.isChecked())
        box.addWidget(proxy_box)
        window.content.addLayout(box, 1)
        window.setMinimumWidth(380)

        def answer(response):
            new_proxy = e3.Proxy(proxy_box.isChecked(), proxy_host.text(),
                                 proxy_port.text(), c_use_auth.isChecked(),
                                 user.text(), passwd.text())
            callback(c_use_http.isChecked(), bool(use_ipv6), new_proxy,
                     service, server_host.text(), server_port.text(), True)

        window.add_button(stock.CANCEL, lambda r: None)
        window.add_button(stock.ACCEPT, answer, default=True)
        window.setModal(True)
        window.show()

    # --- acerca de ---

    @classmethod
    def about_dialog(cls, name, version, copyright, comments, license,
                     website, authors, translators, logo_path):
        window = _Window(_('About %s') % name)
        window.resize(480, 420)
        box = QVBoxLayout()
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(utils.pixmap(logo_path, 64))
        top.addWidget(logo)
        title = QLabel('<h2>%s %s</h2><p>%s</p><p><a href="%s">%s</a></p>'
                       '<p><small>%s</small></p>' % (
                           utils.escape(name), utils.escape(version),
                           utils.escape(comments), website,
                           utils.escape(website), utils.escape(copyright)))
        title.setWordWrap(True)
        title.setOpenExternalLinks(True)
        top.addWidget(title, 1)
        box.addLayout(top)

        tabs = QTabWidget()
        for label, text in ((_('Credits'), '\n'.join(authors or [])),
                            (_('Translators'), translators or ''),
                            (_('License'), license or '')):
            view = QPlainTextEdit(text)
            view.setReadOnly(True)
            tabs.addTab(view, label)
        box.addWidget(tabs, 1)
        window.content.addLayout(box, 1)
        window.add_button(stock.CLOSE, lambda r: None, default=True)
        window.show()

    # --- conversación ---

    @classmethod
    def select_font(cls, style, callback):
        '''elegir la fuente; callback recibe un e3.Style nuevo (con el
        mismo color)'''
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QFontDialog
        font = QFont(style.font or '')
        if style.size:
            font.setPointSize(int(style.size))
        font.setBold(bool(style.bold))
        font.setItalic(bool(style.italic))
        font.setUnderline(bool(style.underline))
        font.setStrikeOut(bool(style.strike))
        ok, chosen = QFontDialog.getFont(font, None, _('Select font'))
        # PySide6 devuelve (ok, fuente) o (fuente, ok) según la versión
        if isinstance(ok, QFont):
            ok, chosen = chosen, ok
        if not ok:
            return
        color = e3.Color(style.color.red, style.color.green,
                         style.color.blue, style.color.alpha)
        size = chosen.pointSize()
        callback(e3.Style(chosen.family(), color, chosen.bold(),
                          chosen.italic(), chosen.underline(),
                          chosen.strikeOut(), size if size > 0 else 10))

    @classmethod
    def select_color(cls, color, callback):
        '''elegir el color; callback recibe un e3.Color'''
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QColorDialog
        chosen = QColorDialog.getColor(QColor('#' + color.to_hex()), None,
                                       _('Select color'))
        if chosen.isValid():
            callback(e3.Color(chosen.red(), chosen.green(), chosen.blue()))

    @classmethod
    def select_emote(cls, session, theme, callback, max_width=12):
        '''cuadro con los emoticonos; callback recibe el atajo elegido'''
        from .EmotesWindow import EmotesWindow, EmojiWindow
        if gui.theme.emote_theme.groups:
            # tema de emojis (Noto): por categorías
            window = EmojiWindow(session, callback)
        else:
            window = EmotesWindow(session, callback, max_width)
        dialogs.append(window)
        window.popup_at_cursor()

    @classmethod
    def invite_dialog(cls, session, callback, l_buddy_exclude):
        '''elegir a quién invitar a la conversación'''
        window = _Window(_('Invite friend'))
        box = QVBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText(_('Search (Ctrl+F)'))
        listing = QListWidget()
        listing.setSelectionMode(QListWidget.ExtendedSelection)
        contacts = [contact for contact in session.contacts.contacts.values()
                    if contact.account not in l_buddy_exclude and
                    contact.status != e3.status.OFFLINE and
                    not contact.blocked]
        for contact in sorted(contacts,
                              key=lambda c: c.display_name.lower()):
            item = QListWidgetItem(utils.status_icon(contact.status),
                                   '%s <%s>' % (contact.display_name,
                                                contact.account))
            item.setData(Qt.UserRole, contact.account)
            listing.addItem(item)

        def filter_list(text):
            text = text.lower()
            for row in range(listing.count()):
                item = listing.item(row)
                item.setHidden(text not in item.text().lower())
        search.textChanged.connect(filter_list)
        box.addWidget(search)
        box.addWidget(listing)
        window.content.addLayout(box, 1)

        def invite(response):
            for item in listing.selectedItems():
                callback(item.data(Qt.UserRole))

        listing.itemActivated.connect(
            lambda item: (callback(item.data(Qt.UserRole)), window.close()))
        window.add_button(stock.CLOSE, lambda r: None)
        window.add_button(stock.ADD, invite, default=True)
        window.resize(320, 360)
        window.show()

    # --- opciones sencillas de los complementos ---

    @classmethod
    def option_check(cls, title, text, hint, value, callback):
        '''una casilla con explicación; al guardar se llama
        callback(marcada)'''
        window = _Window(title)
        box = QVBoxLayout()
        check = QCheckBox(text)
        check.setChecked(bool(value))
        box.addWidget(check)
        if hint:
            label = QLabel(hint)
            label.setWordWrap(True)
            label.setEnabled(False)
            box.addWidget(label)
        window.content.addLayout(box, 1)
        window.setMinimumWidth(380)
        window.add_button(stock.CANCEL, lambda r: None)
        window.add_button(stock.SAVE, lambda r: callback(check.isChecked()),
                          default=True)
        window.show()
        return window

    @classmethod
    def option_text_choice(cls, title, text, choices, current, hint,
                           callback):
        '''una lista desplegable en la que también se puede escribir; al
        guardar se llama callback(texto)'''
        window = _Window(title)
        box = QVBoxLayout()
        box.addWidget(QLabel(text))
        combo = QComboBox()
        combo.setEditable(True)
        combo.addItems(list(choices))
        combo.setEditText(current or '')
        box.addWidget(combo)
        if hint:
            label = QLabel(hint)
            label.setWordWrap(True)
            label.setEnabled(False)
            box.addWidget(label)
        window.content.addLayout(box, 1)
        window.setMinimumWidth(380)
        window.add_button(stock.CANCEL, lambda r: None)
        window.add_button(stock.SAVE,
                          lambda r: callback(combo.currentText().strip()),
                          default=True)
        window.show()
        return window

    # --- todavía no hechos en Qt ---

    @classmethod
    def _not_yet(cls, *args, **kwargs):
        cls.information(_('This window is not available yet in the Qt '
                          'version of %s.') % __import__('Info').EMESENE_NAME)

    contactlist_format_help = _not_yet
