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
