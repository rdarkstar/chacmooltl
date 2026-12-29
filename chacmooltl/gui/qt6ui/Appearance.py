# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Apariencia de las ventanas: la del sistema o «Luna», con los colores de
los mensajeros de los 2000 (ventanas beige, selección azul, botones
redondeados con brillo naranja al pasar el ratón, pestañas con raya
naranja, casillas con palomita verde).

Solo cambia colores y formas, con la paleta y una hoja de estilos de Qt
sobre el estilo Fusion (igual en Linux y Windows). Las imágenes chicas que
necesita (flechas, palomita) se dibujan aquí mismo al aplicarla: no se usa
ningún gráfico ajeno.
'''

import logging
import os

from PySide6.QtCore import Qt, QPointF, QRectF, QStandardPaths
from PySide6.QtGui import QColor, QPalette, QPainter, QPen, QPixmap, \
    QPainterPath

log = logging.getLogger('qt6ui.Appearance')

SYSTEM = 'system'
LUNA = 'luna'
LUNA_M = 'luna_m'      # Luna con partes del azul del Messenger original
NAMES = (SYSTEM, LUNA, LUNA_M)

_original = {}     # estilo y paleta del sistema, para volver a ellos
_current = [SYSTEM]


def labels():
    return [(SYSTEM, _('System')), (LUNA, _('Luna (classic)')),
            (LUNA_M, _('Luna M'))]


def current():
    return _current[0]


def apply(name):
    '''pone la apariencia name en todo el programa (al momento)'''
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    if name not in NAMES:
        name = SYSTEM
    if not _original:
        _original['style'] = app.style().name()
        _original['palette'] = QPalette(app.palette())
        _original['sheet'] = app.styleSheet()
    if name == _current[0] and name == SYSTEM:
        return
    try:
        if name in (LUNA, LUNA_M):
            app.setStyle('Fusion')
            app.setPalette(luna_palette())
            sheet = luna_sheet(_assets())
            if name == LUNA_M:
                sheet += LUNA_M_SHEET
            app.setStyleSheet(sheet)
        else:
            app.setStyleSheet(_original['sheet'])
            app.setStyle(_original['style'])
            app.setPalette(_original['palette'])
    except Exception:
        log.exception('could not apply the appearance %s', name)
        return
    _current[0] = name
    refresh()


def refresh():
    '''que lo que arma colores por su cuenta (las burbujas) los vuelva a
    hacer (cambió la apariencia o el color de las burbujas)'''
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.allWidgets():
        method = getattr(widget, 'appearance_changed', None)
        if method is not None:
            try:
                method()
            except Exception:
                pass


def bubble_theme():
    '''colores propios de las burbujas de la conversación, o None si se
    sacan de la paleta (del sistema, Luna)'''
    if _current[0] != LUNA_M:
        return None
    return dict(LUNA_M_BUBBLES)


# --- Luna M: lo de Luna, con el azul claro del Messenger original en la
# parte de tu foto y nombre (ventana principal) y en la ventana de la
# conversación; burbujas azul marino (las tuyas) y beige (las del otro)

LUNA_M_BLUE = '#eef4ff'

LUNA_M_BUBBLES = {
    'background': '#ffffff',        # el fondo de los mensajes
    'outgoing': '#213c68',          # (el texto va en blanco: TextBox ve
    'incoming': '#ece9d8',          # que el negro no se leería)
}

LUNA_M_SHEET = '''
UserPanel { background: %(blue)s; }
Conversation, ConversationManager { background: %(blue)s; }
ConversationManager::pane { background: %(blue)s; border: none; }
ConversationToolbar { background: %(blue)s; border: none; }
Conversation QSplitter::handle { background: %(blue)s; }
''' % {'blue': LUNA_M_BLUE}


# --- Luna ---

COLORS = {
    'window': '#ece9d8',
    'face_top': '#ffffff',
    'face_bottom': '#d6d0c5',
    'border': '#003c74',
    'field_border': '#7f9db9',
    'select': '#316ac5',
    'hover': '#f8b330',
    'hover_dark': '#e59700',
    'menu_border': '#aca899',
    'tab_border': '#919b9c',
    'tab_top': '#e68b2c',
    'frame': '#d0d0bf',
    'title': '#0046d5',
    'disabled': '#aca899',
    'check': '#21a121',
    'scroll_track': '#f3f1ec',
    'scroll_thumb_top': '#c8d6fb',
    'scroll_thumb_bottom': '#b1c8f8',
    'scroll_border': '#a0b5e6',
    'arrow': '#4d6185',
}


def luna_palette():
    c = COLORS
    palette = QPalette()
    roles = {
        QPalette.Window: c['window'], QPalette.WindowText: '#000000',
        QPalette.Base: '#ffffff', QPalette.AlternateBase: '#f4f3ee',
        QPalette.ToolTipBase: '#ffffe1', QPalette.ToolTipText: '#000000',
        QPalette.Text: '#000000', QPalette.Button: c['window'],
        QPalette.ButtonText: '#000000', QPalette.BrightText: '#ffffff',
        QPalette.Highlight: c['select'], QPalette.HighlightedText: '#ffffff',
        QPalette.Link: '#0000ff', QPalette.LinkVisited: '#800080',
        QPalette.Light: '#ffffff', QPalette.Midlight: '#f1efe2',
        QPalette.Mid: c['menu_border'], QPalette.Dark: '#716f64',
        QPalette.Shadow: '#000000', QPalette.PlaceholderText: '#808080',
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(c['disabled']))
    palette.setColor(QPalette.Inactive, QPalette.Highlight,
                     QColor(c['select']))
    return palette


def _assets():
    '''dibuja (una vez) las imágenes chicas y devuelve sus rutas'''
    base = QStandardPaths.writableLocation(QStandardPaths.CacheLocation) \
        or os.path.join(os.path.expanduser('~'), '.cache', 'chacmooltl')
    folder = os.path.join(base, 'luna-1')
    os.makedirs(folder, exist_ok=True)
    paths = {}
    makers = {
        'check': _draw_check, 'check_disabled': _draw_check_disabled,
        'radio': _draw_radio, 'radio_disabled': _draw_radio_disabled,
        'down': lambda p: _draw_arrow(p, 'down'),
        'up': lambda p: _draw_arrow(p, 'up'),
        'left': lambda p: _draw_arrow(p, 'left'),
        'right': lambda p: _draw_arrow(p, 'right'),
        'combo': _draw_combo_arrow,
    }
    for name, maker in makers.items():
        path = os.path.join(folder, name + '.png')
        if not os.path.exists(path):
            pixmap = QPixmap(26, 26)        # el doble: se ve bien en HiDPI
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(2, 2)
            maker(painter)
            painter.end()
            pixmap.save(path, 'PNG')
        paths[name] = path.replace('\\', '/')
    return paths


def _draw_check(painter, color=None):
    pen = QPen(QColor(color or COLORS['check']), 2.2, Qt.SolidLine,
               Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    path = QPainterPath(QPointF(3.2, 6.6))
    path.lineTo(5.4, 9.0)
    path.lineTo(9.8, 3.8)
    painter.drawPath(path)


def _draw_check_disabled(painter):
    _draw_check(painter, COLORS['disabled'])


def _draw_radio(painter, color=None):
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color or COLORS['check']))
    painter.drawEllipse(QRectF(3.5, 3.5, 6, 6))


def _draw_radio_disabled(painter):
    _draw_radio(painter, COLORS['disabled'])


def _draw_arrow(painter, direction, color=None):
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color or COLORS['arrow']))
    points = {
        'down': [(3.5, 5), (9.5, 5), (6.5, 8.5)],
        'up': [(3.5, 8), (9.5, 8), (6.5, 4.5)],
        'left': [(8, 3.5), (8, 9.5), (4.5, 6.5)],
        'right': [(5, 3.5), (5, 9.5), (8.5, 6.5)],
    }[direction]
    painter.drawPolygon([QPointF(x, y) for x, y in points])


def _draw_combo_arrow(painter):
    _draw_arrow(painter, 'down', '#ffffff')


def luna_sheet(a):
    c = dict(COLORS)
    c.update({'a_' + key: value for key, value in a.items()})
    return '''
QToolTip {
    color: #000000; background-color: #ffffe1; border: 1px solid #000000;
    padding: 2px;
}

/* botones: redondeados, con degradado; naranja al pasar el ratón */
QPushButton {
    color: #000000;
    border: 1px solid %(border)s;
    border-radius: 3px;
    padding: 3px 12px;
    min-height: 17px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 %(face_top)s, stop:0.85 #ecebe6, stop:1 %(face_bottom)s);
}
QPushButton:hover {
    border: 1px solid %(hover_dark)s;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #fff0cf, stop:0.12 %(face_top)s, stop:0.85 #ecebe6,
        stop:1 %(hover)s);
}
QPushButton:pressed, QPushButton:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #d5d2ca, stop:0.2 #e3e2da, stop:1 #ecebe6);
}
QPushButton:default {
    border: 1px solid %(select)s;
}
QPushButton:disabled {
    color: %(disabled)s;
    border-color: #c9c7ba;
    background: #f5f4ea;
}
QPushButton:flat {
    border: none; background: transparent;
}
QPushButton:flat:hover {
    border: 1px solid %(hover_dark)s; background: #fff6e0;
}

QToolButton {
    border: 1px solid transparent; border-radius: 3px; padding: 2px;
    background: transparent;
}
QToolButton:hover {
    border: 1px solid %(menu_border)s;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #e6e4d6);
}
QToolButton:pressed, QToolButton:checked {
    border: 1px solid %(menu_border)s; background: #e3e2da;
}

/* campos para escribir */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox,
QDateEdit, QTimeEdit, QDateTimeEdit {
    border: 1px solid %(field_border)s;
    background: #ffffff;
    selection-background-color: %(select)s;
    selection-color: #ffffff;
}
QLineEdit { padding: 2px 3px; }
QLineEdit:disabled, QSpinBox:disabled, QTextEdit:disabled {
    background: %(window)s; color: %(disabled)s;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 15px; border: 1px solid #b9c9ef;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #e6eefc, stop:1 #c1d3fb);
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #fdffff, stop:1 #d2e2fd);
}
QSpinBox::up-arrow { image: url(%(a_up)s); width: 9px; height: 9px; }
QSpinBox::down-arrow { image: url(%(a_down)s); width: 9px; height: 9px; }

/* desplegables: el botón azul a la derecha */
QComboBox {
    border: 1px solid %(field_border)s;
    background: #ffffff;
    padding: 2px 4px;
    min-height: 17px;
    selection-background-color: %(select)s;
}
QComboBox:disabled { background: %(window)s; color: %(disabled)s; }
QComboBox::drop-down {
    subcontrol-origin: padding; subcontrol-position: top right;
    width: 17px;
    border: 1px solid #bacbf5; border-radius: 2px; margin: 1px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #b6cbf9, stop:0.5 #8eaef1, stop:1 #6d94e8);
}
QComboBox::drop-down:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #d2e0fd, stop:0.5 #a9c3f8, stop:1 #87a9f0);
}
QComboBox::down-arrow { image: url(%(a_combo)s); width: 11px; height: 11px; }
QComboBox QAbstractItemView {
    border: 1px solid #000000; background: #ffffff;
    selection-background-color: %(select)s; selection-color: #ffffff;
}

/* casillas y botones de opción */
QCheckBox, QRadioButton { spacing: 6px; }
QCheckBox::indicator {
    width: 13px; height: 13px;
    border: 1px solid #1c5180;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #dcdcd7, stop:1 #ffffff);
}
QCheckBox::indicator:hover { border: 1px solid %(hover_dark)s; }
QCheckBox::indicator:checked { image: url(%(a_check)s); }
QCheckBox::indicator:disabled {
    border-color: #cac8bb; background: #ffffff;
}
QCheckBox::indicator:checked:disabled { image: url(%(a_check_disabled)s); }
QRadioButton::indicator {
    width: 13px; height: 13px; border-radius: 7px;
    border: 1px solid #1c5180;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #dcdcd7, stop:1 #ffffff);
}
QRadioButton::indicator:hover { border: 1px solid %(hover_dark)s; }
QRadioButton::indicator:checked { image: url(%(a_radio)s); }
QRadioButton::indicator:checked:disabled {
    image: url(%(a_radio_disabled)s);
}

/* menús */
QMenuBar { background: %(window)s; border-bottom: 1px solid #d8d2bd; }
QMenuBar::item { padding: 3px 8px; background: transparent; }
QMenuBar::item:selected { background: %(select)s; color: #ffffff; }
QMenu {
    background: #ffffff; border: 1px solid %(menu_border)s; padding: 2px;
}
QMenu::item { padding: 3px 22px 3px 22px; }
QMenu::item:selected { background: %(select)s; color: #ffffff; }
QMenu::item:disabled { color: %(disabled)s; }
QMenu::separator { height: 1px; background: %(menu_border)s; margin: 3px 2px; }

/* pestañas: la elegida, blanca con una raya naranja arriba */
QTabWidget::pane {
    border: 1px solid %(tab_border)s; background: #fcfcfe; top: -1px;
}
QTabBar::tab {
    border: 1px solid %(tab_border)s; border-bottom: none;
    border-top-left-radius: 3px; border-top-right-radius: 3px;
    padding: 3px 10px; margin-right: 1px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #ecebe5);
}
QTabBar::tab:hover { border-top: 2px solid %(hover)s; }
QTabBar::tab:selected {
    background: #fcfcfe; border-top: 3px solid %(tab_top)s;
    margin-bottom: -1px;
}
QTabBar::tab:!selected { margin-top: 2px; }

/* marcos con título */
QGroupBox {
    border: 1px solid %(frame)s; border-radius: 4px;
    margin-top: 8px; padding-top: 6px;
}
QGroupBox::title {
    subcontrol-origin: margin; left: 8px; padding: 0 3px;
    color: %(title)s;
}

/* listas y árboles */
QListView, QTreeView, QTableView, QListWidget, QTreeWidget {
    background: #ffffff; border: 1px solid %(field_border)s;
    selection-background-color: %(select)s; selection-color: #ffffff;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #ebeadb);
    border: none; border-right: 1px solid #d6d2c2;
    border-bottom: 3px solid #d6d2c2; padding: 3px 6px;
}
QHeaderView::section:hover { border-bottom: 3px solid %(hover)s; }

/* barras de desplazamiento: azul claro */
QScrollBar:vertical {
    width: 17px; background: %(scroll_track)s; margin: 17px 0 17px 0;
    border: none;
}
QScrollBar:horizontal {
    height: 17px; background: %(scroll_track)s; margin: 0 17px 0 17px;
    border: none;
}
QScrollBar::handle {
    border: 1px solid %(scroll_border)s; border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 %(scroll_thumb_top)s, stop:1 %(scroll_thumb_bottom)s);
}
QScrollBar::handle:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #dae6fd, stop:1 #c7d8fc);
}
QScrollBar::handle:vertical { min-height: 24px; }
QScrollBar::handle:horizontal { min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line {
    border: 1px solid %(scroll_border)s; border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #e1eafe, stop:1 #b9cdf9);
}
QScrollBar::add-line:hover, QScrollBar::sub-line:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #fdffff, stop:1 #cfdffd);
}
QScrollBar::add-line:vertical {
    height: 16px; subcontrol-position: bottom; subcontrol-origin: margin;
}
QScrollBar::sub-line:vertical {
    height: 16px; subcontrol-position: top; subcontrol-origin: margin;
}
QScrollBar::add-line:horizontal {
    width: 16px; subcontrol-position: right; subcontrol-origin: margin;
}
QScrollBar::sub-line:horizontal {
    width: 16px; subcontrol-position: left; subcontrol-origin: margin;
}
QScrollBar::up-arrow { image: url(%(a_up)s); width: 9px; height: 9px; }
QScrollBar::down-arrow { image: url(%(a_down)s); width: 9px; height: 9px; }
QScrollBar::left-arrow { image: url(%(a_left)s); width: 9px; height: 9px; }
QScrollBar::right-arrow { image: url(%(a_right)s); width: 9px; height: 9px; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

/* barra de avance: verde */
QProgressBar {
    border: 1px solid #686868; border-radius: 3px; background: #ffffff;
    text-align: center; min-height: 12px;
}
QProgressBar::chunk {
    margin: 1px; width: 7px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #b5f5b5, stop:0.5 #2fd52f, stop:1 #a8eaa8);
}

QSplitter::handle { background: %(window)s; }
QStatusBar { background: %(window)s; }
''' % c
