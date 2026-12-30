# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Ventana de las llamadas de voz y de video (Telegram).

CallManager escucha el evento call_state de la sesión y abre una ventana
por llamada: la que llega (Contestar / Rechazar, con timbre), la nuestra
mientras suena y la que está en curso (duración, silenciar, colgar y el
video del otro, si manda).
'''

import os
import time

from PySide6.QtCore import Qt, QTimer, QSize, QRect, QRectF
from PySide6.QtGui import (QImage, QPixmap, QPainter, QColor, QPainterPath,
                           QPen)
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QVBoxLayout,
                               QHBoxLayout, QSizePolicy, QApplication,
                               QGridLayout, QScrollArea, QFrame)
import math

import e3
import extension

from . import utils

SOUNDS = os.path.join(os.path.dirname(os.path.abspath(e3.__file__)), '..',
                      'data', 'sounds')
RING_EVERY = 3000          # ms entre timbres
RINGBACK_EVERY = 4000      # ms entre tonos de «está sonando»
CLOSE_AFTER = 2500         # ms que se ve por qué terminó la llamada
FRAME_EVERY = 40           # ms entre revisiones del video


def format_duration(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return '%d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60,
                                 seconds % 60)
    return '%d:%02d' % (seconds // 60, seconds % 60)


def frame_to_image(width, height, data):
    '''QImage de un cuadro de video: I420 (lo normal) o RGBA. Con numpy se
    ve a color; sin numpy, en blanco y negro (solo la luminancia)'''
    if width <= 0 or height <= 0 or not data:
        return QImage()
    data = bytes(data)
    if len(data) == width * height * 4:
        return QImage(data, width, height, width * 4,
                      QImage.Format_RGBA8888).copy()
    luma = width * height
    chroma_w, chroma_h = (width + 1) // 2, (height + 1) // 2
    chroma = chroma_w * chroma_h
    if len(data) < luma + 2 * chroma:
        return QImage()
    try:
        import numpy
    except ImportError:
        return QImage(data[:luma], width, height, width,
                      QImage.Format_Grayscale8).copy()
    y = numpy.frombuffer(data, numpy.uint8, luma).reshape(height, width)
    u = numpy.frombuffer(data, numpy.uint8, chroma, luma).reshape(
        chroma_h, chroma_w)
    v = numpy.frombuffer(data, numpy.uint8, chroma, luma + chroma).reshape(
        chroma_h, chroma_w)
    u = u.repeat(2, 0).repeat(2, 1)[:height, :width].astype(numpy.int32) - 128
    v = v.repeat(2, 0).repeat(2, 1)[:height, :width].astype(numpy.int32) - 128
    c = (y.astype(numpy.int32) - 16) * 298
    rgb = numpy.empty((height, width, 3), numpy.uint8)
    rgb[..., 0] = numpy.clip((c + 409 * v + 128) >> 8, 0, 255)
    rgb[..., 1] = numpy.clip((c - 100 * u - 208 * v + 128) >> 8, 0, 255)
    rgb[..., 2] = numpy.clip((c + 516 * u + 128) >> 8, 0, 255)
    buffer = rgb.tobytes()
    return QImage(buffer, width, height, width * 3,
                  QImage.Format_RGB888).copy()


class VideoView(QWidget):
    '''el video del otro, escalado sin deformarlo, en fondo negro, y en
    una esquina tu cámara (cómo te ve el otro). Mientras no llega video
    del otro, tu cámara ocupa todo'''

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.image = QImage()
        self.preview = QImage()
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, image):
        self.image = image
        self.update()

    def set_preview(self, image):
        self.preview = image
        self.update()

    def _draw(self, painter, image, area):
        size = image.size().scaled(area.size(), Qt.KeepAspectRatio)
        x = area.x() + (area.width() - size.width()) // 2
        y = area.y() + (area.height() - size.height()) // 2
        target = QRect(x, y, size.width(), size.height())
        painter.drawImage(target, image)
        return target

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor('#101010'))
        if not self.image.isNull():
            self._draw(painter, self.image, self.rect())
            if not self.preview.isNull():
                # la esquina de abajo a la derecha, con un marco
                width = max(110, self.width() // 4)
                height = width * self.preview.height() // max(
                    1, self.preview.width())
                margin = 10
                area = QRect(self.width() - width - margin,
                             self.height() - height - margin, width, height)
                path = QPainterPath()
                path.addRoundedRect(QRectF(area), 8, 8)
                painter.save()
                painter.setClipPath(path)
                painter.drawImage(area, self.preview)
                painter.restore()
                painter.setPen(QPen(QColor(255, 255, 255, 200), 2))
                painter.drawPath(path)
        elif not self.preview.isNull():
            self._draw(painter, self.preview, self.rect())
        painter.end()


class CallWindow(QWidget):
    '''una llamada con una persona'''

    def __init__(self, manager, account, info):
        QWidget.__init__(self, None, Qt.Window)
        self.manager = manager
        self.session = manager.session
        self.account = account
        self.info = dict(info)
        self.state = None
        self.finished = False
        self._frame_number = None
        self._preview_stamp = None
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowIcon(utils.app_icon())
        contact = self.session.contacts.safe_get(account)
        self.name = contact.display_name or account

        self.avatar = QLabel()
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setPixmap(utils.avatar_pixmap(contact.picture, 112,
                                                  radius_factor=0.5))
        self.title = QLabel(self.name)
        self.title.setTextFormat(Qt.PlainText)
        self.title.setAlignment(Qt.AlignCenter)
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.title.setFont(font)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignCenter)
        self.video = VideoView()
        self.video.hide()

        self.answer = self._button(_('Answer'), '#2e9e4f',
                                   lambda: self._answer(False))
        self.answer_video = self._button(_('Answer with video'), '#2e9e4f',
                                         lambda: self._answer(True))
        self.decline = self._button(_('Decline'), '#d64541', self._hangup)
        self.mute = self._button(_('Mute'), None, self._toggle_mute)
        self.mute.setCheckable(True)
        self.hangup = self._button(_('Hang up'), '#d64541', self._hangup)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        for button in (self.answer, self.answer_video, self.decline,
                       self.mute, self.hangup):
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addWidget(self.video, 0)
        layout.addStretch(1)
        layout.addWidget(self.avatar)
        layout.addWidget(self.title)
        layout.addWidget(self.status)
        layout.addStretch(1)
        layout.addLayout(buttons)
        self.layout_ = layout
        self.resize(380, 360)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(1000)
        self.frames = QTimer(self)
        self.frames.timeout.connect(self._check_frame)
        self.ring = QTimer(self)
        self.ring.timeout.connect(self._ring)

    def _button(self, text, color, callback):
        button = QPushButton(text)
        button.setMinimumHeight(34)
        button.setFocusPolicy(Qt.TabFocus)
        if color:
            button.setStyleSheet(
                'QPushButton { background: %s; color: white; border: none;'
                ' border-radius: 17px; padding: 4px 16px; font-weight: bold;'
                ' } QPushButton:hover { background: %s; }'
                % (color, QColor(color).lighter(115).name()))
        button.clicked.connect(lambda *args: callback())
        return button

    # --- estados ---

    def set_state(self, state, info):
        self.info.update(info)
        self.state = state
        video = bool(self.info.get('video'))
        incoming = state == 'incoming'
        self.answer.setVisible(incoming)
        self.answer_video.setVisible(incoming and video)
        self.decline.setVisible(incoming)
        self.mute.setVisible(state in ('outgoing', 'active'))
        self.hangup.setVisible(state in ('outgoing', 'active'))
        self.mute.setChecked(bool(self.info.get('muted')))
        self.mute.setText(_('Unmute') if self.info.get('muted')
                          else _('Mute'))
        if incoming:
            self.setWindowTitle(_('Incoming call - %s') % self.name)
            self.status.setText(_('Incoming video call...') if video
                                else _('Incoming call...'))
            self._start_ring('ring.wav', RING_EVERY)
        elif state == 'outgoing':
            self.setWindowTitle(_('Call - %s') % self.name)
            self.status.setText(_('Calling...'))
            self._start_ring('ringback.wav', RINGBACK_EVERY)
            if self.info.get('preview') and not self.frames.isActive():
                self.frames.start(FRAME_EVERY)     # tu cámara, ya
        elif state == 'active':
            self.setWindowTitle(_('Call - %s') % self.name)
            self.ring.stop()
            self._tick()
            if not self.frames.isActive():
                self.frames.start(FRAME_EVERY)

    def ended(self, info):
        self.info.update(info)
        self.finished = True
        self.ring.stop()
        self.frames.stop()
        self.clock.stop()
        for button in (self.answer, self.answer_video, self.decline,
                       self.mute, self.hangup):
            button.hide()
        reason = info.get('reason')
        duration = info.get('duration') or 0
        texts = {
            'declined': _('%s declined the call') % self.name,
            'busy': _('%s is busy on another call') % self.name,
            'no-answer': _('%s did not answer') % self.name,
            'missed': _('Missed call'),
        }
        if reason == 'failed':
            text = _('The call failed')
            if info.get('error'):
                text += '\n' + str(info['error'])
        elif duration:
            text = _('Call ended (%s)') % format_duration(duration)
        else:
            text = texts.get(reason, _('Call ended'))
        self.status.setText(text)
        self.video.hide()
        self.avatar.show()
        self.layout_.setStretch(0, 0)
        self.layout_.setStretch(1, 1)
        self.layout_.setStretch(5, 1)
        QTimer.singleShot(CLOSE_AFTER if reason != 'failed' else 6000,
                          self.close)

    def _tick(self):
        if self.state != 'active' or self.finished:
            return
        start = self.info.get('start')
        text = format_duration(time.time() - start) if start else ''
        if self.info.get('muted'):
            text += ' - ' + _('microphone muted')
        self.status.setText(text)

    def _check_frame(self):
        self._check_preview()
        frame = self.session.call_frame(self.account)
        if frame is None or frame[3] == self._frame_number:
            return
        self._frame_number = frame[3]
        image = frame_to_image(frame[0], frame[1], frame[2])
        if image.isNull():
            return
        self._show_video()
        self.video.set_image(image)

    def _check_preview(self):
        '''tu cámara: la foto chica que ffmpeg va sobrescribiendo'''
        path = self.info.get('preview')
        if not path:
            return
        try:
            stamp = os.stat(path).st_mtime_ns
        except OSError:
            return
        if stamp == self._preview_stamp:
            return
        image = QImage(path)
        if image.isNull():
            return          # a medio escribir: la próxima vez
        self._preview_stamp = stamp
        self._show_video()
        self.video.set_preview(image)

    def _show_video(self):
        if self.video.isVisible() or self.finished:
            return
        self.avatar.hide()
        self.video.show()
        # el video se queda con todo el espacio que sobra
        self.layout_.setStretch(0, 1)
        self.layout_.setStretch(1, 0)
        self.layout_.setStretch(5, 0)
        if self.width() < 640:
            self.resize(QSize(720, 560))

    # --- sonidos ---

    def _start_ring(self, name, every):
        self._ring_path = os.path.join(SOUNDS, name)
        self._ring()
        self.ring.start(every)

    def _ring(self):
        player = self.manager.sound_player
        if player is not None and os.path.exists(self._ring_path):
            try:
                player.play(self._ring_path)
            except Exception:
                pass

    # --- botones ---

    def _answer(self, video):
        self.ring.stop()
        self.answer.setEnabled(False)
        self.answer_video.setEnabled(False)
        self.status.setText(_('Connecting...'))
        self.session.call_answer(self.account, video)

    def _hangup(self):
        if not self.finished:
            self.session.call_hangup(self.account)

    def _toggle_mute(self):
        self.session.call_mute(self.account, self.mute.isChecked())

    def closeEvent(self, event):
        if not self.finished:
            self.session.call_hangup(self.account)
        self.ring.stop()
        self.frames.stop()
        self.clock.stop()
        self.manager.forget(self.account, self)
        QWidget.closeEvent(self, event)


class Tile(QWidget):
    '''una persona del videochat: su video o su foto, y su nombre'''

    def __init__(self, name, picture, me=False, parent=None):
        QWidget.__init__(self, parent)
        self.name = name
        self.me = me
        self.muted = False
        self.hand = False
        self.image = QImage()
        self.avatar = utils.avatar_pixmap(picture, 96, radius_factor=0.5)
        self.setMinimumSize(200, 140)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, image):
        self.image = image
        self.update()

    def set_state(self, muted, hand):
        if (muted, hand) != (self.muted, self.hand):
            self.muted, self.hand = muted, hand
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        area = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(area, 10, 10)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), QColor('#1e2530'))
        if not self.image.isNull():
            size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
            target = QRect((self.width() - size.width()) // 2,
                           (self.height() - size.height()) // 2,
                           size.width(), size.height())
            painter.drawImage(target, self.image)
        else:
            side = min(96, int(min(self.width(), self.height()) * 0.55))
            painter.drawPixmap(QRect((self.width() - side) // 2,
                                     (self.height() - side) // 2 - 10,
                                     side, side), self.avatar)
        # el nombre abajo, sobre una franja oscura
        band = QRect(0, self.height() - 28, self.width(), 28)
        painter.fillRect(band, QColor(0, 0, 0, 120))
        text = self.name
        if self.hand:
            text = u'\u270b ' + text
        if self.muted:
            text += u'  \U0001f507'
        painter.setPen(QColor('white'))
        painter.drawText(band.adjusted(10, 0, -10, 0),
                         Qt.AlignVCenter | Qt.AlignAbsolute | (
                             Qt.AlignRight if utils.text_direction(
                                 self.name, 'rtl' if utils.is_rtl(self)
                                 else 'ltr') == 'rtl' else Qt.AlignLeft),
                         text)
        painter.end()


class GroupCallWindow(QWidget):
    '''el videochat de un grupo'''

    def __init__(self, manager, room, info):
        QWidget.__init__(self, None, Qt.Window)
        self.manager = manager
        self.session = manager.session
        self.account = room
        self.info = dict(info)
        self.state = None
        self.finished = False
        self.tiles = {}
        self._numbers = {}
        self._preview_stamp = None
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowIcon(utils.app_icon())
        contact = self.session.contacts.safe_get(room)
        self.name = contact.display_name or room
        self.setWindowTitle(_('Video chat - %s') % self.name)

        self.title = QLabel(self.name)
        self.title.setTextFormat(Qt.PlainText)
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        font.setBold(True)
        self.title.setFont(font)
        self.status = QLabel(_('Connecting...'))

        self.grid_box = QWidget()
        self.grid = QGridLayout(self.grid_box)
        self.grid.setSpacing(6)
        self.grid.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.grid_box)

        self.mute = QPushButton(_('Mute'))
        self.mute.setCheckable(True)
        self.mute.setMinimumHeight(34)
        self.mute.clicked.connect(self._toggle_mute)
        self.camera = QPushButton(_('Turn camera on'))
        self.camera.setCheckable(True)
        self.camera.setMinimumHeight(34)
        self.camera.clicked.connect(self._toggle_camera)
        self.end_all = QPushButton(_('End for everyone'))
        self.end_all.setMinimumHeight(34)
        self.end_all.clicked.connect(self._end_all)
        self.leave = QPushButton(_('Leave'))
        self.leave.setMinimumHeight(34)
        self.leave.setStyleSheet(
            'QPushButton { background: #d64541; color: white; border: none;'
            ' border-radius: 17px; padding: 4px 18px; font-weight: bold; }'
            ' QPushButton:hover { background: #e0605c; }')
        self.leave.clicked.connect(self._leave)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        for button in (self.mute, self.camera, self.end_all, self.leave):
            button.setFocusPolicy(Qt.TabFocus)
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.addWidget(self.title)
        layout.addWidget(self.status)
        layout.addWidget(scroll, 1)
        layout.addLayout(buttons)
        self.resize(720, 540)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(1000)
        self.frames = QTimer(self)
        self.frames.timeout.connect(self._check_frames)
        self.frames.start(80)
        self._update_buttons()

    # --- estados ---

    def set_state(self, state, info):
        self.info.update(info)
        self.state = state
        if state == 'active':
            self._update_tiles()
            self._tick()
        self._update_buttons()

    def _update_buttons(self):
        active = self.state == 'active' and not self.finished
        muted = bool(self.info.get('muted'))
        video = bool(self.info.get('video'))
        self.mute.setEnabled(active)
        self.camera.setEnabled(active)
        self.mute.setChecked(muted)
        self.mute.setText(_('Unmute') if muted else _('Mute'))
        self.camera.setChecked(video)
        self.camera.setText(_('Turn camera off') if video
                            else _('Turn camera on'))
        self.end_all.setVisible(bool(self.info.get('admin')) and
                                not self.finished)
        self.end_all.setEnabled(active)
        self.leave.setVisible(not self.finished)

    def _people(self):
        '''los participantes, nosotros primero'''
        people = list(self.info.get('participants') or ())
        mine = [p for p in people if p.get('me')]
        if not mine:
            mine = [{'account': 'me', 'name': _('You'), 'me': True,
                     'muted': bool(self.info.get('muted'))}]
        return mine[:1] + [p for p in people if not p.get('me')]

    def _update_tiles(self):
        people = self._people()
        wanted = [p['account'] for p in people]
        changed = wanted != list(self.tiles)
        if changed:
            for tile in self.tiles.values():
                tile.setParent(None)
                tile.deleteLater()
            self.tiles = {}
            for person in people:
                if person.get('me'):
                    picture = self.session.contacts.me.picture
                    name = _('You')
                else:
                    picture = self.session.contacts.safe_get(
                        person['account']).picture
                    name = person.get('name') or person['account']
                self.tiles[person['account']] = Tile(name, picture,
                                                     person.get('me'))
            columns = max(1, int(math.ceil(math.sqrt(len(self.tiles)))))
            for index, tile in enumerate(self.tiles.values()):
                self.grid.addWidget(tile, index // columns, index % columns)
        for person in people:
            tile = self.tiles.get(person['account'])
            if tile is None:
                continue
            if not person.get('me'):
                tile.name = person.get('name') or person['account']
            muted = bool(self.info.get('muted')) if person.get('me') \
                else bool(person.get('muted'))
            tile.set_state(muted, bool(person.get('hand')))
            if not person.get('video') and not person.get('me'):
                tile.set_image(QImage())
        if not self.info.get('video'):
            for tile in self.tiles.values():
                if tile.me:
                    tile.set_image(QImage())

    def _tick(self):
        if self.finished:
            return
        if self.state != 'active':
            return
        start = self.info.get('start')
        parts = []
        if start:
            parts.append(format_duration(time.time() - start))
        count = len(self.info.get('participants') or ())
        if count:
            parts.append(_('1 participant') if count == 1
                         else _('%d participants') % count)
        if self.info.get('muted'):
            parts.append(_('microphone muted'))
        self.status.setText(u' \u00b7 '.join(parts))

    def _check_frames(self):
        if self.finished:
            return
        # nuestra cámara
        path = self.info.get('preview') if self.info.get('video') else None
        if path:
            try:
                stamp = os.stat(path).st_mtime_ns
            except OSError:
                stamp = None
            if stamp is not None and stamp != self._preview_stamp:
                image = QImage(path)
                if not image.isNull():
                    self._preview_stamp = stamp
                    for tile in self.tiles.values():
                        if tile.me:
                            tile.set_image(image)
        # los demás
        for account, frame in self.session.group_call_frames(
                self.account).items():
            tile = self.tiles.get(account)
            if tile is None or self._numbers.get(account) == frame[3]:
                continue
            self._numbers[account] = frame[3]
            image = frame_to_image(frame[0], frame[1], frame[2])
            if not image.isNull():
                tile.set_image(image)

    def ended(self, info):
        self.info.update(info)
        self.finished = True
        self.frames.stop()
        self.clock.stop()
        reason = info.get('reason')
        texts = {'left': _('You left the video chat'),
                 'closed': _('The video chat ended'),
                 'kicked': _('You were removed from the video chat')}
        if reason == 'failed':
            text = _('Could not join the video chat')
            if info.get('error'):
                text += ': ' + str(info['error'])
        else:
            text = texts.get(reason, _('The video chat ended'))
        self.status.setText(text)
        self.status.setWordWrap(True)
        self._update_buttons()
        self.mute.hide()
        self.camera.hide()
        QTimer.singleShot(CLOSE_AFTER if reason != 'failed' else 6000,
                          self.close)

    # --- botones ---

    def _toggle_mute(self):
        self.session.call_mute(self.account, self.mute.isChecked())

    def _toggle_camera(self):
        self.camera.setEnabled(False)       # hasta que responda
        self.session.call_video(self.account, self.camera.isChecked())

    def _leave(self):
        if not self.finished:
            self.session.call_hangup(self.account)

    def _end_all(self):
        Dialog = extension.get_default('dialog')

        def answer(response, *args):
            from gui.base import stock
            if response == stock.YES:
                self.session.call_end_all(self.account)
        Dialog.yes_no(_('End the video chat for everyone in %s?')
                      % self.name, answer)

    def closeEvent(self, event):
        if not self.finished:
            self.session.call_hangup(self.account)
        self.frames.stop()
        self.clock.stop()
        self.manager.forget(self.account, self)
        QWidget.closeEvent(self, event)


class CallManager(object):
    '''abre y lleva las ventanas de las llamadas de una sesión'''

    def __init__(self, session):
        self.session = session
        self.windows = {}
        try:
            self.sound_player = extension.get_and_instantiate('sound',
                                                              session)
        except Exception:
            self.sound_player = None
        session.signals.call_state.subscribe(self._on_call_state)
        session.call_windows = self

    def _on_call_state(self, account, state, info):
        window = self.windows.get(account)
        if state == 'ended':
            if window is None:
                if info.get('reason') not in ('failed',):
                    return
                window = self._open(account, info)
            window.ended(info)
            return
        if window is None or window.finished:
            window = self._open(account, info)
        window.set_state(state, info)
        if state == 'incoming':
            window.show()
            window.raise_()
            window.activateWindow()
            QApplication.alert(window)

    def _open(self, account, info):
        old = self.windows.pop(account, None)
        if old is not None:
            old.finished = True
            old.close()
        cls = GroupCallWindow if info.get('group') else CallWindow
        window = cls(self, account, info)
        self.windows[account] = window
        window.show()
        return window

    def raise_window(self, account):
        window = self.windows.get(account)
        if window is not None:
            window.show()
            window.raise_()
            window.activateWindow()

    def forget(self, account, window):
        if self.windows.get(account) is window:
            del self.windows[account]

    def close(self):
        try:
            self.session.signals.call_state.unsubscribe(self._on_call_state)
        except Exception:
            pass
        for window in list(self.windows.values()):
            window.close()
        self.windows = {}
