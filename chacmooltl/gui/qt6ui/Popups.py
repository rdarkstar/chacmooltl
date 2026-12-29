# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Ventanas emergentes propias de Chac Mool TL (estilo de los messenger
clásicos), en Qt.

- aparecen en la esquina inferior (o superior) derecha del área de
  trabajo, entran deslizándose y salen desvaneciéndose;
- si llegan varias se apilan (hasta MAX_VISIBLE; las demás esperan);
- si el mismo contacto escribe otra vez, se agrega a su ventana;
- con el ratón encima no se cierran; al hacer clic se abre la conversación.

Configuración (la pone configure() con la de la cuenta):
  s_popup_position   'bottom-right' (por omisión) o 'top-right'
  i_popup_seconds    segundos que se muestran (por omisión 7)
'''

import logging

from PySide6.QtCore import (Qt, QTimer, QPoint, QPropertyAnimation,
                            QEasingCurve, QRectF)
from PySide6.QtGui import (QPainter, QLinearGradient, QColor, QPen,
                           QPainterPath, QGuiApplication)
from PySide6.QtWidgets import (QWidget, QLabel, QHBoxLayout, QVBoxLayout,
                               QToolButton)

import Info

from . import utils

log = logging.getLogger('qt6ui.Popups')

WIDTH = 300
AVATAR = 52
MARGIN = 12
GAP = 8
RADIUS = 10
MAX_VISIBLE = 4
MAX_LINES = 4
SLIDE = 36
ANIM_MS = 220
FADE_MS = 260
HEADER_H = 26

HEADER_TOP = QColor.fromRgbF(0.83, 0.95, 0.90)
HEADER_BOTTOM = QColor.fromRgbF(0.68, 0.88, 0.79)
BODY_TOP = QColor.fromRgbF(1.00, 0.985, 0.965)
BODY_BOTTOM = QColor.fromRgbF(1.00, 0.925, 0.875)
BORDER = QColor.fromRgbF(0.84, 0.58, 0.45)
HEADER_TEXT = '#2f6f5a'
TITLE_TEXT = '#4a2c1f'
BODY_TEXT = '#5b4034'

_config = None
_visible = []
_queue = []
QUEUE_MAX = 10


def configure(config):
    global _config
    _config = config


def _position():
    if _config is not None:
        value = _config.get_or_set('s_popup_position', 'bottom-right')
        if value in ('bottom-right', 'top-right'):
            return value
    return 'bottom-right'


def _seconds():
    if _config is not None:
        try:
            return max(2, int(_config.get_or_set('i_popup_seconds', 7)))
        except (TypeError, ValueError):
            pass
    return 7


def _join(old, new):
    lines = (old + '\n' + new).strip('\n').split('\n')
    return '\n'.join(lines[-MAX_LINES:])


def QtPopup(title, text, picture_path=None, const=None, callback=None,
            tooltip=None):
    '''muestra una ventana emergente (misma firma que los demás sistemas
    de notificación del programa)'''
    import re
    title = title or ''
    text = re.sub('<[^>]+>', '', text or '')
    for toast in _visible:
        if toast.title == title and not toast.closing:
            toast.append_text(text)
            return
    for item in _queue:
        if item[0] == title:
            item[1] = _join(item[1], text)
            return
    if len(_visible) >= MAX_VISIBLE:
        _queue.append([title, text, picture_path, callback])
        # muchos avisos de golpe: solo los más recientes esperan su turno
        del _queue[:-QUEUE_MAX]
        return
    try:
        Toast(title, text, picture_path, callback).appear()
    except Exception:
        log.exception('could not show the pop-up')


QtPopup.NAME = 'Chac Mool TL pop-ups'
QtPopup.DESCRIPTION = 'Chac Mool TL pop-up notifications (classic ' \
                      'messenger style)'
QtPopup.AUTHOR = 'Chac Mool TL'
QtPopup.WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'
QtPopup.IS_POPUP = True
QtPopup.configure = configure


def _workarea():
    screen = QGuiApplication.primaryScreen()
    return screen.availableGeometry()


def _relayout(animate=True):
    area = _workarea()
    bottom = _position() == 'bottom-right'
    offset = 0
    for toast in _visible:
        height = toast.height()
        x = area.x() + area.width() - toast.width() - MARGIN
        if bottom:
            y = area.y() + area.height() - MARGIN - offset - height
        else:
            y = area.y() + MARGIN + offset
        toast.target = QPoint(x, y)
        if animate and toast.shown:
            toast.glide_to(toast.target)
        offset += height + GAP


class Toast(QWidget):
    '''una ventana emergente'''

    def __init__(self, title, text, picture_path, callback):
        QWidget.__init__(self, None, Qt.ToolTip | Qt.FramelessWindowHint |
                         Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.title = title
        self.text = text
        self.callback = callback
        self.closing = False
        self.shown = False
        self.target = QPoint(0, 0)
        self._hover = False
        self._anim_pos = None
        self._anim_opacity = None
        self.setFixedWidth(WIDTH)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

        header = QHBoxLayout()
        header.setContentsMargins(10, 0, 4, 0)
        app = QLabel('<span style="color: %s; font-weight: bold">'
                     '<small>%s</small></span>' % (
                         HEADER_TEXT, utils.escape(Info.EMESENE_NAME)))
        close = QToolButton()
        close.setAutoRaise(True)
        close.setText('×')
        close.setStyleSheet('QToolButton { color: %s; font-weight: bold; '
                            'border: none; }' % HEADER_TEXT)
        close.setToolTip(_('Close'))
        close.clicked.connect(self.dismiss)
        header.addWidget(app, 1)
        header.addWidget(close)
        header_widget = QWidget()
        header_widget.setFixedHeight(HEADER_H)
        header_widget.setLayout(header)

        body = QHBoxLayout()
        body.setContentsMargins(12, 10, 12, 12)
        body.setSpacing(10)
        picture = utils.strip_file_uri(picture_path or '')
        if utils.file_readable(picture):
            avatar = QLabel()
            avatar.setPixmap(utils.avatar_pixmap(picture, AVATAR))
            avatar.setAlignment(Qt.AlignTop)
            body.addWidget(avatar)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        self.title_label = QLabel('<span style="color: %s; font-weight: '
                                  'bold">%s</span>' % (TITLE_TEXT,
                                                       utils.escape(title)))
        self.text_label = QLabel()
        self.text_label.setWordWrap(True)
        self.text_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        texts.addWidget(self.title_label)
        texts.addWidget(self.text_label)
        texts.addStretch(1)
        body.addLayout(texts, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header_widget)
        layout.addLayout(body)
        self._set_text()

    def _set_text(self):
        self.text_label.setText('<span style="color: %s">%s</span>' % (
            BODY_TEXT, utils.escape(self.text).replace('\n', '<br>')))
        self.text_label.setVisible(bool(self.text))
        self.adjustSize()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS, RADIUS)
        body = QLinearGradient(0, 0, 0, self.height())
        body.setColorAt(0, BODY_TOP)
        body.setColorAt(1, BODY_BOTTOM)
        painter.fillPath(path, body)
        painter.save()
        painter.setClipPath(path)
        header = QLinearGradient(0, 0, 0, HEADER_H)
        header.setColorAt(0, HEADER_TOP)
        header.setColorAt(1, HEADER_BOTTOM)
        painter.fillRect(0, 0, self.width(), HEADER_H, header)
        painter.fillRect(0, 0, self.width(), 1, QColor(255, 255, 255, 140))
        painter.restore()
        painter.setPen(QPen(BORDER, 1.2))
        painter.drawPath(path)

    # --- aparecer / desaparecer ---

    def appear(self):
        _visible.append(self)
        self.adjustSize()
        _relayout(animate=False)
        start = QPoint(self.target)
        start.setY(start.y() + (SLIDE if _position() == 'bottom-right'
                                else -SLIDE))
        self.move(start)
        self.setWindowOpacity(0.0)
        self.show()
        self.shown = True
        self._animate_to(self.target, 1.0, ANIM_MS)
        self._start_timer()

    def append_text(self, text):
        self.text = _join(self.text, text)
        self._set_text()
        self._start_timer()
        QTimer.singleShot(0, _relayout)

    def glide_to(self, point):
        self._animate_to(point, None, ANIM_MS)

    def _animate_to(self, point, opacity, duration, done=None):
        if point is not None:
            self._anim_pos = QPropertyAnimation(self, b'pos', self)
            self._anim_pos.setDuration(duration)
            self._anim_pos.setEndValue(point)
            self._anim_pos.setEasingCurve(QEasingCurve.OutCubic)
            self._anim_pos.start()
        if opacity is not None:
            self._anim_opacity = QPropertyAnimation(self, b'windowOpacity',
                                                    self)
            self._anim_opacity.setDuration(duration)
            self._anim_opacity.setEndValue(opacity)
            self._anim_opacity.setEasingCurve(QEasingCurve.OutCubic)
            if done is not None:
                self._anim_opacity.finished.connect(done)
            self._anim_opacity.start()

    def dismiss(self):
        if self.closing:
            return
        self.closing = True
        self._timer.stop()
        self._animate_to(None, 0.0, FADE_MS, self._destroyed)

    def _destroyed(self):
        if self in _visible:
            _visible.remove(self)
        self.close()
        while _queue and len(_visible) < MAX_VISIBLE:
            title, text, picture, callback = _queue.pop(0)
            Toast(title, text, picture, callback).appear()
        _relayout()

    # --- tiempo, ratón y clic ---

    def _start_timer(self):
        self._timer.stop()
        if not self._hover:
            self._timer.start(_seconds() * 1000)

    def enterEvent(self, event):
        self._hover = True
        self._timer.stop()

    def leaveEvent(self, event):
        self._hover = False
        self._start_timer()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        callback = self.callback
        self.dismiss()
        if callback is not None:
            try:
                callback()
            except Exception:
                log.exception('notification callback failed')
