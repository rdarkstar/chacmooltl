# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''utilidades de la interfaz de Qt: imágenes, íconos y texto con formato'''

import os
import re
import unicodedata
import logging

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPainterPath, QImage, \
    QImageReader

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


_SCALED = {}
SCALED_KEPT = 1500      # imágenes reducidas (emojis) que se guardan


def scaled_image(path, size, ratio=1.0):
    '''la imagen reducida con suavizado a size (en puntos de pantalla),
    para las pantallas con más densidad (ratio)'''
    key = (path, size, ratio)
    image = _SCALED.get(key)
    if image is None:
        image = QImage(path)
        pixels = int(round(size * ratio))
        if not image.isNull() and max(image.width(),
                                      image.height()) > pixels:
            image = image.scaled(pixels, pixels, Qt.KeepAspectRatio,
                                 Qt.SmoothTransformation)
            image.setDevicePixelRatio(ratio)
        _SCALED[key] = image
        if len(_SCALED) > SCALED_KEPT:
            # se olvida la más vieja (los dict guardan el orden)
            del _SCALED[next(iter(_SCALED))]
    return image


def scaled_file(path, size):
    '''una copia reducida (con suavizado) de una imagen grande, para los
    textos que Qt dibuja sin poder darle la imagen (etiquetas, lista de
    contactos): así no se ve pixeleada'''
    import tempfile
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    ratio = app.devicePixelRatio() if app is not None else 1.0
    pixels = int(round(size * ratio))
    reader = QImageReader(path)
    original = reader.size()
    if not original.isValid() or max(original.width(),
                                     original.height()) <= pixels * 1.5:
        return path
    folder = os.path.join(tempfile.gettempdir(),
                          'chacmooltl-emoji-%d' % pixels)
    target = os.path.join(folder, os.path.basename(path))
    if not os.path.isfile(target):
        try:
            os.makedirs(folder, exist_ok=True)
            image = reader.read().scaled(pixels, pixels, Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation)
            image.save(target, 'PNG')
        except Exception:
            return path
    return target


def emote_img(path, size=16):
    '''etiqueta <img> para un emoticono'''
    from urllib.parse import quote
    path = scaled_file(strip_file_uri(path), size)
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


def _mix_colors(a, b, amount):
    from PySide6.QtGui import QColor
    return QColor(int(a.red() + (b.red() - a.red()) * amount),
                  int(a.green() + (b.green() - a.green()) * amount),
                  int(a.blue() + (b.blue() - a.blue()) * amount))


def focus_frame(widget, radius=3):
    '''envuelve widget (un cuadro donde se escribe) en un marco que se
    pinta con una línea del color de resaltado del sistema cuando tiene
    el foco, como en Gajim; sin foco, una línea suave. Para los cuadros de
    varias líneas (QTextEdit), que el estilo no marca; los de una línea
    (QLineEdit) ya traen su marco de foco nativo.'''
    from PySide6.QtCore import QEvent, QRectF
    from PySide6.QtGui import QColor, QPalette, QPen
    from PySide6.QtWidgets import QFrame, QVBoxLayout, QLineEdit

    class FocusFrame(QFrame):
        def __init__(self, child):
            QFrame.__init__(self)
            self.child = child
            self.focused = False
            layout = QVBoxLayout(self)
            layout.setContentsMargins(3, 3, 3, 3)
            layout.setSpacing(0)
            layout.addWidget(child)
            if isinstance(child, QLineEdit):
                child.setFrame(False)
            elif isinstance(child, QFrame):
                child.setFrameShape(QFrame.NoFrame)
            child.installEventFilter(self)
            self.setFocusProxy(child)

        def eventFilter(self, obj, event):
            kind = event.type()
            if kind in (QEvent.FocusIn, QEvent.FocusOut):
                self.focused = kind == QEvent.FocusIn
                self.update()
            elif kind in (QEvent.HideToParent, QEvent.ShowToParent):
                # el marco se muestra y se oculta junto con el cuadro
                self.setVisible(kind == QEvent.ShowToParent)
            return False

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            palette = self.palette()
            base = palette.color(QPalette.Base)
            painter.setBrush(base)
            if self.focused and self.window().isActiveWindow():
                # el mismo tono que el marco de foco nativo de los campos
                # de una línea (estilo Fusion): línea exterior un poco más
                # oscura que el resaltado y una interior semitransparente
                highlight = palette.color(QPalette.Highlight)
                rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
                painter.setPen(QPen(highlight.darker(125), 1))
                painter.drawRoundedRect(rect, radius, radius)
                inner = QColor(highlight)
                inner.setAlpha(110)
                pen = QPen(inner, 1)
                painter.setBrush(Qt.NoBrush)
                rect = rect.adjusted(1, 1, -1, -1)
            else:
                pen = QPen(_mix_colors(palette.color(QPalette.Window),
                                       palette.color(QPalette.WindowText),
                                       0.28), 1)
                rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setPen(pen)
            painter.drawRoundedRect(rect, radius, radius)
            painter.end()

    return FocusFrame(widget)


def accent_tab_bar():
    '''barra de pestañas que marca la pestaña activa con una línea del
    color de resaltado del lado de afuera (arriba si las pestañas están
    arriba), como en Gajim'''
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QTabBar

    class AccentTabBar(QTabBar):
        def paintEvent(self, event):
            QTabBar.paintEvent(self, event)
            index = self.currentIndex()
            if index < 0:
                return
            rect = self.tabRect(index)
            painter = QPainter(self)
            color = self.palette().color(QPalette.Highlight)
            if not self.window().isActiveWindow():
                color = _mix_colors(self.palette().color(QPalette.Window),
                                    color, 0.55)
            shape = self.shape()
            thick = 3
            if shape in (QTabBar.RoundedSouth, QTabBar.TriangularSouth):
                line = rect.adjusted(1, rect.height() - thick, -1, 0)
            elif shape in (QTabBar.RoundedWest, QTabBar.TriangularWest):
                line = rect.adjusted(0, 1, thick - rect.width(), -1)
            elif shape in (QTabBar.RoundedEast, QTabBar.TriangularEast):
                line = rect.adjusted(rect.width() - thick, 1, 0, -1)
            else:
                line = rect.adjusted(1, 0, -1, thick - rect.height())
            painter.fillRect(line, color)
            painter.end()

    return AccentTabBar()


def _luminance(color):
    '''brillo de un color e3, de 0 (negro) a 1 (blanco). Algunos diálogos
    viejos guardaban los componentes en 16 bits (0-65535).'''
    parts = [color.red, color.green, color.blue]
    if max(parts) > 255:
        parts = [p / 257.0 for p in parts]
    red, green, blue = parts
    return (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0


def readable_color(color):
    '''el color con que conviene mostrar un texto del color e3 color: si
    casi no se distingue del fondo del tema (negro en un tema oscuro,
    blanco o muy claro en uno claro), el color de texto del tema; si se
    lee bien (verde, azul, rojo...), el mismo. Se lee de la paleta de la
    aplicación, no de un widget, porque un widget con color propio ya no
    dice cuál es el del tema.'''
    import e3
    from PySide6.QtGui import QPalette, QGuiApplication
    palette = QGuiApplication.palette()
    text = palette.color(QPalette.Text)
    base = palette.color(QPalette.Base)
    theme = e3.base.Color(text.red(), text.green(), text.blue())
    if color is None:
        return theme
    try:
        brightness = _luminance(color)
    except Exception:
        return color
    dark_theme = (0.299 * base.red() + 0.587 * base.green() +
                  0.114 * base.blue()) / 255.0 < 0.5
    if dark_theme and brightness < 0.35:
        return theme
    if not dark_theme and brightness > 0.75:
        return theme
    return color


# --- dirección del texto (árabe, hebreo, persa) ---

_TAG_RE = re.compile(r'<[^>]+>')
_TIME_RE = re.compile(r'^\s*\[?\d{1,2}:\d{2}(?::\d{2})?\]?')


def text_direction(text, default='ltr'):
    '''«rtl» o «ltr» según la primera letra con dirección del texto
    (hebreo, árabe, persa: rtl); default si no tiene ninguna (solo números
    o emojis)'''
    for char in text or '':
        kind = unicodedata.bidirectional(char)
        if kind in ('R', 'AL'):
            return 'rtl'
        if kind == 'L':
            return 'ltr'
    return default


def html_direction(html, default='ltr'):
    '''text_direction del texto de un mensaje en HTML, sin la hora'''
    import html as html_module
    text = html_module.unescape(_TAG_RE.sub(' ', html or ''))
    return text_direction(_TIME_RE.sub('', text), default)


def is_rtl(widget=None):
    '''True si la ventana (o el programa) va de derecha a izquierda'''
    from PySide6.QtWidgets import QApplication
    direction = widget.layoutDirection() if widget is not None else \
        QApplication.layoutDirection()
    return direction == Qt.RightToLeft
