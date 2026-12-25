# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Ventana de huellas OMEMO de un contacto: sus dispositivos y los
nuestros, con la huella de cada uno (la misma que muestran Conversations,
Gajim, Dino o Monal) para compararla y marcarla como verificada o retirarle
la confianza.'''

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QWidget, QFrame,
                               QApplication)

from . import utils

# una ventana por contacto
_open = {}

TRUST_TEXT = {
    'TRUSTED': lambda: _('Verified'),
    'BLINDLY_TRUSTED': lambda: _('Trusted without verifying'),
    'UNDECIDED': lambda: _('New: waiting for your decision'),
    'DISTRUSTED': lambda: _('Not trusted'),
}

TRUST_COLOR = {
    'TRUSTED': '#2e8b57',
    'BLINDLY_TRUSTED': None,
    'UNDECIDED': '#c47a00',
    'DISTRUSTED': '#c0392b',
}


def show(session, account, parent=None, new_device=False):
    '''abre (o trae al frente) la ventana de huellas de account'''
    window = _open.get(account)
    if window is not None:
        try:
            window.refresh()
            window.show()
            window.raise_()
            window.activateWindow()
            if new_device:
                window.show_new_device_notice()
            return window
        except RuntimeError:
            _open.pop(account, None)
    window = FingerprintsWindow(session, account, parent)
    _open[account] = window
    if new_device:
        window.show_new_device_notice()
    window.show()
    return window


def _fingerprint_text(groups):
    '''los 8 grupos en dos renglones de 4, como los muestran otros
    clientes'''
    if not groups:
        return ''
    half = (len(groups) + 1) // 2
    return ' '.join(groups[:half]) + '\n' + ' '.join(groups[half:])


class DeviceRow(QFrame):
    '''un dispositivo: nombre, huella, estado y botones'''

    def __init__(self, window, device):
        QFrame.__init__(self)
        self.window_ = window
        self.device = device
        self.setFrameShape(QFrame.StyledPanel)
        trust = device.get('shown_trust', device['trust'])

        name = device['label'] or _('Device %s') % device['device_id']
        if device['this_device']:
            name = _('%s (this device)') % name
        elif not device['active']:
            name = _('%s (inactive)') % name
        title = QLabel('<b>%s</b>' % utils.escape(name))
        title.setTextFormat(Qt.RichText)

        fingerprint = QLabel(_fingerprint_text(device['fingerprint']))
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        mono.setPointSizeF(max(mono.pointSizeF(), 10))
        fingerprint.setFont(mono)
        fingerprint.setTextInteractionFlags(Qt.TextSelectableByMouse)

        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(title)
        info.addWidget(fingerprint)
        if not device['this_device']:
            status = QLabel(TRUST_TEXT.get(trust, lambda: trust)())
            color = TRUST_COLOR.get(trust)
            if color:
                status.setStyleSheet('color: %s; font-weight: bold;' % color)
            info.addWidget(status)

        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        if device['this_device']:
            copy = QPushButton(_('Copy'))
            copy.setToolTip(_('Copy this fingerprint'))
            copy.clicked.connect(self._copy)
            buttons.addWidget(copy)
        else:
            if trust != 'TRUSTED':
                verify = QPushButton(_('Mark as verified'))
                verify.setToolTip(_(
                    'Mark this device as verified: do it only after '
                    'checking that the fingerprint is the same one the '
                    'device shows.'))
                verify.clicked.connect(lambda: self._set('TRUSTED'))
                buttons.addWidget(verify)
            if trust != 'DISTRUSTED':
                distrust = QPushButton(_('Do not trust'))
                distrust.setToolTip(_(
                    'Stop encrypting for this device and hide its '
                    'messages.'))
                distrust.clicked.connect(lambda: self._set('DISTRUSTED'))
                buttons.addWidget(distrust)
        buttons.addStretch(1)

        layout = QHBoxLayout(self)
        layout.addLayout(info, 1)
        layout.addLayout(buttons)

    def _set(self, level):
        self.window_.set_trust(self.device, level)

    def _copy(self):
        QApplication.clipboard().setText(
            ' '.join(self.device['fingerprint']))


class FingerprintsWindow(QDialog):

    def __init__(self, session, account, parent=None):
        QDialog.__init__(self, parent)
        self.session = session
        self.account = account
        self.is_room = bool(getattr(session, 'is_muc_room',
                                    lambda a: False)(account))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_('OMEMO fingerprints: %s') % account)
        self.resize(560, 600)

        intro = QLabel(_(
            'Compare each fingerprint with the one shown by that device '
            '(in Conversations, Gajim, Dino or Monal: in the contact '
            'details or the OMEMO settings). If they match, mark it as '
            'verified. After you verify a device of a contact, new '
            'devices of that contact are no longer trusted automatically: '
            'you will be asked first.'))
        intro.setWordWrap(True)

        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setStyleSheet(
            'background: #fff3cd; color: #5c4400; padding: 6px; '
            'border-radius: 4px;')
        self.notice.hide()

        self.content = QWidget()
        self.rows = QVBoxLayout(self.content)
        self.rows.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.content)

        refresh = QPushButton(_('Refresh'))
        refresh.clicked.connect(self.refresh)
        close = QPushButton(_('Close'))
        close.clicked.connect(self.close)
        bottom = QHBoxLayout()
        bottom.addWidget(refresh)
        bottom.addStretch(1)
        bottom.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.notice)
        layout.addWidget(scroll, 1)
        layout.addLayout(bottom)

        session.signals.omemo_devices.subscribe(self._on_devices)
        self.refresh()

    def show_new_device_notice(self):
        self.notice.setText(_(
            'A message was not sent: there is a new device that you have '
            'not decided on yet. Check its fingerprint and mark it as '
            'verified (or as not trusted), then send the message again.'))
        self.notice.show()

    def refresh(self):
        self._message(_('Loading devices...'))
        self.session.request_omemo_devices(self.account)

    def set_trust(self, device, level):
        self._message(_('Saving...'))
        self.session.set_omemo_trust(self.account, device['jid'],
                                     device['identity_key'], level)

    def _clear(self):
        while self.rows.count():
            item = self.rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _message(self, text):
        self._clear()
        label = QLabel(text)
        label.setEnabled(False)
        self.rows.addWidget(label)
        self.rows.addStretch(1)

    def _section(self, text):
        label = QLabel(text)
        font = QFont(label.font())
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.1)
        label.setFont(font)
        label.setContentsMargins(0, 8, 0, 2)
        self.rows.addWidget(label)

    def _on_devices(self, account, devices):
        if account != self.account:
            return
        if devices is None:
            self._message(_('Could not get the devices. Check that you '
                            'are connected and try again.'))
            return
        self._clear()
        # mientras no hayas verificado ni rechazado ningún dispositivo de una
        # cuenta, los que no se han usado ("sin decidir") se aceptarán solos
        # al mandar el siguiente mensaje: se muestran así, no como nuevos
        manual = set(d['jid'] for d in devices if not d['this_device'] and
                     d['trust'] in ('TRUSTED', 'DISTRUSTED'))
        waiting = False
        for device in devices:
            if device['trust'] == 'UNDECIDED' and not device['this_device']:
                if device['jid'] in manual:
                    waiting = True
                else:
                    device['shown_trust'] = 'BLINDLY_TRUSTED'
        theirs = [d for d in devices if not d['own']]
        mine = [d for d in devices if d['own'] and not d['this_device']]
        this = [d for d in devices if d['this_device']]
        order = {'UNDECIDED': 0, 'TRUSTED': 1, 'BLINDLY_TRUSTED': 2,
                 'DISTRUSTED': 3}

        def key(device):
            trust = device.get('shown_trust', device['trust'])
            return (not device['active'], order.get(trust, 9),
                    device['device_id'])

        jids = sorted(set(d['jid'] for d in theirs))
        if not jids:
            self._section(_('Devices of %s') % self.account)
            none = QLabel(_('This contact has no device with OMEMO.')
                          if not self.is_room else
                          _('Nobody else in this room has a device with '
                            'OMEMO.'))
            none.setEnabled(False)
            self.rows.addWidget(none)
        for jid in jids:
            # en una sala, una sección por miembro
            self._section(_('Devices of %s') % jid)
            for device in sorted([d for d in theirs if d['jid'] == jid],
                                 key=key):
                self.rows.addWidget(DeviceRow(self, device))
        if mine:
            self._section(_('Your other devices'))
            for device in sorted(mine, key=key):
                self.rows.addWidget(DeviceRow(self, device))
        if this:
            self._section(_('This device'))
            self.rows.addWidget(DeviceRow(self, this[0]))
        if not waiting:
            self.notice.hide()
        self.rows.addStretch(1)

    def closeEvent(self, event):
        try:
            self.session.signals.omemo_devices.unsubscribe(self._on_devices)
        except Exception:
            pass
        if _open.get(self.account) is self:
            _open.pop(self.account, None)
        QDialog.closeEvent(self, event)
