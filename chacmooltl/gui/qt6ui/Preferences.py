# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''ventana de Preferencias'''

import logging
import os
import shutil

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QKeySequence, QShortcut, QColor, QIcon
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel,
                               QCheckBox, QComboBox, QLineEdit, QPushButton,
                               QSlider, QSpinBox, QListWidget,
                               QListWidgetItem, QStackedWidget, QScrollArea,
                               QFrame, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QFileDialog, QStyle,
                               QColorDialog, QApplication,
                               QAbstractItemView, QStyledItemDelegate,
                               QGridLayout)

import e3
import e3.common
import gui
import Info
import extension
from gui.base import stock
from Language import get_language_manager

from . import utils

log = logging.getLogger('qt6ui.Preferences')

class Page(QScrollArea):
    '''una página de Preferencias: filas de opciones una debajo de otra.
    Los nombres de propiedad son rutas con puntos desde la página, como en
    la de GTK ("session.config.b_show_header")'''

    def __init__(self, session):
        QScrollArea.__init__(self)
        self.session = session
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.inner = QWidget()
        self.box = QVBoxLayout(self.inner)
        self.box.setContentsMargins(8, 8, 8, 8)
        self.box.setSpacing(4)
        self.setWidget(self.inner)
        self._finished = False

    def finish(self):
        if not self._finished:
            self.box.addStretch(1)
            self._finished = True

    # --- atributos con puntos ---

    def get_attr(self, name):
        obj = self
        for attr in name.split('.'):
            obj = getattr(obj, attr)
        return obj

    def set_attr(self, name, value):
        obj = self
        terms = name.split('.')
        for attr in terms[:-1]:
            obj = getattr(obj, attr)
        setattr(obj, terms[-1], value)
        return obj

    # --- filas ---

    def append_row(self, widget):
        if isinstance(widget, QWidget):
            self.box.addWidget(widget)
        else:
            self.box.addLayout(widget)
        return widget

    def append_markup(self, text):
        label = QLabel(text)
        label.setTextFormat(Qt.RichText)
        if self.box.count() > 0:
            label.setContentsMargins(0, 12, 0, 0)
        self.box.addWidget(label)
        return label

    def append_note(self, text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setEnabled(False)
        self.box.addWidget(label)
        return label

    def create_check(self, text, property_name):
        check = QCheckBox(text)
        check.setChecked(bool(self.get_attr(property_name)))
        check.toggled.connect(
            lambda value: self.set_attr(property_name, bool(value)))
        return check

    def append_check(self, text, property_name):
        return self.append_row(self.create_check(text, property_name))

    def labeled(self, text, widget, stretch=False):
        row = QHBoxLayout()
        label = QLabel(text)
        row.addWidget(label, 1)
        row.addWidget(widget, 1 if stretch else 0)
        container = QWidget()
        container.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        return container

    def append_range(self, text, property_name, min_val, max_val):
        slider = QSlider(Qt.Horizontal)
        slider.setRange(min_val, max_val)
        value = self.get_attr(property_name)
        slider.setValue(int(value if value is not None else min_val))
        slider.setMinimumWidth(180)
        number = QLabel(str(slider.value()))
        number.setMinimumWidth(30)
        slider.valueChanged.connect(lambda v: number.setText(str(v)))
        slider.sliderReleased.connect(
            lambda: self.set_attr(property_name, slider.value()))
        slider.valueChanged.connect(
            lambda v: None if slider.isSliderDown()
            else self.set_attr(property_name, v))
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(text), 1)
        row.addWidget(slider)
        row.addWidget(number)
        self.append_row(holder)
        return slider

    def create_combo(self, items, current_index, on_changed):
        combo = QComboBox()
        combo.addItems(items)
        combo.setCurrentIndex(max(0, current_index))
        combo.currentIndexChanged.connect(on_changed)
        return combo

    def on_update(self):
        pass

    def remove_subscriptions(self):
        pass


class GeneralPage(Page):
    '''historial, GIF, estado automático, idioma, archivos'''

    def __init__(self, session):
        Page.__init__(self, session)
        config = session.config

        self.append_markup('<b>%s</b>' % _('Conversation history'))
        self.append_check(_('Save conversation history on this computer'),
                          'session.config.b_log_enabled')
        count = QSpinBox()
        count.setRange(0, 200)
        count.setSingleStep(5)
        count.setValue(int(config.get_or_set('i_local_history', 20)))
        count.valueChanged.connect(
            lambda v: setattr(config, 'i_local_history', int(v)))
        self.append_row(self.labeled(
            _('Saved messages to show when opening a conversation'), count))
        self._history_button = QPushButton(
            _('Delete all saved conversations...'))
        self._history_button.clicked.connect(self._on_delete_history)
        self._history_label = QLabel('')
        row = QHBoxLayout()
        row.addWidget(self._history_button)
        row.addWidget(self._history_label, 1)
        self.append_row(row)

        self._add_gif_settings()
        self._add_auto_away_settings()
        self._add_tray_settings()

        # idioma
        self.append_markup('<b>%s</b>' % _('Language'))
        self._language_management = get_language_manager()
        session.config.subscribe(self._on_language_changed,
                                 'language_config')
        self.language = QComboBox()
        self.language.addItem(_('Automatic detection'), None)
        languages = self._language_management.LANGUAGES_DICT
        for key in sorted(languages):
            self.language.addItem(languages[key], key)
        for key in self._language_management.get_available_languages():
            if key not in languages:
                self.language.addItem(key, key)
        index = self.language.findData(config.language_config)
        self.language.setCurrentIndex(max(0, index))
        self.language.currentIndexChanged.connect(
            lambda i: setattr(config, 'language_config',
                              self.language.itemData(i)))
        self.append_row(self.labeled(_('Select language:'), self.language))
        self.append_note(_('The language changes the next time you open '
                           'the program.'))

        # archivos
        self.append_markup('<b>%s</b>' % _('File transfers'))
        self.append_check(_('Sort received files by sender'),
                          'session.config.b_download_folder_per_account')
        folder = config.get_or_set('download_folder',
                                   e3.common.locations.downloads())
        self.folder_button = QPushButton(folder)
        self.folder_button.setIcon(self.style().standardIcon(
            QStyle.SP_DirIcon))
        self.folder_button.clicked.connect(self._choose_folder)
        self.append_row(self.labeled(_('Save files to:'), self.folder_button,
                                     True))
        self.finish()

    def _add_tray_settings(self):
        '''el ícono junto al reloj (antes en Extensiones: el de Qt o
        ninguno)'''
        choices = extension.get_extensions('tray icon')
        self._tray_ids = {}
        for identifier, cls in choices.items():
            key = 'none' if cls.__name__ == 'NoTrayIcon' else 'icon'
            self._tray_ids.setdefault(key, identifier)
        if 'none' not in self._tray_ids or 'icon' not in self._tray_ids:
            return
        self.append_markup('<b>%s</b>' % _('Icon next to the clock'))
        check = QCheckBox(_('Show the Chac Mool icon next to the clock'))
        current = extension.get_default('tray icon')
        check.setChecked(getattr(current, '__name__', '') != 'NoTrayIcon')
        check.toggled.connect(self._on_tray_toggled)
        self.append_row(check)
        self.append_note(_('From the icon you can open the window, change '
                           'your status or quit.'))

    def _on_tray_toggled(self, shown):
        identifier = self._tray_ids['icon' if shown else 'none']
        if extension.set_default_by_id('tray icon', identifier):
            config = self.session.config
            if config.d_extensions is None:
                config.d_extensions = {}
            config.d_extensions['tray icon'] = identifier

    def _choose_folder(self):
        config = self.session.config
        path = QFileDialog.getExistingDirectory(
            self, _('Choose a Directory'), config.download_folder or '')
        if path:
            config.download_folder = path
            self.folder_button.setText(path)

    def _add_gif_settings(self):
        from e3.common import gifsearch
        config = self.session.config
        config.get_or_set('b_show_media_inline', True)
        self.append_markup('<b>%s</b>' % _('GIFs'))
        self.append_check(
            _('Show GIFs and images sent as links inside the conversation'),
            'session.config.b_show_media_inline')
        services = [(gifsearch.KlipyProvider.ID, 'KLIPY'),
                    (gifsearch.GiphyProvider.ID,
                     _('GIPHY (needs your own API key)')),
                    ('off', _('Disabled'))]
        combo = QComboBox()
        current = gifsearch.provider_id(config)
        for pid, name in services:
            combo.addItem(name, pid)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        key = QLineEdit()
        key.setMinimumWidth(120)
        updating = []

        def show_key():
            pid = combo.currentData()
            updating.append(True)
            key.setText(gifsearch.own_key(config, pid))
            updating.pop()
            key.setEnabled(pid != 'off')
            if gifsearch.DEFAULT_KEYS.get(pid):
                key.setPlaceholderText(
                    _('Leave empty to use the included key'))
            else:
                key.setPlaceholderText(_('Your API key'))

        def on_service(index):
            config.s_gif_provider = combo.itemData(index)
            show_key()

        def on_key(text):
            pid = combo.currentData()
            if not updating and pid != 'off':
                gifsearch.set_own_key(config, pid, text)

        show_key()
        combo.currentIndexChanged.connect(on_service)
        key.textChanged.connect(on_key)
        self.append_row(self.labeled(_('Search GIFs with:'), combo))
        self.append_row(self.labeled(_('API key:'), key, True))

    def _add_auto_away_settings(self):
        from e3.common import idletime
        from gui.common import AutoAway
        config = self.session.config
        AutoAway.setup_config(config)
        self.append_markup('<b>%s</b>' % _('Status'))
        check = self.append_check(_('Change my status when I am inactive'),
                                  'session.config.b_auto_away')
        statuses = [(e3.status.AWAY, _('Away')), (e3.status.IDLE, _('Idle'))]
        # Telegram: solo Inactivo
        automatic = AutoAway.auto_statuses(self.session)
        combo = QComboBox()
        for stat, label in statuses:
            if stat in automatic:
                combo.addItem(utils.status_icon(stat), label, stat)
        combo.setCurrentIndex(max(0, combo.findData(
            config.i_auto_away_status)))
        combo.setEnabled(combo.count() > 1)
        combo.currentIndexChanged.connect(
            lambda i: setattr(config, 'i_auto_away_status',
                              combo.itemData(i)))
        minutes = QSpinBox()
        minutes.setRange(1, 240)
        minutes.setValue(int(config.i_auto_away_minutes))
        minutes.valueChanged.connect(
            lambda v: setattr(config, 'i_auto_away_minutes', int(v)))
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(_('Show me as')))
        row.addWidget(combo)
        row.addWidget(QLabel(_('after')))
        row.addWidget(minutes)
        row.addWidget(QLabel(_('minutes')))
        row.addStretch(1)
        self.append_row(holder)
        check.toggled.connect(holder.setEnabled)
        holder.setEnabled(check.isChecked())
        if not idletime.get().available:
            check.setEnabled(False)
            holder.setEnabled(False)
            self.append_note(_('This desktop does not tell programs how '
                               'long you have been inactive.'))

    def _on_delete_history(self):
        button = self._history_button

        def answer(response, *args):
            if response != stock.YES:
                return
            button.setEnabled(False)
            self._history_label.setText(_('Deleting...'))

            def show(count):
                button.setEnabled(True)
                self._history_label.setText(
                    _('%d saved messages deleted') % (count or 0))

            import mainloop
            self.session.logger.delete_chats(None, mainloop.hold(show))

        extension.get_default('dialog').yes_no(
            _('Delete all conversations saved on this computer for this '
              'account?') + '\n\n' +
            _('This cannot be undone. Status and nick changes are kept.'),
            answer)

    def _on_language_changed(self, lang):
        self._language_management.install_desired_translation(lang)

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_language_changed,
                                        'language_config')


class CallsPage(Page):
    '''micrófono, altavoces y cámara para las llamadas: «Primero
    disponible» o uno de los que haya conectados'''

    def __init__(self, session):
        Page.__init__(self, session)
        from e3.telegram import devices
        self._devices = devices
        config = session.config
        self.combos = {}
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(1, 1)
        labels = ((devices.MICROPHONE, _('Microphone:')),
                  (devices.SPEAKER, _('Speakers:')),
                  (devices.CAMERA, _('Camera:')))
        for row, (kind, text) in enumerate(labels):
            config.get_or_set(devices.config_key(kind), '')
            config.get_or_set(devices.label_key(kind), '')
            combo = QComboBox()
            combo.setSizeAdjustPolicy(
                QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(20)
            combo.currentIndexChanged.connect(
                lambda index, kind=kind: self._on_changed(kind, index))
            label = QLabel(text)
            label.setBuddy(combo)
            grid.addWidget(label, row, 0)
            grid.addWidget(combo, row, 1)
            self.combos[kind] = combo
        self.append_row(holder)
        self.append_note(_('Applied to the next call.\n'
                           'If a chosen device is unplugged, the first '
                           'available one is used instead.'))
        self.finish()
        self._filling = False
        self._fill({kind: [] for kind in self.combos})
        self._scanning = False

    def showEvent(self, event):
        Page.showEvent(self, event)
        self._scan()     # cada vez que se abre: lo que esté conectado ahora

    def _scan(self):
        '''busca los aparatos en otro hilo (ffmpeg o NTgCalls tardan un
        poco) y llena las listas al terminar'''
        if self._scanning:
            return
        self._scanning = True
        import threading
        import mainloop
        deliver = mainloop.hold(self._scanned)
        devices = self._devices

        def work():
            found = {}
            for kind in self.combos:
                try:
                    found[kind] = devices.list_devices(kind)
                except Exception as ex:
                    log.info('could not list %s: %r', kind, ex)
                    found[kind] = []
            deliver(found)

        threading.Thread(target=work, daemon=True).start()

    def _scanned(self, found):
        self._scanning = False
        try:
            self._fill(found)
        except RuntimeError:
            pass     # la ventana ya se cerró

    def _fill(self, found):
        config = self.session.config
        devices = self._devices
        self._filling = True
        try:
            for kind, combo in self.combos.items():
                wanted = getattr(config, devices.config_key(kind), '') or ''
                combo.clear()
                combo.addItem(_('First available'), '')
                present = False
                for ident, name in found.get(kind, []):
                    combo.addItem(name, ident)
                    present = present or ident == wanted
                if wanted and not present:
                    # elegido pero desconectado: se muestra igual (en la
                    # llamada se usa el primero disponible)
                    combo.addItem(getattr(config, devices.label_key(kind), '')
                                  or wanted, wanted)
                combo.setCurrentIndex(max(0, combo.findData(wanted)))
        finally:
            self._filling = False

    def _on_changed(self, kind, index):
        if self._filling or index < 0:
            return
        combo = self.combos[kind]
        ident = combo.itemData(index) or ''
        config = self.session.config
        setattr(config, self._devices.config_key(kind), ident)
        setattr(config, self._devices.label_key(kind),
                combo.itemText(index) if ident else '')


class MainWindowPage(Page):
    '''panel de la cuenta, lista de contactos y avisos de versión'''

    def __init__(self, session):
        Page.__init__(self, session)
        session.config.get_or_set('i_avatar_size', 32)
        ContactList = extension.get_default('contact list')
        self.append_markup('<b>%s</b>' % _('User panel:'))
        self.append_check(_('Show user panel'),
                          'session.config.b_show_userpanel')
        self.append_markup('<b>%s</b>' % _('Contact list:'))
        self.append_range(_('Contact list avatar size'),
                          'session.config.i_avatar_size', 18, 64)
        from .ContactListEditor import ContactListEditor
        self.list_editor = ContactListEditor(session, ContactList.NICK_TPL,
                                             ContactList.GROUP_TPL)
        self.append_row(self.list_editor)
        from e3.common import UpdateCheck
        if not UpdateCheck.updates_managed_elsewhere():
            session.config.get_or_set('b_notify_new_version', True)
            self.append_markup('<b>%s</b>' % _('Updates:'))
            self.append_check(_('Notify when a new version is available'),
                              'session.config.b_notify_new_version')
        self.finish()

    def remove_subscriptions(self):
        self.list_editor.remove_subscriptions()


class ConversationPage(Page):
    '''diseño, aspecto, comportamiento y envío de mensajes'''

    def __init__(self, session):
        Page.__init__(self, session)
        config = session.config
        config.get_or_set('i_tab_position', 0)
        config.get_or_set('b_avatar_on_left', False)
        config.get_or_set('b_toolbar_small', False)
        config.get_or_set('b_escape_hotkey', True)
        config.get_or_set('b_close_button_on_tabs', True)
        config.get_or_set('b_show_avatar_in_taskbar', True)
        config.get_or_set('b_override_text_color', False)
        config.get_or_set('override_text_color', '#000000')
        config.get_or_set('i_conv_avatar_size', 64)

        self.append_markup('<b>%s</b>' % _('Layout'))
        mode = 2
        if config.b_single_window:
            mode = 0
        elif config.b_conversation_tabs:
            mode = 1
        self.mode_combo = self.create_combo(
            [_('Single Window'), _('Tabbed Conversations'),
             _('Multiple Conversations')], mode, self._on_mode_changed)
        self.append_row(self.labeled(_('Integrated mode'), self.mode_combo))
        self.tab_combo = self.create_combo(
            [_('Top'), _('Bottom'), _('Left'), _('Right')],
            int(config.i_tab_position),
            lambda i: setattr(config, 'i_tab_position', i))
        self.tab_row = self.append_row(self.labeled(_('Tab position'),
                                                    self.tab_combo))
        self.tab_row.setEnabled(bool(config.b_conversation_tabs))
        self.append_check(_('Show conversation header'),
                          'session.config.b_show_header')
        toolbar = self.append_check(_('Show conversation toolbar'),
                                    'session.config.b_show_toolbar')
        self.append_check(_('Show close button on tabs'),
                          'session.config.b_close_button_on_tabs')
        self.append_check(_('Avatar on conversation left side'),
                          'session.config.b_avatar_on_left')

        self.append_markup('<b>%s</b>' % _('Appearance'))
        self.append_check(_('Show emoticons'),
                          'session.config.b_show_emoticons')
        self.append_check(_('Show messages in colored bubbles'),
                          'session.config.b_conversation_bubbles')
        small = self.append_check(_('Small conversation toolbar'),
                                  'session.config.b_toolbar_small')
        toolbar.toggled.connect(small.setEnabled)
        small.setEnabled(toolbar.isChecked())
        self.append_check(
            _('Show avatars in taskbar instead of status icons'),
            'session.config.b_show_avatar_in_taskbar')
        override = self.create_check(_('Override incoming text color'),
                                     'session.config.b_override_text_color')
        self.color_button = QPushButton()
        self.color_button.setFixedWidth(60)
        self._paint_color_button()
        self.color_button.clicked.connect(self._choose_color)
        override.toggled.connect(self.color_button.setEnabled)
        self.color_button.setEnabled(override.isChecked())
        row = QHBoxLayout()
        row.addWidget(override, 1)
        row.addWidget(self.color_button)
        self.append_row(row)
        self.append_range(_('Conversation avatar size'),
                          'session.config.i_conv_avatar_size', 18, 128)

        self.append_markup('<b>%s</b>' % _('Behavior'))
        self.append_check(_('Start minimized/iconified'),
                          'session.config.b_conv_minimized')
        self.append_check(_('Enable escape hotkey to close tabs'),
                          'session.config.b_escape_hotkey')
        self.append_check(_('Allow auto scroll in conversation'),
                          'session.config.b_allow_auto_scroll')
        config.get_or_set('b_show_typing', True)
        self.append_check(_('Show when the contact is typing'),
                          'session.config.b_show_typing')

        config.get_or_set('b_show_send_button', False)
        config.get_or_set('b_send_with_enter', True)
        self.append_markup('<b>%s</b>' % _('Sending messages'))
        send_button = self.append_check(_('Show a Send button'),
                                        'session.config.b_show_send_button')
        with_enter = self.create_check(
            _('Also send with Enter (Shift+Enter: new line)'),
            'session.config.b_send_with_enter')
        with_enter.setToolTip(
            _('If unchecked, Enter adds a new line and messages are sent '
              'with the Send button or with Ctrl+Enter'))
        with_enter.setContentsMargins(24, 0, 0, 0)
        indented = QHBoxLayout()
        indented.addSpacing(24)
        indented.addWidget(with_enter, 1)
        self.append_row(indented)
        send_button.toggled.connect(with_enter.setEnabled)
        with_enter.setEnabled(send_button.isChecked())
        self.finish()

    def _paint_color_button(self):
        color = self.session.config.override_text_color
        self.color_button.setStyleSheet(
            'QPushButton { background: %s; border: 1px solid gray; '
            'min-height: 20px; }' % color)

    def _choose_color(self):
        chosen = QColorDialog.getColor(
            QColor(self.session.config.override_text_color), self,
            _('Select color'))
        if chosen.isValid():
            self.session.config.override_text_color = chosen.name()
            self._paint_color_button()

    def _on_mode_changed(self, index):
        config = self.session.config
        config.b_single_window = index == 0
        config.b_conversation_tabs = index in (0, 1)
        self.tab_row.setEnabled(bool(config.b_conversation_tabs))


class _MutePage(Page):
    '''página con una opción "silenciar" que apaga las demás'''

    def setup_mute(self, check, property_name):
        self.mute_check = check
        self.mute_property = property_name
        self.dependent = []
        self.session.config.subscribe(self._on_mute_changed, property_name)

    def _on_mute_changed(self, value):
        self.mute_check.blockSignals(True)
        self.mute_check.setChecked(bool(value))
        self.mute_check.blockSignals(False)
        for widget in self.dependent:
            widget.setEnabled(not value)

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_mute_changed,
                                        self.mute_property)


class SoundPage(_MutePage):
    def __init__(self, session):
        _MutePage.__init__(self, session)
        self.append_markup('<b>%s</b>' % _('General:'))
        mute = self.append_check(_('Mute sounds'),
                                 'session.config.b_mute_sounds')
        self.setup_mute(mute, 'b_mute_sounds')
        add = lambda text, prop: self.dependent.append(
            self.append_check(text, 'session.config.' + prop))
        self.append_markup('<b>%s</b>' % _('Users events:'))
        add(_('Play sound on contact online'), 'b_play_contact_online')
        add(_('Play sound on contact offline'), 'b_play_contact_offline')
        self.append_markup('<b>%s</b>' % _('Messages events:'))
        add(_('Play sound on sent message'), 'b_play_send')
        add(_('Play sound on first received message'), 'b_play_first_send')
        add(_('Play sound on received message'), 'b_play_type')
        # Telegram no tiene zumbidos
        if getattr(session, 'supports_attention', True):
            add(_('Play sound on nudge'), 'b_play_nudge')
        add(_('Mute sounds when the conversation has focus'),
            'b_mute_sounds_when_focussed')
        self._on_mute_changed(session.config.b_mute_sounds)
        self.finish()


class NotificationPage(_MutePage):
    def __init__(self, session):
        _MutePage.__init__(self, session)
        self.append_markup('<b>%s</b>' % _('General:'))
        mute = self.append_check(_('Mute notifications'),
                                 'session.config.b_mute_notification')
        self.setup_mute(mute, 'b_mute_notification')
        add = lambda text, prop: self.dependent.append(
            self.append_check(text, 'session.config.' + prop))
        add(_('Only when available'), 'b_notify_only_when_available')
        self.append_markup('<b>%s</b>' % _('Users events:'))
        add(_('Notify on contact online'), 'b_notify_contact_online')
        add(_('Notify on contact offline'), 'b_notify_contact_offline')
        self.append_markup('<b>%s</b>' % _('Messages events:'))
        add(_('Notify on received message'), 'b_notify_receive_message')
        add(_('Notify when a contact is typing'), 'b_notify_typing')
        add(_('Notify also when the conversation has focus'),
            'b_notify_when_focussed')
        self._add_popup_settings()
        self._on_mute_changed(session.config.b_mute_notification)
        self.finish()


def _popup_settings(page):
    '''ventanas emergentes propias de Chac Mool TL'''
    config = page.session.config
    config.get_or_set('b_chacmool_popups', os.name == 'nt')
    config.get_or_set('s_popup_position', 'bottom-right')
    config.get_or_set('i_popup_seconds', 7)
    page.append_markup('<b>%s</b>' % _('Pop-up windows:'))
    page.dependent.append(page.append_check(
        _('Use Chac Mool TL pop-ups (classic style) instead of the system '
          'notifications'), 'session.config.b_chacmool_popups'))
    positions = [('bottom-right', _('Bottom right')),
                 ('top-right', _('Top right'))]
    position = QComboBox()
    for key, label in positions:
        position.addItem(label, key)
    position.setCurrentIndex(max(0, position.findData(
        config.s_popup_position)))
    position.currentIndexChanged.connect(
        lambda i: setattr(config, 's_popup_position', position.itemData(i)))
    seconds = QSpinBox()
    seconds.setRange(2, 60)
    seconds.setValue(int(config.i_popup_seconds))
    seconds.valueChanged.connect(
        lambda v: setattr(config, 'i_popup_seconds', int(v)))
    test = QPushButton(_('Try it'))

    def try_it():
        from . import Popups
        Popups.configure(config)
        Popups.QtPopup(Info.EMESENE_NAME,
                       _('This is how messages will look.'),
                       gui.theme.image_theme.logo)
    test.clicked.connect(try_it)
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(QLabel(_('Position:')))
    row.addWidget(position)
    row.addWidget(QLabel(_('Seconds:')))
    row.addWidget(seconds)
    row.addStretch(1)
    row.addWidget(test)
    page.append_row(holder)
    page.dependent.append(holder)


NotificationPage._add_popup_settings = _popup_settings


class ThemeList(QTabWidget):
    '''pestañas con los temas de imágenes, sonidos y emoticonos; los que
    el usuario puso en su carpeta de configuración se pueden quitar'''

    def __init__(self, page):
        QTabWidget.__init__(self)
        self.page = page
        self.config_dir = e3.common.ConfigDir()
        self.lists = []

    def append_theme_tab(self, name, theme_manager, property_name,
                         callback=None):
        holder = QWidget()
        layout = QVBoxLayout(holder)
        tree = QTreeWidget()
        tree.setHeaderLabels([_('Name')])
        tree.setRootIsDecorated(False)
        remove = QPushButton(_('Remove'))
        remove.setEnabled(False)
        layout.addWidget(tree, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(remove)
        layout.addLayout(row)
        self.addTab(holder, name)
        info = {'tree': tree, 'remove': remove, 'manager': theme_manager,
                'property': property_name,
                'callback': callback or (lambda prop, value:
                                         self.page.set_attr(prop, value))}
        self.lists.append(info)
        tree.itemChanged.connect(
            lambda item, column, info=info: self._on_changed(info, item))
        tree.currentItemChanged.connect(
            lambda item, previous, info=info: self._on_selected(info, item))
        remove.clicked.connect(lambda checked=False, info=info:
                               self._on_remove(info))
        return tree

    def _removable(self, path):
        return os.path.abspath(path).startswith(
            os.path.abspath(self.config_dir.base_dir) + os.sep)

    def on_update(self):
        for info in self.lists:
            tree = info['tree']
            tree.blockSignals(True)
            tree.clear()
            current = self.page.get_attr(info['property'])
            manager = info['manager']
            for path in manager.list():
                label = manager.get_name_from_path(path)
                name = os.path.basename(path)
                item = QTreeWidgetItem([label])
                item.setData(0, Qt.UserRole, (name, path))
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                checked = name == current or label == current
                item.setCheckState(0, Qt.Checked if checked else
                                   Qt.Unchecked)
                tree.addTopLevelItem(item)
            tree.sortItems(0, Qt.AscendingOrder)
            tree.blockSignals(False)
            info['remove'].setEnabled(False)

    def _on_changed(self, info, item):
        tree = info['tree']
        if item.checkState(0) != Qt.Checked:
            # siempre tiene que haber uno elegido
            tree.blockSignals(True)
            item.setCheckState(0, Qt.Checked)
            tree.blockSignals(False)
            return
        tree.blockSignals(True)
        for index in range(tree.topLevelItemCount()):
            other = tree.topLevelItem(index)
            if other is not item:
                other.setCheckState(0, Qt.Unchecked)
        tree.blockSignals(False)
        name, path = item.data(0, Qt.UserRole)
        info['callback'](info['property'], name)
        self._on_selected(info, item)

    def _on_selected(self, info, item):
        if item is None:
            info['remove'].setEnabled(False)
            return
        name, path = item.data(0, Qt.UserRole)
        info['remove'].setEnabled(self._removable(path) and
                                  item.checkState(0) != Qt.Checked)

    def _on_remove(self, info):
        item = info['tree'].currentItem()
        if item is None:
            return
        name, path = item.data(0, Qt.UserRole)
        if self._removable(path) and item.checkState(0) != Qt.Checked:
            try:
                shutil.rmtree(path)
            except OSError as error:
                log.warning('could not remove %s: %s', path, error)
        self.on_update()


class ThemePage(Page):
    def _bubble_color_row(self, label, key):
        from PySide6.QtGui import QColor, QPixmap, QIcon
        from PySide6.QtWidgets import QColorDialog
        from . import Appearance
        config = self.session.config
        button = QPushButton()
        reset = QPushButton(_('Default'))

        def show():
            value = config.get_or_set(key, '')
            if value and QColor(value).isValid():
                pixmap = QPixmap(28, 14)
                pixmap.fill(QColor(value))
                button.setIcon(QIcon(pixmap))
                button.setText(value)
                reset.setEnabled(True)
            else:
                button.setIcon(QIcon())
                button.setText(_('Same as the appearance'))
                reset.setEnabled(False)

        def choose():
            current = config.get_or_set(key, '')
            chosen = QColorDialog.getColor(
                QColor(current) if current else QColor('#ffffff'), self,
                label.rstrip(':'))
            if chosen.isValid():
                setattr(config, key, chosen.name())
                show()
                Appearance.refresh()

        def clear():
            setattr(config, key, '')
            show()
            Appearance.refresh()
        button.clicked.connect(choose)
        reset.clicked.connect(clear)
        show()
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(label))
        layout.addStretch(1)
        layout.addWidget(button)
        layout.addWidget(reset)
        return row

    def __init__(self, session):
        Page.__init__(self, session)
        # apariencia de las ventanas: la del sistema o Luna
        from . import Appearance
        self.appearance = QComboBox()
        for key, label in Appearance.labels():
            self.appearance.addItem(label, key)
        self.appearance.setCurrentIndex(max(0, self.appearance.findData(
            session.config.get_or_set('appearance', Appearance.current()))))
        self.appearance.currentIndexChanged.connect(
            lambda i: setattr(session.config, 'appearance',
                              self.appearance.itemData(i)))
        self.append_markup('<b>%s</b>' % _('Appearance'))
        self.append_row(self.labeled(_('Window colors and style:'),
                                     self.appearance))
        self.append_note(_('Luna gives the windows the colors of the classic '
                           'messengers: beige windows, blue selection and '
                           'rounded buttons.'))
        # colores de las burbujas (vacío: los de la apariencia)
        self.append_row(self._bubble_color_row(_('Your bubbles:'),
                                               'bubble_out_color'))
        self.append_row(self._bubble_color_row(_('Bubbles you receive:'),
                                               'bubble_in_color'))
        self.append_note(_('If the text would be hard to read on the color '
                           'you choose, it is shown in white or black.'))
        self.tabs = ThemeList(self)
        self.tabs.append_theme_tab(_('Image theme'), gui.theme.image_themes,
                                   'session.config.image_theme')
        self.tabs.append_theme_tab(_('Sound theme'), gui.theme.sound_themes,
                                   'session.config.sound_theme',
                                   self._on_sound_changed)
        self.box.addWidget(self.tabs, 1)

    def on_update(self):
        self.tabs.on_update()

    def _on_sound_changed(self, property_name, value):
        self.set_attr(property_name, value)
        gui.theme.sound_theme = value


# categorías que se eligen en otra parte (o que no tiene caso elegir)
class PluginPage(Page):
    '''activar, configurar y quitar complementos'''

    def __init__(self, session):
        Page.__init__(self, session)
        session.config.get_or_set('l_active_plugins', [])
        self.config_dir = e3.common.ConfigDir()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_('Name')])
        self.tree.setRootIsDecorated(False)
        self.tree.setWordWrap(True)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.itemChanged.connect(self._on_changed)
        self.tree.currentItemChanged.connect(self._on_selected)
        self.config_button = QPushButton(_('Preferences'))
        self.config_button.clicked.connect(self._on_config)
        self.remove_button = QPushButton(_('Remove'))
        self.remove_button.clicked.connect(self._on_remove)
        row = QHBoxLayout()
        row.addWidget(self.config_button)
        row.addStretch(1)
        row.addWidget(self.remove_button)
        self.box.addWidget(self.tree, 1)
        self.box.addLayout(row)
        self._on_selected(None)

    def _manager(self):
        from e3.common.pluginmanager import get_pluginmanager
        return get_pluginmanager()

    def on_update(self):
        manager = self._manager()
        self.tree.blockSignals(True)
        self.tree.clear()
        for name, plugin in sorted(manager.get_plugins()):
            description = manager.plugin_description(name) or ''
            label = manager.plugin_title(name)
            item = QTreeWidgetItem(['%s\n%s' % (label, description)
                                    if description else label])
            item.setData(0, Qt.UserRole, (name, plugin.path))
            item.setToolTip(0, description)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if manager.plugin_is_active(name)
                               else Qt.Unchecked)
            self.tree.addTopLevelItem(item)
        self.tree.blockSignals(False)
        self._on_selected(self.tree.currentItem())

    def _on_changed(self, item, column):
        manager = self._manager()
        name, path = item.data(0, Qt.UserRole)
        active_list = self.session.config.l_active_plugins
        if item.checkState(0) == Qt.Checked:
            manager.plugin_start(name, self.session)
            if name not in active_list:
                active_list.append(name)
        else:
            manager.plugin_stop(name)
            if name in active_list:
                active_list.remove(name)
        self.tree.blockSignals(True)
        item.setCheckState(0, Qt.Checked if manager.plugin_is_active(name)
                           else Qt.Unchecked)
        self.tree.blockSignals(False)
        self._on_selected(item)

    def _removable(self, path):
        return path and os.path.abspath(path).startswith(
            os.path.abspath(self.config_dir.base_dir) + os.sep)

    def _on_selected(self, item, previous=None):
        if item is None:
            self.config_button.setEnabled(False)
            self.remove_button.setEnabled(False)
            return
        manager = self._manager()
        name, path = item.data(0, Qt.UserRole)
        active = manager.plugin_is_active(name)
        self.config_button.setEnabled(bool(
            active and manager.plugin_configurable(name)))
        self.remove_button.setEnabled(bool(not active and
                                           self._removable(path)))

    def _on_config(self):
        item = self.tree.currentItem()
        if item is None:
            return
        name, path = item.data(0, Qt.UserRole)
        manager = self._manager()
        if manager.plugin_is_active(name):
            manager.plugin_config(name, self.session)

    def _on_remove(self):
        item = self.tree.currentItem()
        if item is None:
            return
        name, path = item.data(0, Qt.UserRole)
        if self._removable(path) and \
                not self._manager().plugin_is_active(name):
            try:
                shutil.rmtree(path)
            except OSError as error:
                log.warning('could not remove %s: %s', path, error)
        self.on_update()


# ventanas de Preferencias abiertas (referencia fuerte)
_open = set()


# la columna de la izquierda: ícono grande y su nombre debajo (como en
# KeePassXC); así un nombre largo de otro idioma baja a dos renglones en
# lugar de cortarse, y con idiomas de derecha a izquierda solo se pasa la
# columna al otro lado
CATEGORY_ICON = 32
CATEGORY_MIN_WIDTH = 96
CATEGORY_MAX_WIDTH = 150


def theme_icon(names, standard):
    '''el primer ícono del tema del sistema que exista de names (Linux);
    si no hay ninguno (Windows, o un tema sin esos íconos), el de Qt'''
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    if isinstance(standard, str):
        # un emoji del tema de emoticonos (p. ej. el teléfono)
        try:
            path = gui.theme.emote_theme.emote_to_path(standard, True)
        except Exception:
            path = None
        if path:
            icon = utils.icon(path)
            if not icon.isNull():
                return icon
        standard = QStyle.SP_MediaVolume
    return QApplication.style().standardIcon(standard)


class _CategoryDelegate(QStyledItemDelegate):
    '''dibuja cada categoría: el ícono arriba, centrado, y el texto debajo
    en uno o dos renglones; la elegida, resaltada completa'''

    def sizeHint(self, option, index):
        return self.parent().cell_size

    def paint(self, painter, option, index):
        from PySide6.QtGui import QPalette
        painter.save()
        rect = option.rect.adjusted(2, 1, -2, -1)
        palette = option.palette
        selected = bool(option.state & QStyle.State_Selected)
        if selected or option.state & QStyle.State_MouseOver:
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(palette.color(
                QPalette.Highlight if selected else QPalette.Midlight))
            painter.drawRoundedRect(rect, 4, 4)
        icon = index.data(Qt.DecorationRole)
        top = rect.top() + 6
        if icon is not None:
            left = rect.left() + (rect.width() - CATEGORY_ICON) // 2
            icon.paint(painter, left, top, CATEGORY_ICON, CATEGORY_ICON)
        painter.setPen(palette.color(
            QPalette.HighlightedText if selected else QPalette.Text))
        text_rect = rect.adjusted(4, CATEGORY_ICON + 10, -4, 0)
        painter.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop |
                         Qt.TextWordWrap, index.data(Qt.DisplayRole) or '')
        painter.restore()


def category_list(texts):
    '''lista de categorías con el ícono arriba y el texto debajo; el ancho
    alcanza para el nombre más largo en dos renglones'''
    from PySide6.QtWidgets import QListView
    view = QListWidget()
    view.setViewMode(QListView.IconMode)
    view.setFlow(QListView.TopToBottom)
    view.setWrapping(False)
    view.setMovement(QListView.Static)
    view.setResizeMode(QListView.Adjust)
    view.setWordWrap(True)
    view.setTextElideMode(Qt.ElideNone)
    view.setSpacing(0)
    view.setIconSize(QSize(CATEGORY_ICON, CATEGORY_ICON))
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    metrics = view.fontMetrics()
    width = CATEGORY_MIN_WIDTH
    for text in texts:
        words = text.split() or [text]
        longest = max(metrics.horizontalAdvance(word) for word in words)
        # la palabra más larga cabe entera; el texto, en dos renglones
        half = metrics.horizontalAdvance(text) // 2 + metrics.averageCharWidth() * 2
        width = max(width, longest + 16, min(half, CATEGORY_MAX_WIDTH))
    width = min(width, CATEGORY_MAX_WIDTH)
    height = CATEGORY_ICON + metrics.lineSpacing() * 2 + 18
    view.setGridSize(QSize(width, height))
    frame = view.frameWidth() * 2
    view.setFixedWidth(width + frame + 4)
    # que quepan todas sin barra de desplazamiento
    view.setMinimumHeight(height * len(texts) + frame + 4)
    view.cell_size = QSize(width, height)
    view.setItemDelegate(_CategoryDelegate(view))
    return view


class Preferences(QWidget):
    '''la ventana: categorías a la izquierda y su página a la derecha'''
    NAME = 'Preferences'
    DESCRIPTION = 'The preferences window'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session):
        QWidget.__init__(self, None, Qt.Window)
        self.session = session
        self.setWindowTitle(_('Preferences'))
        self.setWindowIcon(utils.app_icon())
        self.resize(740, 600)

        pages = [
            (('preferences-system', 'preferences-desktop'),
             QStyle.SP_DesktopIcon, _('General'), GeneralPage),
            (('camera-web', 'audio-input-microphone', 'call-start'),
             u'\U0001f4de', _('Voice and video calls'), CallsPage),
            (('x-office-address-book', 'system-users', 'user-available'),
             QStyle.SP_FileDialogListView, _('Main Window'), MainWindowPage),
            (('internet-group-chat', 'im-message-new', 'mail-message-new'),
             QStyle.SP_FileDialogDetailedView, _('Conversation Window'),
             ConversationPage),
            (('preferences-desktop-sound', 'audio-volume-high',
              'multimedia-volume-control'),
             QStyle.SP_MediaVolume, _('Sounds'), SoundPage),
            (('preferences-desktop-notification', 'dialog-information'),
             QStyle.SP_MessageBoxInformation, _('Notifications'),
             NotificationPage),
            (('preferences-desktop-theme', 'preferences-desktop-color',
              'applications-graphics'),
             QStyle.SP_DirIcon, _('Theme and appearance'), ThemePage),
            (('preferences-plugin', 'application-x-addon',
              'applications-other'),
             QStyle.SP_DriveNetIcon, _('Plugins'), PluginPage),
        ]
        # sin «Extensiones»: lo único que se podía elegir ahí lo agregan los
        # complementos, y se activa o desactiva desde «Complementos»
        self.list = category_list([text for _names, _std, text, _cls
                                   in pages])
        self.stack = QStackedWidget()
        self.pages = []
        for names, standard, text, cls in pages:
            page = cls(session)
            self.pages.append(page)
            self.stack.addWidget(page)
            QListWidgetItem(theme_icon(names, standard), text, self.list)
        self.list.currentRowChanged.connect(self.set_page)

        close = QPushButton(_('Close'))
        close.clicked.connect(self.close)
        middle = QHBoxLayout()
        middle.addWidget(self.list)
        middle.addWidget(self.stack, 1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addLayout(middle, 1)
        layout.addLayout(bottom)

        escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        escape.activated.connect(self.close)
        self.list.setCurrentRow(0)

    def _page(self, cls):
        for page in self.pages:
            if isinstance(page, cls):
                return page
        return None

    # páginas con nombre, como en la de GTK
    general = property(lambda self: self._page(GeneralPage))
    theme = property(lambda self: self._page(ThemePage))
    plugins = property(lambda self: self._page(PluginPage))

    def set_page(self, index):
        if 0 <= index < len(self.pages):
            self.stack.setCurrentIndex(index)
            if self.list.currentRow() != index:
                self.list.setCurrentRow(index)
            self.pages[index].on_update()

    def show(self):
        # el sistema de extensiones guarda solo una referencia débil: la
        # ventana se mantiene viva mientras está abierta
        _open.add(self)
        QWidget.show(self)
        self.pages[self.stack.currentIndex()].on_update()

    def hide(self):
        self.close()

    def present(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        '''al cerrar se guarda y la ventana se destruye: la próxima vez se
        crea otra (con la sesión que haya entonces)'''
        try:
            self.session.save_config()
        except Exception:
            log.exception('could not save the config')
        QWidget.closeEvent(self, event)
        self.remove_subscriptions()
        if extension.get_instance('preferences') is self:
            extension.delete_instance('preferences')
        _open.discard(self)
        self.deleteLater()

    def remove_subscriptions(self):
        for page in self.pages:
            page.remove_subscriptions()
