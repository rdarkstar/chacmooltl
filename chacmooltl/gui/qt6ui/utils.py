# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''utilidades de la interfaz de Qt: imágenes, íconos y texto con formato'''

import os
import logging

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPainterPath, QImage

import extension
import gui
from gui.base import MarkupParser

log = logging.getLogger('qt6ui.utils')


class QtTags(object):
    '''cómo se escriben en HTML de Qt las etiquetas de formato de la lista
    de contactos ([$b], [$small], [$COLOR=...])'''
    NEWLINE = '<br>'
    FONT_SIZE_SMALL = 'style="font-size: small"'
    FONT_WEIGHT_BOLD = 'style="font-weight: bold"'
    FONT_STYLE_ITALIC = 'style="font-style: italic"'

    @staticmethod
    def FONT_COLOR(color):
        return 'style="color: %s"' % color

extension.implements('toolkit tags', QtTags)


def file_readable(path):
    '''True si path es un archivo que se puede leer'''
    return bool(path) and os.path.isfile(path) and os.access(path, os.R_OK)


def strip_file_uri(path):
    '''quita el "file://" del principio de una ruta, si lo tiene'''
    if path and path.startswith('file://'):
        from urllib.parse import unquote
        return unquote(path[7:])
    return path


def pixmap(path, size=None):
    '''QPixmap de un archivo (vacío si no se puede leer), escalado a
    size x size si se da size'''
    path = strip_file_uri(path)
    pix = QPixmap()
    if file_readable(path):
        pix.load(path)
    if pix.isNull():
        return pix
    if size:
        pix = pix.scaled(size, size, Qt.KeepAspectRatio,
                         Qt.SmoothTransformation)
    return pix


def icon(path):
    '''QIcon de un archivo de imagen'''
    path = strip_file_uri(path)
    if file_readable(path):
        return QIcon(path)
    return QIcon()


def status_icon(stat):
    '''ícono del tema para un estado (e3.status)'''
    return icon(gui.theme.image_theme.status_icons.get(stat))


def app_icon():
    '''ícono del programa en varios tamaños'''
    theme = gui.theme.image_theme
    result = QIcon()
    for path in (theme.logo16, theme.logo32, theme.logo48, theme.logo):
        if file_readable(path):
            result.addFile(path)
    return result


def avatar_pixmap(path, size, blocked=False, radius_factor=0.12):
    '''foto de un contacto (o la genérica), cuadrada, con esquinas
    redondeadas; en gris si el contacto está bloqueado. path puede ser
    también la imagen misma en bytes (p. ej. la foto de un vCard)'''
    image = QImage()
    if isinstance(path, (bytes, bytearray)):
        image = QImage.fromData(bytes(path))
    if image.isNull():
        path = strip_file_uri(path) if isinstance(path, str) else ''
        if not file_readable(path):
            theme = gui.theme.image_theme
            path = theme.user_def_imagetool if size > 32 else theme.user
        image = QImage(path)
    if image.isNull():
        image = QImage(gui.theme.image_theme.user)
    if image.isNull():
        return QPixmap()

    image = image.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                         Qt.SmoothTransformation)
    # recortar al centro
    x = (image.width() - size) // 2
    y = (image.height() - size) // 2
    image = image.copy(x, y, size, size)
    if blocked:
        image = image.convertToFormat(QImage.Format_Grayscale8) \
                     .convertToFormat(QImage.Format_ARGB32)

    result = QPixmap(size, size)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    clip = QPainterPath()
    radius = size * radius_factor
    clip.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(clip)
    painter.drawImage(0, 0, image)
    if blocked:
        overlay = QPixmap(gui.theme.image_theme.blocked_overlay)
        if not overlay.isNull():
            painter.setClipping(False)
            painter.drawPixmap(size - overlay.width(), size - overlay.height(),
                               overlay)
    painter.end()
    return result


def escape(text):
    '''escapa el texto para meterlo en HTML'''
    return MarkupParser.escape(text or '')


def markup_to_html(markup, emoticons=True):
    '''convierte un texto con las etiquetas de la lista de contactos
    ([$b], [$small], [$COLOR=...], saltos de línea) ya escapado, a HTML de
    Qt, con los emoticonos como imágenes'''
    html = MarkupParser.replace_markup(markup)
    if emoticons:
        try:
            html = ''.join(MarkupParser.replace_emoticons(html))
        except Exception:
            log.exception('could not replace emoticons')
    return html.replace('\n', '<br>')


def emote_img(path, size=16):
    '''etiqueta <img> para un emoticono'''
    from urllib.parse import quote
    path = strip_file_uri(path)
    return '<img src="file://%s" width="%d" height="%d" ' \
           'style="vertical-align: middle">' % (quote(path), size, size)


def set_clipboard(text):
    '''copia texto al portapapeles'''
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.clipboard().setText(text or '')


def icon_size(size):
    return QSize(size, size)


def lock_image(size, closed=True, color=None, warning=False):
    '''candado dibujado (para el cifrado): cerrado o abierto; con un
    signo de admiración rojo si algo impide mandar el mensaje'''
    from PySide6.QtGui import QColor, QPen
    from PySide6.QtCore import QRectF
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    body_color = QColor(color or ('#2e8b57' if closed else '#8a8a8a'))
    unit = size / 16.0
    # arco
    pen = QPen(body_color.darker(115), max(1.2, 1.9 * unit))
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    arc = QRectF(4.5 * unit, 1.5 * unit, 7 * unit, 8 * unit)
    if closed:
        painter.drawArc(arc, 0, 180 * 16)
        painter.drawLine(int(4.5 * unit), int(5.5 * unit), int(4.5 * unit),
                         int(8 * unit))
        painter.drawLine(int(11.5 * unit), int(5.5 * unit),
                         int(11.5 * unit), int(8 * unit))
    else:
        painter.drawArc(arc.translated(3 * unit, -0.8 * unit), 0, 180 * 16)
        painter.drawLine(int(14.5 * unit), int(4.7 * unit),
                         int(14.5 * unit), int(7 * unit))
    # cuerpo
    painter.setPen(Qt.NoPen)
    painter.setBrush(body_color)
    painter.drawRoundedRect(QRectF(2.5 * unit, 7.5 * unit, 11 * unit,
                                   7.5 * unit), 1.5 * unit, 1.5 * unit)
    painter.setBrush(QColor('#ffffff'))
    painter.drawEllipse(QRectF(7 * unit, 9.8 * unit, 2 * unit, 2 * unit))
    if warning:
        painter.setBrush(QColor('#d0312d'))
        painter.drawEllipse(QRectF(8.5 * unit, 8.5 * unit, 7.5 * unit,
                                   7.5 * unit))
        painter.setPen(QPen(QColor('#ffffff'), max(1.2, 1.4 * unit)))
        painter.drawLine(int(12.25 * unit), int(10 * unit),
                         int(12.25 * unit), int(13 * unit))
        painter.drawPoint(int(12.25 * unit), int(14.6 * unit))
    painter.end()
    return image


def lock_icon(size, closed=True, warning=False):
    return QIcon(QPixmap.fromImage(lock_image(size, closed,
                                              warning=warning)))
