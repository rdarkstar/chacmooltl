# -*- coding: utf-8 -*-

#    This file is part of emesene.
#
#    emesene is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    emesene is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with emesene; if not, write to the Free Software
#    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA

import gtk
import glib

import e3.common
import os
import gui
from gui.gtkui import check_gtk3
import subprocess
import sys
import extension
from . import stock
from Language import Language, get_language_manager

from gui.base import MarkupParser

from . import PluginWindow
from . import ExtensionList

import logging
from e3.py3compat import cmp

log = logging.getLogger('gtkui.Preferences')

try:
    from .enchant_dicts import list_dicts
except:
    def list_dicts():
        return []

# TODO: consider moving to nicer icons than stock ones.


class Preferences(gtk.Window):
    """A window to display/modify the preferences
    """

    def __init__(self, session):
        """constructor
        """
        gtk.Window.__init__(self)
        self.set_border_width(2)
        self.set_title(_("Preferences"))
        self.session = session

        self.LIST = [
            {'stock_id' : gtk.STOCK_FLOPPY,'text' : _('General')},
            {'stock_id' : gtk.STOCK_PAGE_SETUP,'text' : _('Main Window')},
            {'stock_id' : gtk.STOCK_PAGE_SETUP,'text' : _('Conversation Window')},
            {'stock_id' : gtk.STOCK_MEDIA_PLAY,'text' : _('Sounds')},
            {'stock_id' : gtk.STOCK_LEAVE_FULLSCREEN,'text' : _('Notifications')},
            {'stock_id' : gtk.STOCK_SELECT_COLOR,'text' : _('Theme')},
            {'stock_id' : gtk.STOCK_EXECUTE,'text' : _('Extensions')},
            {'stock_id' : gtk.STOCK_DISCONNECT,'text' : _('Plugins')},
            {'stock_id' : gtk.STOCK_REFRESH,'text' : _('Updates')},
        ]

        self.set_default_size(600, 400)
        self.set_type_hint(gtk.gdk.WINDOW_TYPE_HINT_DIALOG)

        ''' TREE VIEW STUFF '''
        # Create the list store model for the treeview.
        self.listStore = gtk.ListStore(gtk.gdk.Pixbuf, str)
        # Create the TreeView
        treeView = gtk.TreeView(self.listStore)
        # Create the renders
        cellText = gtk.CellRendererText()
        cellPix = gtk.CellRendererPixbuf()
        # Create the single Tree Column
        treeViewColumn = gtk.TreeViewColumn(_('Categories'))

        treeViewColumn.pack_start(cellPix, expand=False)
        treeViewColumn.add_attribute(cellPix, 'pixbuf', 0)
        treeViewColumn.pack_start(cellText, expand=True)
        treeViewColumn.set_attributes(cellText, text=1)

        treeView.append_column(treeViewColumn)
        treeView.set_headers_visible(False)
        treeView.connect('cursor-changed', self._on_row_activated)
        self.treeview = treeView

        self.notebook = gtk.Notebook()
        self.notebook.set_show_tabs(False)
        self.notebook.set_resize_mode(gtk.RESIZE_QUEUE)
        self.notebook.set_scrollable(True)

        ''' PACK TREEVIEW, FRAME AND HBOX '''
        vbox = gtk.VBox()

        vbox.set_spacing(4)
        hbox = gtk.HBox(homogeneous=False, spacing=5)
        hbox.pack_start(treeView, True, True) # False, True
        hbox.pack_start(self.notebook, True, True)
        vbox.pack_start(hbox, True, True) # hbox, True, True

        config_dir = e3.common.ConfigDir()

        self.general = GeneralTab(session)
        self.main = MainWindow(session)
        self.conversation = ConversationWindow(session)
        self.sound = Sound(session)
        self.notification = Notification(session)
        self.theme = Theme(session)
        self.extension = Extension(session)
        self.plugins = PluginWindow.PluginMainVBox(
            session, config_dir.join('plugins'))
        self.updates = Update(session)

        self.buttons = gtk.HButtonBox()
        self.buttons.set_border_width(2)
        self.buttons.set_layout(gtk.BUTTONBOX_END)
        self.close = gtk.Button(stock=gtk.STOCK_CLOSE)
        self.close.connect('clicked', self.save_and_hide)
        self.buttons.pack_start(self.close)
        self.set_accels()

        vbox.pack_start(self.buttons, False, False)

        # Create a dict that stores each page
        self.page_dict = []

        # Keep local copies of the objects
        self.general_page = self.general
        self.main_page = self.main
        self.conversation_page = self.conversation
        self.sound_page = self.sound
        self.notifications_page = self.notification
        self.theme_page = self.theme
        self.extensions_page = self.extension
        self.plugins_page = self.plugins
        self.updates_page = self.updates

        self.__init_list()

        self.connect('delete_event', self.hide_on_delete)
        self.add(vbox)
        vbox.show_all()

    if gui.gtkui.check_gtk3():
        def hide_on_delete(self, event, data):
            self.hide()
            return True

    def check_for_updates(self):
        self.showPage(self.page_dict.index(self.updates_page))
        self.showPage(0)

    def show_updates_tab(self):
        if self.get_visible():
            return

        self.show()
        self.present()
        self.set_page(self.page_dict.index(self.updates_page))

    def save_and_hide(self, widget):
        self.hide()
        self.session.save_config()

    def set_accels(self):
        """
        set the keyboard shortcuts
        """
        accel_group = gtk.AccelGroup()
        self.add_accel_group(accel_group)
        self.accel_group = accel_group
        accel_group.connect_group(gtk.keysyms.Escape,
                                  0, gtk.ACCEL_LOCKED,
                                  self.on_key_close_preferences)

    def on_key_close_preferences(self, accel_group, window, keyval, modifier):
        '''Catches ESC key event and closes preferences window'''
        self.save_and_hide(None)

    def remove_subscriptions(self):
        self.conversation.remove_subscriptions()
        self.sound.remove_subscriptions()
        self.notifications_page.remove_subscriptions()
        self.general.remove_subscriptions()
        if hasattr(self, 'msn_papylib'):
            self.msn_papylib.privacy.remove_subscriptions()

    def remove_from_list(self, icon, text, page):

        self.LIST.remove({'stock_id' : icon,'text' : text})
        self.page_dict.remove(page)
        num = self.notebook.page_num(page)
        self.notebook.remove_page(num)
        self.__refresh_list()

    def add_to_list(self, icon, text, page):

        self.LIST.append({'stock_id' : icon,'text' : text})
        self.page_dict.append(page)
        self.notebook.append_page(page)
        self.__refresh_list()

    def __init_list(self):

        # Whack the pages into a dict for future reference

        self.page_dict.append(self.general_page)
        self.page_dict.append(self.main_page)
        self.page_dict.append(self.conversation_page)
        self.page_dict.append(self.sound_page)
        self.page_dict.append(self.notifications_page)
        self.page_dict.append(self.theme_page)
        self.page_dict.append(self.extensions_page)
        self.page_dict.append(self.plugins_page)
        self.page_dict.append(self.updates_page)

        for i in self.LIST:
            # we should use always the same icon size,
            # we can remove that field in LIST
            self.listStore.append([self.render_icon(i['stock_id'],
                             gtk.ICON_SIZE_LARGE_TOOLBAR), i['text']])

        msn_in_list = False
        fb_in_list = False
        for pair in self.LIST:
            msn_in_list = msn_in_list or pair['text'] == _('Escargot Messenger')
            fb_in_list = fb_in_list or pair['text'] == _('Facebook')

        if 'msn' in self.session.SERVICES:
        # only when session is papylib.
            if not msn_in_list:
                self.LIST.append({'stock_id' : gtk.STOCK_NETWORK,
                                 'text' : _('Escargot Messenger')})
                self.listStore.append([self.render_icon(gtk.STOCK_NETWORK,
                                      gtk.ICON_SIZE_LARGE_TOOLBAR),
                                      _('Escargot Messenger')])
            self.msn_papylib = MSNPapylib(self.session)
            self.msn_papylib_page = self.msn_papylib
            self.page_dict.append(self.msn_papylib_page)
        elif msn_in_list:
            self.LIST.remove({'stock_id' : gtk.STOCK_NETWORK,
                         'text' : _('Escargot Messenger')})
            self.__refresh_list()

        if 'facebook' in self.session.SERVICES and self.session._is_facebook:
        # only when session is papylib.
            if not fb_in_list:
                self.LIST.append({'stock_id' : gtk.STOCK_NETWORK,
                                 'text' : _('Facebook')})
                self.listStore.append([self.render_icon(gtk.STOCK_NETWORK,
                                      gtk.ICON_SIZE_LARGE_TOOLBAR),
                                      _('Facebook')])
            self.facebook = Facebook(self.session)
            self.facebook_page = self.facebook
            self.page_dict.append(self.facebook_page)
        elif fb_in_list:
            self.LIST.remove({'stock_id' : gtk.STOCK_NETWORK,
                         'text' : _('Facebook')})
            self.__refresh_list()

        for i in range(len(self.page_dict)):
            self.notebook.append_page(self.page_dict[i])

    def __refresh_list(self):

        self.listStore.clear()

        for i in self.LIST:
            # we should use always the same icon size,
            # we can remove that field in LIST
            self.listStore.append([self.render_icon(i['stock_id'],
                                  gtk.ICON_SIZE_LARGE_TOOLBAR), i['text']])

    def _on_row_activated(self, treeview):
        # Get information about the row that has been selected
        cursor, obj = treeview.get_cursor()
        if not gui.gtkui.check_gtk3():
            self.showPage(cursor[0])
        else:
            if cursor:
                self.showPage(cursor.get_indices()[0])

    def showPage(self, index):
        self.notebook.set_current_page(index)
        self.current_page = index
        self.page_dict[index].on_update()

    def set_page(self, index):
        self.showPage(index)
        selection = self.treeview.get_selection()
        selection.select_path(index)

from gi.repository import GObject, Gtk as _Gtk


class SwitchRow(_Gtk.Box):
    '''una opción de sí/no con un interruptor deslizante (Gtk.Switch) a la
    derecha y el texto a la izquierda. Se usa igual que un CheckButton:
    get_active(), set_active() y la señal "toggled"; un clic en el texto
    también cambia el interruptor.'''

    __gsignals__ = {'toggled': (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, text):
        _Gtk.Box.__init__(self, orientation=_Gtk.Orientation.HORIZONTAL,
                          spacing=12)
        self.label = _Gtk.Label(label=text)
        self.label.set_xalign(0)
        events = _Gtk.EventBox()
        events.set_visible_window(False)
        events.add(self.label)
        events.connect('button-release-event', self._on_label_clicked)
        self.switch = _Gtk.Switch()
        self.switch.set_valign(_Gtk.Align.CENTER)
        self.switch.connect('notify::active', self._on_switch)
        self.pack_start(events, True, True, 0)
        self.pack_end(self.switch, False, False, 0)
        self.set_margin_top(2)
        self.set_margin_bottom(2)

    def _on_switch(self, _switch, _param):
        self.emit('toggled')

    def _on_label_clicked(self, _widget, event):
        if event.button == 1 and self.is_sensitive():
            self.switch.set_active(not self.switch.get_active())
        return False

    def get_active(self):
        return self.switch.get_active()

    def set_active(self, value):
        self.switch.set_active(bool(value))

    def get_label(self):
        return self.label.get_text()

    def set_label(self, text):
        self.label.set_text(text)


def _papylib_endpoint_default():
    '''«Chac Mool (nombre del equipo)»: el botón de restablecer del nombre
    de la ubicación vuelve a este valor'''
    try:
        from e3.papylib.Session import default_endpoint_name
        return default_endpoint_name()
    except Exception:
        return 'Chac Mool'


class BaseTable(gtk.Table):
    """a base table to display preferences
    """
    def __init__(self, rows, columns, homogeneous=False):
        """constructor
        """
        gtk.Table.__init__(self, rows, columns, homogeneous)
        self.rows = rows
        self.columns = columns
        self.set_row_spacings(4)
        self.set_col_spacings(4)

        self.current_row = 0

    def add_text(self, text, column, row,
                 align_left=False, line_wrap=True):
        """add a label with thext to row and column, align the text left if
        align_left is True
        """
        label = gtk.Label(text)
        self.add_label(label, column, row, align_left)

    def add_label(self, label, column, row,
                  align_left=False, line_wrap=True):
        """add a label with thext to row and column, align the text left if
        align_left is True
        """
        if align_left:
            label.set_alignment(0.0, 0.5)

        label.set_line_wrap(line_wrap)
        self.attach(label, column, column + 1, row, row + 1, yoptions=0)
        self.current_row += 1


    def add_button(self, text, column, row,
                   on_click, xoptions=gtk.EXPAND|gtk.FILL,
                   yoptions=gtk.EXPAND|gtk.FILL):
        """add a button with text to the row and column, connect the clicked
        event to on_click"""
        button = gtk.Button(text)
        button.connect('clicked', on_click)
        self.attach(button, column, column + 1, row, row + 1, xoptions,
                yoptions)

    def append_row(self, widget, row=None):
        """append a row to the table
        """
        increment_current_row = False
        if row is None:
            row = self.current_row
            increment_current_row = True

        self.attach(widget, 0, self.columns, row, row + 1, yoptions=gtk.SHRINK)

        if increment_current_row:
            self.current_row += 1

    def create_entry_default(self, text, format_type,
                             property_name, default, tooltip_text,
                             has_help=True, has_apply=False):
        """creates a row with a label and a entry, set the value to the
        value of property_name if exists, if not set it to default.
         Add a reset button that sets the value to the default"""

        def on_reset_clicked(button, entry, default):
            """called when the reset button is clicked, set
            entry text to default"""
            entry.set_text(default)

        def on_entry_changed(entry, property_name):
            """called when the content of an entry changes,
            set the value of the property to the new value"""
            self.set_attr(property_name, entry.get_text())

        def on_apply_clicked(button, entry, property_name):
            """called when the apply button is clicked"""
            on_entry_changed(entry, property_name)

        def on_key_press(self, event, property_name):
            """called when ENTER or RETURN is pressed"""
            if (event.keyval == gtk.keysyms.Return or \
                event.keyval == gtk.keysyms.KP_Enter):
                on_entry_changed(entry, property_name)
                return

        def on_help_clicked(button, format_type):
            """called when the help button is clicked"""
            extension.get_default('dialog').contactlist_format_help(format_type)

        hbox = gtk.HBox(spacing=4)
        label = gtk.Label(text)
        label.set_alignment(0.0, 0.5)
        text = self.get_attr(property_name)

        entry = gtk.Entry()
        entry.set_text(text)

        hbox.pack_start(label)
        hbox.pack_start(entry, False)

        if has_apply:
            entry_apply = gtk.Button()
            entry_apply.set_label(_('Apply'))
            hbox.pack_start(entry_apply, False)
            help_image = gtk.image_new_from_stock(gtk.STOCK_APPLY,
                                                  gtk.ICON_SIZE_MENU)
            entry_apply.set_image(help_image)
            entry_apply.connect('clicked', on_apply_clicked, entry, property_name)
            entry.connect('key-press-event', on_key_press, property_name)
        else:
            entry.connect('changed', on_entry_changed, property_name)

        reset = gtk.Button()
        hbox.pack_start(reset, False)
        reset_image = gtk.image_new_from_stock(gtk.STOCK_CLEAR,
                                               gtk.ICON_SIZE_MENU)
        reset.set_label(_('Reset'))
        reset.set_image(reset_image)
        reset.connect('clicked', on_reset_clicked, entry, default)

        if has_help:
            entry_help = gtk.Button()
            hbox.pack_start(entry_help, False)
            help_image = gtk.image_new_from_stock(gtk.STOCK_HELP,
                                                  gtk.ICON_SIZE_MENU)
            entry_help.set_image(help_image)
            entry_help.connect('clicked', on_help_clicked, format_type)
            entry_help.set_tooltip_text(tooltip_text)

        return hbox

    def append_entry_default(self, text, format_type,
                             property_name, default, tooltip_text,
                             has_help=True, has_apply=False):
        """append a row with a label and a entry, set the value to the
        value of property_name if exists, if not set it to default.
         Add a reset button that sets the value to the default"""
        hbox = self.create_entry_default(text, format_type,
                             property_name, default, tooltip_text,
                             has_help, has_apply)

        self.append_row(hbox, None)

    def create_check(self, text, property_name):
        """create a CheckButton and
        set the check state with default
        """
        default = self.get_attr(property_name)
        widget = SwitchRow(text)
        widget.set_active(default)
        widget.connect('toggled', self.on_toggled, property_name)
        return widget

    def append_check(self, text, property_name, row=None):
        """append a row with a check box with text as label and
        set the check state with default
        """
        widget = self.create_check(text, property_name)
        self.append_row(widget, row)
        return widget

    def append_range(self, text, property_name,
                     min_val, max_val,is_int=True, marks=[]):
        """append a row with a scale to select an integer value between
        min and max
        """
        hbox = gtk.HBox()
        hbox.set_homogeneous(True)
        label = gtk.Label(text)
        label.set_alignment(0.0, 0.5)
        default = self.get_attr(property_name)

        if default is None:
            default = min_val

        scale = gtk.HScale()
        scale.set_range(min_val, max_val)
        scale.set_value(default)

        if is_int:
            scale.set_digits(0)

        for mark in marks:
            scale.add_mark(mark, gtk.POS_BOTTOM, None)

        hbox.pack_start(label, True, True)
        hbox.pack_start(scale, False)

        scale.connect('button_release_event', self.on_range_changed,
                      property_name, is_int)

        self.append_row(hbox, None)
        return scale

    def fill_combo(self, combo, getter, property_name, values=None):
        if values:
            default = getter()[values.index(self.get_attr(property_name))]
        else:
            default = self.get_attr(property_name)
        count = 0
        default_count = 0
        for item in getter():
            combo.append_text(item)
            if item == default:
                default_count = count

            count += 1

        combo.set_active(default_count)

    def create_combo (self, getter, property_name,
                      values=None, changed_cb = None):

        combo = gtk.combo_box_new_text()
        self.fill_combo(combo, getter, property_name, values)
        if changed_cb:
            combo.connect('changed', changed_cb,
                          property_name, values)
        else:
            combo.connect('changed', self.on_combo_changed,
                          property_name, values)
        return combo

    def create_combo_with_label(self, text,
                                getter, property_name,
                                values=None, changed_cb = None):
        """creates and return a new ComboBox with a label and append
           values to the combo
        """
        hbox = gtk.HBox()
        hbox.set_homogeneous(True)
        label = gtk.Label(text)
        label.set_alignment(0.0, 0.5)
        combo = self.create_combo(getter, property_name, values, changed_cb)

        hbox.pack_start(label, True, True)
        hbox.pack_start(combo, False)

        return hbox

    def append_combo(self, text, getter, property_name, values=None):
        """append a label and a combo and adds values to it
        """
        hbox = self.create_combo_with_label(text, getter, property_name, values)
        self.append_row(hbox, None)

    def append_markup(self, text):
        """append a label
        """
        hbox = gtk.HBox()
        hbox.set_homogeneous(True)
        label = gtk.Label()
        label.set_alignment(0.0, 0.5)
        label.set_markup(text)

        hbox.pack_start(label, True, True)
        # espacio arriba de cada título de sección (salvo el primero)
        # para que no quede pegado a la opción anterior
        if self.current_row > 0:
            hbox.set_margin_top(14)

        self.append_row(hbox, None)

    def on_combo_changed(self, combo, property_name, values=None):
        """callback called when the selection of the combo changed
        """
        if not(values):
            self.set_attr(property_name, combo.get_active_text())
        else:
            self.set_attr(property_name, values[combo.get_active()])

    def on_range_changed(self, scale, widget, property_name, is_int):
        """callback called when the selection of the combo changed
        """
        value = scale.get_value()

        if is_int:
            value = int(value)

        self.set_attr(property_name, value)

    def on_toggled(self, checkbutton, property_name):
        """default callback for a cehckbutton, set property_name
        to the status of the checkbutton
        """
        self.set_attr(property_name, checkbutton.get_active())

    def get_attr(self, name):
        """return the value of an attribute, if it has dots, then
        get the values until the last
        """

        obj = self
        for attr in name.split('.'):
            obj = getattr(obj, attr)

        return obj

    def set_attr(self, name, value):
        """set the value of an attribute, if it has dots, then
        get the values until the last
        """

        obj = self
        terms = name.split('.')

        for attr in terms[:-1]:
            obj = getattr(obj, attr)

        setattr(obj, terms[-1], value)
        return obj

    def get_attr_or_default(self, obj, name, default=None):
        """try to get the value of the attribute 'name' from obj, if it
        doesn't exist return default"""
        if not hasattr(obj, name):
            if hasattr(obj, 'func_globals') and name in list(obj.__globals__.keys()):
                return obj.__globals__[name]

            return default

        return getattr(obj, name)

    def on_update(self):
        pass

class MainWindow(BaseTable):
    """the panel to display/modify the config related to the gui
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 17, 2)
        self.set_border_width(5)
        self.session = session

        ContactList = extension.get_default('contact list')

        self.append_markup('<b>'+_('User panel:')+'</b>')
        self.append_check(_('Show user panel'),
            'session.config.b_show_userpanel')
        self.append_markup('<b>'+_('Contact list:')+'</b>')
        avatar_size = self.append_range(_('Contact list avatar size'),
            'session.config.i_avatar_size', 18, 64, marks=[32, 48])

        self.append_entry_default(_('Nick format'), 'nick',
                                  'session.config.nick_template_clist',
                                  ContactList.NICK_TPL, _('Nick Format Help'),
                                  has_apply=True)
        self.append_entry_default(_('Group format'), 'group',
                                  'session.config.group_template',
                                  ContactList.GROUP_TPL, _('Group Format Help'),
                                  has_apply=True)

        # antes era "nick renderer" en la pestaña Extensiones
        plus = SwitchRow(
            _('Show MSN Plus colors and formatting in names'))
        plus.set_tooltip_text(_('Codes like [b]bold[/b] or [c=4]color[/c] '
                                'in nicknames. Turned off, the codes are '
                                'removed and only the text is shown.'))
        plus.set_active(self._msnplus_in_use())
        plus.connect('toggled', self._on_msnplus_toggled)
        self.append_row(plus, None)

        # aviso de versión nueva (no en la Microsoft Store ni en Flatpak:
        # ahí las actualizaciones llegan solas)
        from e3.common import UpdateCheck
        if not UpdateCheck.updates_managed_elsewhere():
            self.session.config.get_or_set('b_notify_new_version', True)
            self.append_markup('<b>'+_('Updates:')+'</b>')
            self.append_check(_('Notify when a new version is available'),
                'session.config.b_notify_new_version')

        if sys.platform == 'darwin':

            def do_hideshow(widget):
                if widget.get_active():
                    subprocess.call('defaults write '
                                    '/Applications/emesene.app/Contents/Info'
                                    ' LSUIElement -bool false', shell=True)
                else:
                    subprocess.call('defaults write '
                                    '/Applications/emesene.app/Contents/Info'
                                    ' LSUIElement -bool true', shell=True)

            self.append_markup('<b>'+_('OS X Integration:')+'</b>')
            self.session.config.get_or_set('b_show_dock_icon', True)

            button = self.append_check(_('Show dock icon '
                                       '(requires restart of emesene)'),
                                       'session.config.b_show_dock_icon')
            button.connect("toggled", do_hideshow)
            self.session.config.get_or_set('b_hide_menu', False)
            button = self.append_check(_('Hide menu'),
                                       'session.config.b_hide_menu')


        self.show_all()

    @staticmethod
    def _nick_renderers():
        '''(con formato de MSN Plus, sin formato)'''
        plus = no_plus = None
        for ext in (extension.get_extensions('nick renderer') or {}).values():
            if ext.__name__ == 'CellRendererPlus':
                plus = ext
            elif ext.__name__ == 'CellRendererNoPlus':
                no_plus = ext
        return plus, no_plus

    def _msnplus_in_use(self):
        plus, _no_plus = self._nick_renderers()
        return plus is not None and \
            extension.get_default('nick renderer') is plus

    def _on_msnplus_toggled(self, check):
        plus, no_plus = self._nick_renderers()
        cls = plus if check.get_active() else no_plus
        if cls is None:
            return
        identifier = extension._get_class_name(cls)
        extension.set_default_by_id('nick renderer', identifier)
        if self.session.config.d_extensions is None:
            self.session.config.d_extensions = {}
        self.session.config.d_extensions['nick renderer'] = identifier

class ConversationWindow(BaseTable):
    """the panel to display/modify the config related to the gui
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 17, 1)
        self.set_border_width(5)
        self.session = session

        # override text color option

        cb_override_text_color = self.create_check(
                                        _('Override incoming text color'),
                                        'session.config.b_override_text_color')

        self.session.config.subscribe(self._on_cb_override_text_color_toggled,
            'b_override_text_color')

        def on_color_selected(cb):
            col = cb.get_color()
            col_e3 = e3.base.Color(col.red, col.green, col.blue)
            self.set_attr('session.config.override_text_color',
                          '#'+col_e3.to_hex())

        self.b_text_color = gtk.ColorButton(color=gtk.gdk.color_parse(
                            self.get_attr('session.config.override_text_color')))
        self.b_text_color.set_use_alpha(False)
        self.b_text_color.connect('color-set', on_color_selected)
        h_color_box = gtk.HBox(spacing=12)
        h_color_box.pack_start(cb_override_text_color, True, True)
        h_color_box.pack_start(self.b_text_color, False, False)

        # preference list

        self.session.config.get_or_set('i_tab_position', 0)
        self.tab_pos_cb = self.create_combo_with_label(_('Tab position'),
            self.get_tab_positions, 'session.config.i_tab_position',list(range(4)))

        self.int_mode = 2
        if session.config.b_single_window:
            self.int_mode = 0
        elif session.config.b_conversation_tabs:
            self.int_mode = 1

        self.integrated_mode_cb = self.create_combo_with_label(_('Integrated mode'),
            self.get_integrated_mode, 'int_mode', list(range(3)),
            self._on_integrated_mode_change)

        self.session.config.get_or_set('b_avatar_on_left', False)
        self.session.config.get_or_set('b_toolbar_small', False)
        self.session.config.get_or_set('b_escape_hotkey', True)
        self.session.config.get_or_set('b_close_button_on_tabs', True)
        self.session.config.get_or_set('b_show_avatar_in_taskbar', True)

        self.append_markup('<b>'+_('Layout')+'</b>')
        self.append_row(self.integrated_mode_cb)
        self.append_row(self.tab_pos_cb)
        self.append_check(_('Show conversation header'),
            'session.config.b_show_header')
        self.append_check(_('Show conversation toolbar'),
            'session.config.b_show_toolbar')
        self.append_check(_('Show close button on tabs'),
            'session.config.b_close_button_on_tabs')
        # Avatar-on-left sensitivity depends on side panel visibility
        self.cb_avatar_left = self.create_check(_('Avatar on conversation left side'),
            'session.config.b_avatar_on_left')
        self.append_row(self.cb_avatar_left)

        self.append_markup('<b>'+_('Appearance')+'</b>')
        self.append_check(_('Show emoticons'),
                          'session.config.b_show_emoticons')
        self.append_check(_('Show messages in colored bubbles'),
                          'session.config.b_conversation_bubbles')
        # small-toolbar sensitivity depends on conversation toolbar visibility
        self.cb_small_toolbar = self.create_check(_('Small conversation toolbar'),
            'session.config.b_toolbar_small')
        self.session.config.subscribe(self._on_cb_show_toolbar_changed,
            'b_show_toolbar')
        self.append_row(self.cb_small_toolbar)
        self.append_check(_('Show avatars in taskbar instead of status icons'),
            'session.config.b_show_avatar_in_taskbar')

        self.append_row(h_color_box)

        #update ColorButton sensitive
        self._on_cb_override_text_color_toggled(
                self.session.config.get_or_set('b_override_text_color', False))

        avatar_size = self.append_range(_('Conversation avatar size'),
            'session.config.i_conv_avatar_size', 18, 128, marks=[32,64,96])

        #update small-toolbar sensitivity
        self._on_cb_show_toolbar_changed(self.session.config.get_or_set('b_show_toolbar', True))

        self.append_markup('<b>'+_('Behavior')+'</b>')
        self.append_check(_('Start minimized/iconified'),
                          'session.config.b_conv_minimized')
        self.append_check(_('Enable escape hotkey to close tabs'),
            'session.config.b_escape_hotkey')
        self.append_check(_('Allow auto scroll in conversation'),
            'session.config.b_allow_auto_scroll')
        self.session.config.get_or_set('b_show_typing', True)
        self.append_check(_('Show when the contact is typing'),
            'session.config.b_show_typing')

        # envío: botón Enviar y qué hace Enter
        self.session.config.get_or_set('b_show_send_button', False)
        self.session.config.get_or_set('b_send_with_enter', True)
        self.append_markup('<b>'+_('Sending messages')+'</b>')
        self.append_check(_('Show a Send button'),
            'session.config.b_show_send_button')
        self.cb_send_with_enter = self.create_check(
            _('Also send with Enter (Shift+Enter: new line)'),
            'session.config.b_send_with_enter')
        self.cb_send_with_enter.set_tooltip_text(
            _('If unchecked, Enter adds a new line and messages are sent '
              'with the Send button or with Ctrl+Enter'))
        indented = gtk.Alignment(0, 0.5, 1, 0)
        indented.set_padding(0, 0, 24, 0)
        indented.add(self.cb_send_with_enter)
        self.append_row(indented)
        self.session.config.subscribe(self._on_cb_show_send_button_changed,
            'b_show_send_button')
        self._on_cb_show_send_button_changed(
            self.session.config.b_show_send_button)

        self.show_all()

    def _on_cb_show_send_button_changed(self, value):
        # sin botón, Enter siempre envía: la opción no aplica
        self.cb_send_with_enter.set_sensitive(bool(value))

    def _on_cb_show_toolbar_changed(self, value):
        self.cb_small_toolbar.set_sensitive(value)

    def get_tab_positions(self):
        return [_("Top"), _("Bottom"), _("Left"), _("Right")]

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_cb_show_send_button_changed,
            'b_show_send_button')
        self.session.config.unsubscribe(self._on_cb_show_toolbar_changed,
            'b_show_toolbar')
        self.session.config.unsubscribe(self._on_cb_override_text_color_toggled,
            'b_override_text_color')

    def _on_cb_override_text_color_toggled(self, value):
        self.b_text_color.set_sensitive(value)

    def _on_integrated_mode_change(self, combo, property_name, value):
        self.int_mode = combo.get_active()
        if self.int_mode == 0:
            self.session.config.b_single_window = True
            self.session.config.b_conversation_tabs = True
        elif self.int_mode == 1:
            self.session.config.b_single_window = False
            self.session.config.b_conversation_tabs = True
        else:
            self.session.config.b_single_window = False
            self.session.config.b_conversation_tabs = False
        self.tab_pos_cb.set_sensitive(self.session.config.b_conversation_tabs)

    def get_integrated_mode(self):
        return [_("Single Window"),
                _("Tabbed Conversations"),
                _("Multiple Conversations")]

class Sound(BaseTable):
    """the panel to display/modify the config related to the sounds
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 7, 1)
        self.set_border_width(5)
        self.session = session
        self.array = []
        self.append_markup('<b>'+_('General:')+'</b>')
        self.mute_sound = self.append_check(_('Mute sounds'),
            'session.config.b_mute_sounds')
        self.append_markup('<b>'+_('Users events:')+'</b>')
        self.array.append(self.append_check(_('Play sound on contact online'),
            'session.config.b_play_contact_online'))
        self.array.append(self.append_check(_('Play sound on contact offline'),
            'session.config.b_play_contact_offline'))
        self.append_markup('<b>'+_('Messages events:')+'</b>')
        self.array.append(self.append_check(_('Play sound on sent message'),
            'session.config.b_play_send'))
        self.array.append(self.append_check(_('Play sound on first received message'),
            'session.config.b_play_first_send'))
        self.array.append(self.append_check(_('Play sound on received message'),
            'session.config.b_play_type'))
        self.array.append(self.append_check(_('Play sound on nudge'),
            'session.config.b_play_nudge'))
        self.array.append(self.append_check(_('Mute sounds when the conversation has focus'),
            'session.config.b_mute_sounds_when_focussed'))

        self._on_mute_sounds_changed(self.session.config.b_mute_sounds)

        self.session.config.subscribe(self._on_mute_sounds_changed,
            'b_mute_sounds')

        self.show_all()

    def _on_mute_sounds_changed(self, value):
        self.mute_sound.set_active(value)
        for i in self.array:
            i.set_sensitive(not value)

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_mute_sounds_changed,
            'b_mute_sounds')

class Notification(BaseTable):
    """the panel to display/modify the config related to the notifications
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 4, 1)
        self.set_border_width(5)
        self.session = session
        self.array = []

        self.append_markup('<b>'+_('General:')+'</b>')
        self.append_check(_('Mute notifications'),
            'session.config.b_mute_notification')
        self.array.append(self.append_check(_('Only when available'),
            'session.config.b_notify_only_when_available'))
        self.append_markup('<b>'+_('Users events:')+'</b>')
        self.array.append(self.append_check(_('Notify on contact online'),
            'session.config.b_notify_contact_online'))
        self.array.append(self.append_check(_('Notify on contact offline'),
            'session.config.b_notify_contact_offline'))
        self.append_markup('<b>'+_('Messages events:')+'</b>')
        self.array.append(self.append_check(_('Notify on received message'),
            'session.config.b_notify_receive_message'))
        self.array.append(self.append_check(_('Notify when a contact is typing'),
            'session.config.b_notify_typing'))
        self.array.append(self.append_check(_('Notify also when the conversation has focus'),
            'session.config.b_notify_when_focussed'))
        if self.session and self.session.session_has_service(e3.Session.SERVICE_ENDPOINTS):
            self.append_markup('<b>'+_('Security events:')+'</b>')
            self.array.append(self.append_check(_('Notify when signed in from another location'),
                'session.config.b_notify_endpoint_added'))
            self.array.append(self.append_check(_('Notify when information of signed in location is changed'),
                'session.config.b_notify_endpoint_updated'))

        self._add_popup_settings()

        self._on_mute_notification_changed(self.session.config.b_mute_notification)

        self.session.config.subscribe(self._on_mute_notification_changed,
            'b_mute_notification')

        self.show_all()

    def _add_popup_settings(self):
        '''ventanas emergentes de Chac Mool (estilo MSN)'''
        config = self.session.config
        config.get_or_set('b_chacmool_popups', os.name == 'nt')
        config.get_or_set('s_popup_position', 'bottom-right')
        config.get_or_set('i_popup_seconds', 7)

        self.append_markup('<b>'+_('Pop-up windows:')+'</b>')
        self.array.append(self.append_check(
            _('Use Chac Mool pop-ups (Messenger style) instead of the '
              'system notifications'), 'session.config.b_chacmool_popups'))

        positions = [('bottom-right', _('Bottom right')),
                     ('top-right', _('Top right'))]
        position = gtk.ComboBoxText()
        for index, (key, label) in enumerate(positions):
            position.append_text(label)
            if key == config.s_popup_position:
                position.set_active(index)
        if position.get_active() < 0:
            position.set_active(0)

        def on_position(combo):
            config.s_popup_position = positions[combo.get_active()][0]
        position.connect('changed', on_position)

        seconds = gtk.SpinButton()
        seconds.set_range(2, 60)
        seconds.set_increments(1, 5)
        seconds.set_value(config.i_popup_seconds)

        def on_seconds(spin):
            config.i_popup_seconds = spin.get_value_as_int()
        seconds.connect('value-changed', on_seconds)

        test = gtk.Button(_('Try it'))
        test.connect('clicked', self._on_test_popup)

        row = gtk.HBox(spacing=6)
        row.pack_start(gtk.Label(_('Position:')), False, False)
        row.pack_start(position, False, False)
        row.pack_start(gtk.Label(_('Seconds:')), False, False)
        row.pack_start(seconds, False, False)
        row.pack_end(test, False, False)
        self.append_row(row)
        self.array.extend([position, seconds, test])

    def _on_test_popup(self, button):
        '''muestra una ventana de ejemplo con la configuración actual'''
        from gui.common import GtkNotification as popup
        popup.configure(self.session.config)
        logo = gui.theme.image_theme.logo
        popup.GtkNotification(
            'Chac Mool', _('This is how messages will look.'),
            'file://' + logo if logo else None)

    def _on_mute_notification_changed(self, value):
        for i in self.array:
            i.set_sensitive(not value)

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_mute_notification_changed,
            'b_mute_notification')

class Theme(BaseTable):
    """the panel to display/modify the config related to the theme
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 1, 1)
        self.set_border_width(5)
        self.session = session

        self.session.config.get_or_set('adium_theme', 'renkoo')

        self.tabs = ExtensionList.ThemeList(session)

        self.tabs.append_theme_tab(_('Image theme'), 'images',
                                   gui.theme.image_themes,
                                   'session.config.image_theme')

        self.tabs.append_theme_tab(_('Sound theme'), 'sounds',
                                   gui.theme.sound_themes,
                                   'session.config.sound_theme',
                                   self._on_sound_combo_changed)

        self.tabs.append_theme_tab(_('Emote theme'), 'emotes',
                                   gui.theme.emote_themes,
                                   'session.config.emote_theme')

        adium_tab = self.tabs.append_theme_tab(_('Adium theme'),
                                           'conversations',
                                           gui.theme.conv_themes,
                                           'session.config.adium_theme',
                                           self._on_adium_theme_combo_changed)
        self.add(self.tabs)

        hbox = gtk.HBox(True)
        label = gtk.Label(_('Adium theme variant'))
        label.set_alignment(0.0, 0.5)
        self.adium_variant_combo = self.create_combo(gui.theme.conv_theme.get_theme_variants,
                'session.config.adium_theme_variant',
                changed_cb = self._on_adium_variant_combo_changed)

        hbox.pack_start(label, True, True)
        hbox.pack_start(self.adium_variant_combo, False)
        adium_tab.pack_start(hbox, False)

        # usar el tema de Adium en las ventanas de conversación (WebKit2)
        self.adium_use_check = SwitchRow(
            _('Use the Adium theme in conversation windows (applies to '
              'the conversations you open next)'))
        self.adium_use_check.set_active(self._adium_output_in_use())
        self.adium_use_check.connect('toggled', self._on_adium_use_toggled)
        adium_tab.pack_start(self.adium_use_check, False)
        self.session.config.get_or_set('b_adium_hw_acceleration', True)
        self.adium_accel_check = self.create_check(
            _('Use hardware acceleration (smoother scrolling)'),
            'session.config.b_adium_hw_acceleration')
        self.adium_accel_check.set_tooltip_text(
            _('Turn it off if conversations look wrong or blank on this '
              'computer.'))
        self.adium_accel_check.set_sensitive(gui.gtkui.ADIUM_AVAILABLE)
        adium_tab.pack_start(self.adium_accel_check, False)
        self.adium_accel_check.show()
        if gui.gtkui.ADIUM_AVAILABLE:
            note = _('Applies to conversation windows opened from now on.')
        else:
            self.adium_use_check.set_sensitive(False)
            note = _('Requires WebKit2GTK. On Debian or Ubuntu install it '
                     'with: sudo apt install gir1.2-webkit2-4.1')
        note_label = gtk.Label(note)
        note_label.set_alignment(0.0, 0.5)
        note_label.set_line_wrap(True)
        note_label.set_selectable(True)
        adium_tab.pack_start(note_label, False)
        self.adium_use_check.show()
        note_label.show()

    @staticmethod
    def _adium_output_class():
        if not gui.gtkui.ADIUM_AVAILABLE:
            return None
        from . import AdiumTextBox
        return AdiumTextBox.OutputText

    def _adium_output_in_use(self):
        adium = self._adium_output_class()
        return adium is not None and \
            extension.get_default('conversation output') is adium

    def _on_adium_use_toggled(self, check):
        from . import TextBox
        adium = self._adium_output_class()
        cls = adium if (check.get_active() and adium) else TextBox.OutputText
        identifier = extension._get_class_name(cls)
        extension.set_default_by_id('conversation output', identifier)
        if self.session.config.d_extensions is None:
            self.session.config.d_extensions = {}
        self.session.config.d_extensions['conversation output'] = identifier

    def on_update(self):
        self.tabs.on_update()

    def _on_sound_combo_changed(self, property_name, value):
        #update sound theme config
        self.set_attr(property_name, value)
        gui.theme.sound_theme = value

    def _on_adium_variant_combo_changed(self, combo,
                                        property_name, value):

        variant_name = combo.get_active_text()
        #update adium variants combo
        self.set_attr(property_name, variant_name)
        gui.theme.conv_theme.variant = variant_name

    def _on_adium_theme_combo_changed(self, property_name, value):
        #update adium variants combo
        self.set_attr(property_name, value)

        gui.theme.conv_theme = value
        #clear combo
        self.adium_variant_combo.get_model().clear()
        self.fill_combo(self.adium_variant_combo,
            gui.theme.conv_theme.get_theme_variants,
            'session.config.adium_theme_variant')

class Update(BaseTable):
    """the panel to display/modify the config related to the theme
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 1, 1)
        self.set_border_width(5)
        self.session = session

        self.tabs = ExtensionList.UpdateList(session)

        self.tabs.append_theme(_('Image theme'), 'images',
                               gui.theme.image_themes,
                               'session.config.image_theme')

        self.tabs.append_theme(_('Sound theme'), 'sounds',
                               gui.theme.sound_themes,
                               'session.config.sound_theme')

        self.tabs.append_theme(_('Emote theme'), 'emotes',
                               gui.theme.emote_themes,
                               'session.config.emote_theme')

        self.tabs.append_theme(_('Adium theme'), 'conversations',
                               gui.theme.conv_themes,
                               'session.config.adium_theme')
        self.add(self.tabs)

    def on_update(self):
        self.tabs.on_update()

# categorías que se eligen en otra parte de Preferencias (o que no tiene
# caso elegir): no se muestran en la pestaña Extensiones
HIDDEN_CATEGORIES = ('conversation output',   # Temas > Tema de Adium
                     'history exporter',      # al guardar el historial
                     'nick renderer',         # Ventana principal
                     'notificationGUI',       # Notificaciones
                     'notificationImage', 'nice bar', 'smiley label')


def category_label(category):
    '''nombre de una categoría para mostrar'''
    labels = {
        'below menu': _('Main window: below the menu'),
        'below panel': _('Main window: below your picture and name'),
        'below userlist': _('Main window: below the contact list'),
        'below conversation': _('Conversation window: below the messages'),
        'conversation info': _('Conversation window: pictures'),
        'tray icon': _('Icon next to the clock'),
    }
    return labels.get(category, category)


class Extension(BaseTable):
    """the panel to display/modify the config related to the extensions
    """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 8, 2)
        self.set_border_width(5)
        self.session = session

        self.category_info = gtk.Label('')
        self.name_info = gtk.Label('')
        self.description_info = gtk.Label('')
        self.author_info = gtk.Label('')
        self.website_info = gtk.Label('')
        self.extensions = gtk.combo_box_new_text()
        self.categories = gtk.combo_box_new_text()
        self.extension_list = []
        self.category_ids = []

        self._add_info_widgets()
        self._add_categories_and_extensions_combos()

    def _add_info_widgets(self):
        """add the widgets that will display the information of the extension
        category and the selected extension
        """
        def on_activate_link(label, uri):
            gui.base.Desktop.open(uri)
            return True

        self.add_text(_('Categories'), 0, 0, True)
        self.add_text(_('Selected'), 0, 1, True)
        self.add_text('', 0, 2, True)
        self.add_text(_('Name'), 0, 3, True)
        self.add_text(_('Description'), 0, 4, True)
        self.add_text(_('Author'), 0, 5, True)
        self.add_text(_('Website'), 0, 6, True)

        self.add_label(self.name_info, 1, 3, True)
        self.description_info.set_width_chars(40)
        self.add_label(self.description_info, 1, 4, True)
        self.add_label(self.author_info, 1, 5, True)
        self.website_info.connect('activate-link', on_activate_link)
        self.add_label(self.website_info, 1, 6, True)

        hint = gtk.Label(_('Some parts of Chac Mool have more than one '
                           'version; here you choose which one to use. '
                           'Plugins can add more options.'))
        hint.set_alignment(0.0, 0.5)
        hint.set_line_wrap(True)
        self.attach(hint, 0, 2, 7, 8, yoptions=0)

    def _add_categories_and_extensions_combos(self):
        """add the widgets to display the extensions"""

        self._fill_categories()

        self.categories.connect('changed', self._on_category_changed)
        self.ext_id = self.extensions.connect('changed',
                                              self._on_extension_changed)
        self.attach(self.categories, 1, 2, 0, 1, yoptions=0)
        self.attach(self.extensions, 1, 2, 1, 2, yoptions=0)
        self.categories.set_active(0)

    def _fill_categories(self):
        '''las categorías con más de una opción (sin las ocultas)'''
        self.category_ids = [category for category in
                             extension.get_multiextension_categories()
                             if category not in HIDDEN_CATEGORIES]
        self.category_ids.sort(key=category_label)
        for category in self.category_ids:
            self.categories.append_text(category_label(category))

    def _current_category(self):
        index = self.categories.get_active()
        if index < 0 or index >= len(self.category_ids):
            return None
        return self.category_ids[index]

    def _on_category_changed(self, combo):
        """callback called when the category on the combo changes"""
        if self.extensions.handler_is_connected(self.ext_id):
            self.extensions.disconnect(self.ext_id)
        self.extensions.get_model().clear()
        self.extension_list = []
        category = self._current_category()
        if category is None:
            return
        default = extension.get_default(category)
        extensions = extension.get_extensions(category)

        count = 0
        selected = 0
        for identifier, ext in extensions.items():
            if default is ext:
                selected = count

            self.extensions.append_text(self.get_attr_or_default(ext, 'NAME',
                ext.__name__))
            self.extension_list.append((ext, identifier))
            count += 1

        self.extensions.set_active(selected)
        self.ext_id = self.extensions.connect('changed',
                                              self._on_extension_changed)
        self._on_extension_changed(self.extensions)

    def _on_extension_changed(self, combo):
        """callback called when the extension on the combo changes"""
        category = self._current_category()
        extension_index = self.extensions.get_active()

        # when the model is cleared this event is emited
        if extension_index == -1:
            return

        ext, identifier = self.extension_list[extension_index]
        if not extension.set_default_by_id(category, identifier):
            # TODO: revert the selection to the previous selected extension
            log.warning(_('Could not set %1 as default extension for %2') % \
                (extension_index, category))
            return
        else:
            if self.session.config.d_extensions is None:
                self.session.config.d_extensions = {}
            self.session.config.d_extensions[category] = identifier

        ext = extension.get_default(category)
        self._set_extension_info(ext)

    def _set_extension_info(self, ext):
        """fill the information about the ext"""
        name = self.get_attr_or_default(ext, 'NAME', '?')
        description = self.get_attr_or_default(ext, 'DESCRIPTION', '?')
        author = self.get_attr_or_default(ext, 'AUTHOR', '?')
        website = self.get_attr_or_default(ext, 'WEBSITE', '?')

        self.name_info.set_text(name)
        self.description_info.set_text(description)
        self.author_info.set_text(author)
        self.website_info.set_markup(MarkupParser.urlify(website))

    def on_update(self):
        '''called when changed to this page'''
        # se vuelve a llenar porque un complemento pudo agregar opciones
        self.categories.remove_all()
        self._fill_categories()
        self.categories.set_active(0)

class GeneralTab(BaseTable):
    """ This panel contains some msn-papylib specific settings """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 4, 2)
        self.set_border_width(5)
        self.session = session

        self.append_markup('<b>'+_('Conversation history')+'</b>')
        self.append_check(_('Save conversation history on this computer'),
                          'session.config.b_log_enabled')
        # cuántos mensajes guardados se muestran al abrir (0 = ninguno)
        history_count = gtk.SpinButton()
        history_count.set_range(0, 200)
        history_count.set_increments(5, 20)
        history_count.set_digits(0)
        history_count.set_value(
            self.session.config.get_or_set('i_local_history', 20))

        def on_count_changed(spin):
            self.session.config.i_local_history = int(spin.get_value())

        history_count.connect('value-changed', on_count_changed)
        count_label = gtk.Label(
            _('Saved messages to show when opening a conversation'))
        count_label.set_alignment(0.0, 0.5)
        count_box = gtk.HBox(spacing=6)
        count_box.pack_start(count_label, False, False)
        count_box.pack_start(history_count, False, False)
        self.append_row(count_box, None)
        self._history_count = history_count
        self._history_button = gtk.Button(
            _('Delete all saved conversations...'))
        self._history_button.connect('clicked', self._on_delete_history)
        self._history_label = gtk.Label('')
        self._history_label.set_alignment(0.0, 0.5)
        history_box = gtk.HBox(spacing=6)
        history_box.pack_start(self._history_button, False, False)
        history_box.pack_start(self._history_label, True, True)
        self.append_row(history_box, None)

        self._add_gif_settings()
        self._add_auto_away_settings()
        # las filas fijas de abajo contaban con que esta sección ocupaba 2
        extra = self.current_row - 2

        # language settings
        self.append_markup('<b>'+_('Language')+'</b>')
        # languages combobox
        self._language_management = get_language_manager()

        self.session.config.subscribe(self._on_language_changed,
                                      'language_config')

        self.add_text(_("Select language:"), 0, 3 + extra, True)

        default = 0
        index = 1
        combo_store = gtk.ListStore(str, str)
        combo_store.append((None, _('Automatic detection')))

        lang_dict = self._language_management.LANGUAGES_DICT

        for lang_key in sorted(lang_dict.keys()):
            combo_store.append((lang_key, lang_dict[lang_key]))
            if lang_key == self.session.config.language_config:
                default = index
            index += 1

        #in case we have some new language and it's not already on the DICT
        for lang_key in self._language_management.get_available_languages():
            if lang_key not in list(self._language_management.LANGUAGES_DICT.keys()):
                combo_store.append((lang_key, lang_key))
                if lang_key == self.session.config.language_config:
                    default = index
                index += 1

        if gui.gtkui.check_gtk3():
            self.language_combo = gtk.ComboBox.new_with_model(combo_store)
        else:
            self.language_combo = gtk.ComboBox(combo_store)

        cell = gtk.CellRendererText()
        self.language_combo.pack_start(cell, True)
        self.language_combo.add_attribute(cell, 'text', 1)
        self.language_combo.set_active(default)

        self.language_combo.connect('changed', self.on_language_combo_changed,
                                    'session.config.language_config')

        self.attach(self.language_combo, 2, 3, 3 + extra, 4 + extra, gtk.FILL, 0)

        #language option
        self.session.config.get_or_set("spell_lang", "en")
        self.lang_menu = self.create_combo(self.get_spell_langs, 'session.config.spell_lang')

        cb_check_spelling = self.create_check(
            _('Enable spell check if available \n(requires %s)')
            % 'python-gtkspell',
            'session.config.b_enable_spell_check')

        self.append_row(cb_check_spelling)
        self.attach(self.lang_menu, 2, 3, 4 + extra, 5 + extra, gtk.FILL, 0)

        self.session.config.subscribe(self._on_spell_change,
            'b_enable_spell_check')

        #update spell lang combo sensitivity
        self._on_spell_change(self.session.config.get_or_set('b_enable_spell_check', False))

        self.append_markup('<b>'+_('File transfers')+'</b>')
        self.append_check(_('Sort received files by sender'),
                          'session.config.b_download_folder_per_account')
        self.add_text(_('Save files to:'), 0, 7 + extra, True)

        def on_path_selected(f_chooser):
            ''' updates the download dir config value '''
            if f_chooser.get_filename() != self.session.config.download_folder:
                self.session.config.download_folder = f_chooser.get_filename()

        path_chooser = gtk.FileChooserDialog(
            title=_('Choose a Directory'),
            action=gtk.FILE_CHOOSER_ACTION_SELECT_FOLDER,
            buttons=(gtk.STOCK_CANCEL, gtk.RESPONSE_CANCEL,
                     gtk.STOCK_OPEN, gtk.RESPONSE_OK))
        fc_button = gtk.FileChooserButton(path_chooser)
        fc_button.set_current_folder(self.session.config.get_or_set("download_folder",
                e3.common.locations.downloads()))
        if gui.gtkui.check_gtk3():
            #setting on path_chooser didn't work
            fc_button.set_action (gtk.FILE_CHOOSER_ACTION_SELECT_FOLDER)
        fc_button.connect('selection-changed', on_path_selected)
        self.attach(fc_button, 2, 3, 7 + extra, 8 + extra, gtk.EXPAND|gtk.FILL, 0)

        self.append_markup('<b>'+_('Updates')+'</b>')
        self.append_check(_('Weekly check for plugins/themes updates on startup'),
                          'session.config.b_check_for_updates')

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_language_changed,
            'language_config')
        self.session.config.unsubscribe(self._on_spell_change,
            'b_enable_spell_check')

    def _on_language_changed(self,  lang):
        self._language_management.install_desired_translation(lang)

    def on_language_combo_changed(self, combo, property_name):
        index = combo.get_active()
        lang_key = combo.get_model()[index][0]
        self.set_attr(property_name, lang_key)

    def _on_spell_change(self, value):
        self.lang_menu.set_sensitive(value)

    def get_spell_langs(self):
        return sorted(set(list_dicts()))


    def _add_auto_away_settings(self):
        '''sección Estado: Ausente o Inactivo tras X minutos sin uso'''
        import e3
        from e3.common import idletime
        from gui.common import AutoAway
        config = self.session.config
        AutoAway.setup_config(config)

        self.append_markup('<b>' + _('Status') + '</b>')
        check = self.append_check(
            _('Change my status when I am inactive'),
            'session.config.b_auto_away')

        statuses = [(e3.status.AWAY, _('Away')), (e3.status.IDLE, _('Idle'))]
        combo = gtk.ComboBoxText()
        for index, (status, label) in enumerate(statuses):
            combo.append_text(label)
            if status == config.i_auto_away_status:
                combo.set_active(index)
        if combo.get_active() < 0:
            combo.set_active(0)

        def on_status(widget):
            config.i_auto_away_status = statuses[widget.get_active()][0]
        combo.connect('changed', on_status)

        minutes = gtk.SpinButton()
        minutes.set_range(1, 240)
        minutes.set_increments(1, 5)
        minutes.set_digits(0)
        minutes.set_value(config.i_auto_away_minutes)

        def on_minutes(spin):
            config.i_auto_away_minutes = spin.get_value_as_int()
        minutes.connect('value-changed', on_minutes)

        row = gtk.HBox(spacing=6)
        row.pack_start(gtk.Label(_('Show me as')), False, False)
        row.pack_start(combo, False, False)
        row.pack_start(gtk.Label(_('after')), False, False)
        row.pack_start(minutes, False, False)
        row.pack_start(gtk.Label(_('minutes')), False, False)
        self.append_row(row, None)

        def update(*_args):
            row.set_sensitive(check.get_active())
        check.connect('toggled', update)
        update()

        if not idletime.get().available:
            check.set_sensitive(False)
            row.set_sensitive(False)
            note = gtk.Label(_('This desktop does not tell programs how long '
                               'you have been inactive.'))
            note.set_alignment(0.0, 0.5)
            note.set_line_wrap(True)
            self.append_row(note, None)

    def _add_gif_settings(self):
        '''sección GIF: mostrar imágenes recibidas y servicio de búsqueda'''
        from e3.common import gifsearch
        config = self.session.config
        config.get_or_set('b_show_media_inline', True)

        self.append_markup('<b>' + _('GIFs') + '</b>')
        self.append_check(
            _('Show GIFs and images sent as links inside the conversation'),
            'session.config.b_show_media_inline')

        services = [(gifsearch.KlipyProvider.ID, 'KLIPY'),
                    (gifsearch.GiphyProvider.ID,
                     _('GIPHY (needs your own API key)')),
                    ('off', _('Disabled'))]
        combo = gtk.ComboBoxText()
        current = gifsearch.provider_id(config)
        for index, (pid, name) in enumerate(services):
            combo.append_text(name)
            if pid == current:
                combo.set_active(index)
        if combo.get_active() < 0:
            combo.set_active(0)

        key = gtk.Entry()
        key.set_width_chars(28)
        updating = []

        def show_key():
            pid = services[combo.get_active()][0]
            updating.append(True)
            key.set_text(gifsearch.own_key(config, pid))
            updating.pop()
            key.set_sensitive(pid != 'off')
            if gifsearch.DEFAULT_KEYS.get(pid):
                key.set_placeholder_text(
                    _('Leave empty to use the included key'))
            else:
                key.set_placeholder_text(_('Your API key'))

        def on_service(widget):
            config.s_gif_provider = services[widget.get_active()][0]
            show_key()

        def on_key(widget):
            pid = services[combo.get_active()][0]
            if not updating and pid != 'off':
                gifsearch.set_own_key(config, pid, widget.get_text())

        show_key()
        combo.connect('changed', on_service)
        key.connect('changed', on_key)

        service_label = gtk.Label(_('Search GIFs with:'))
        key_label = gtk.Label(_('API key:'))
        box = gtk.HBox(spacing=6)
        box.pack_start(service_label, False, False)
        box.pack_start(combo, False, False)
        box.pack_start(key_label, False, False)
        box.pack_start(key, True, True)
        self.append_row(box, None)

    def _on_delete_history(self, button):
        '''borra todas las conversaciones guardadas de esta cuenta'''
        dialog = gtk.MessageDialog(self.get_toplevel(), 0,
            gtk.MESSAGE_WARNING, gtk.BUTTONS_YES_NO,
            _('Delete all conversations saved on this computer for this '
              'account?'))
        dialog.format_secondary_text(
            _('This cannot be undone. Status and nick changes are kept.'))
        answer = dialog.run()
        dialog.destroy()
        if answer != gtk.RESPONSE_YES:
            return
        button.set_sensitive(False)
        self._history_label.set_text(_('Deleting...'))

        def done(count):
            def show():
                button.set_sensitive(True)
                self._history_label.set_text(
                    _('%d saved messages deleted') % (count or 0))
                return False
            glib.idle_add(show)

        self.session.logger.delete_chats(None, done)

class MSNPapylib(BaseTable):
    """ This panel contains some msn-papylib specific settings """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 1, 1)
        self.set_border_width(5)
        self.session = session

        align_prin = gtk.Alignment(0.5, 0.5, 1, 1)
        vbox = gtk.VBox(False, 5)
        vbox.set_border_width(10)
        align_prin.add(vbox)

        c_keep = SwitchRow(_("Keep-alive conversations"))
        c_keep.set_active(self.session.config.b_papylib_keepalive)
        c_keep.connect('toggled', self._on_keepalive_toggled)
        vbox.pack_start(c_keep, False, False)

        c_ep = SwitchRow(_("Disconnect other endpoints when logging in"))
        c_ep.set_active(self.session.config.b_papylib_disconnect_ep)
        c_ep.connect('toggled', self._on_ep_toggled)
        vbox.pack_start(c_ep, False, False)
        s_entry = self.create_entry_default(_('Endpoint name'), 'epname',
                                  'session.config.s_papylib_endpoint_name',
                                  _papylib_endpoint_default(),
                                  _('Name for this endpoint'),
                                  has_help=False, has_apply=True)
        self.session.config.subscribe(self._on_endpoint_name_changed,
                                      's_papylib_endpoint_name')
        vbox.pack_start(s_entry, False, False)

        l_text = gtk.Label(_('If you have problems with your nickname, '
                        'message or picture, open the Escargot website and '
                        'sign in with your account. Then restart Chac Mool.'))
        l_text.set_line_wrap(True)

        vbox.pack_start(l_text, False, False)

        hbox = gtk.HBox(False, 0)
        align2 = gtk.Alignment(0.5, 0.5, 1, 1)
        hbox.pack_start(align2, True, False)
        button = gtk.Button(_('Open escargot.chat website'))
        button.connect('clicked', self._on_live_profile_clicked)
        align2.add(button)

        vbox.pack_start(hbox, False, False)

        self.attach(align_prin, 0, 1, 0, 1)

        # lists to manage contacts
        self.privacy = PrivacySettings(self.session)
        vbox.pack_start(self.privacy, True, True)

        self.show_all()

    def _on_keepalive_toggled(self, widget):
        ''' enable/disable conversation's keepalives in papyon '''
        worker = self.session.get_worker()
        worker.keepalive_conversations = widget.get_active()
        self.session.config.b_papylib_keepalive = widget.get_active()

    def _on_ep_toggled(self, widget):
        ''' enable/disable conversation's keepalives in papyon '''
        worker = self.session.get_worker()
        worker.disconnect_ep = widget.get_active()
        self.session.config.b_papylib_disconnect_ep = widget.get_active()

    def _on_live_profile_clicked(self, arg):
        ''' called when live profile button is clicked '''
        profile_url = self.session.get_worker().profile_url
        gui.base.Desktop.open(profile_url)

    def _on_endpoint_name_changed(self, value):
        self.session.set_endpoint_name(value)

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_endpoint_name_changed,
                                        's_papylib_endpoint_name')

class Facebook(BaseTable):
    """ This panel contains some facebook specific settings """

    def __init__(self, session):
        """constructor
        """
        BaseTable.__init__(self, 1, 1)
        self.set_border_width(5)
        self.session = session

        self.append_markup('<b>'+_('Facebook Integration:')+'</b>')
        self.append_check(_('Enable Facebook integration'),
                          'session.config.b_fb_enable_integration')
        self.append_check(_('Automatically check Facebook mail'),
                          'session.config.b_fb_mail_check')
        self.append_check(_('Automatically download Facebook status'),
                          'session.config.b_fb_status_download')
        self.append_check(_('Publish Facebook status'),
                          'session.config.b_fb_status_write')
        self.append_check(_('Automatically download profile photo'),
                          'session.config.b_fb_picture_download')

        # box with help message
        if hasattr(gtk, "InfoBar"):
            eventBox = gtk.InfoBar()
            eventBox.set_message_type(gtk.MESSAGE_INFO)
            box = eventBox.get_content_area ()
        else:
            eventBox = gtk.EventBox()
            eventBox.modify_bg(gtk.STATE_NORMAL, gtk.gdk.Color('#EDDE5C'))
            # icon
            box = gtk.HBox()
            eventBox.add(box)

        # icon
        image = gtk.image_new_from_stock(gtk.STOCK_DIALOG_INFO,
                                         gtk.ICON_SIZE_LARGE_TOOLBAR)
        box.pack_start(image)

        markup = '<span foreground="black"> %s </span>'
        noticelabel = gtk.Label()
        text = _("<b>WARNING: This will reset your facebook token."
                 "\nemesene will ask you to login into facebook on"
                 " next login</b>")
        noticelabel.set_markup(markup % text)
        box.pack_start(noticelabel)

        self.append_row(eventBox, None)

        self.add_button(_('Reset Facebook settings'), 0, 7,
                self.reset_facebook_login, 0, 0)

        self.show_all()

    def reset_facebook_login(self, button):
        '''Reset facebook integration settings'''
        self.session.config.avatar_url = None
        self.session.config.facebook_token = None

class PrivacySettings(gtk.VBox):
    ''' A panel to manage contacts for MSN '''

    def __init__(self, session):
        ''' constructor '''
        gtk.VBox.__init__(self)
        self.config = session.config
        self.session = session

        # box with help message
        if hasattr(gtk, "InfoBar"):
            eventBox = gtk.InfoBar()
            eventBox.set_message_type(gtk.MESSAGE_INFO)
            box = eventBox.get_content_area ()
        else:
            eventBox = gtk.EventBox()
            eventBox.modify_bg(gtk.STATE_NORMAL, gtk.gdk.Color('#EDDE5C'))
            # icon
            box = gtk.HBox()
            eventBox.add(box)
        self.pack_start(eventBox, False, False)

        # icon
        image = gtk.image_new_from_stock(gtk.STOCK_DIALOG_INFO,
                                         gtk.ICON_SIZE_LARGE_TOOLBAR)
        box.pack_start(image)

        # tooltip labels
        labels_box = gtk.VBox()
        markup = '<span foreground="black"> %s </span>'
        firstLabel = gtk.Label()
        text = _('Red contacts are not in your contact list.')
        firstLabel.set_markup(markup % text)
        secondLabel = gtk.Label()
        text = _('Yellow contacts don\'t have you in their contact list.')
        secondLabel.set_markup(markup % text)
        l_warning = gtk.Label()
        text = _("<b>WARNING: The information provided below "
                 "may be inaccurate.</b>")

        l_warning.set_markup(markup % text)

        labels_box.pack_start(firstLabel)
        labels_box.pack_start(secondLabel)
        labels_box.pack_start(l_warning)
        box.pack_start(labels_box)

        hbox = gtk.HBox()
        self.add(hbox)

        # allow list
        scroll1 = gtk.ScrolledWindow()
        scroll1.set_policy(gtk.POLICY_NEVER, gtk.POLICY_AUTOMATIC)
        scroll1.set_shadow_type(gtk.SHADOW_OUT)
        hbox.add(scroll1)

        self.allow_model = gtk.ListStore(str)
        self.allow_model.set_sort_func(0, self._treesort_compare)
        self.allow_view = gtk.TreeView(self.allow_model)
        self.allow_view.connect("key-press-event", self._on_key_press)
        self.allow_view.connect('button-press-event',
                                self._on_right_click, self.allow_model)
        self.allow_view.set_border_width(1)
        scroll1.add(self.allow_view)

        render1 = gtk.CellRendererText()
        col1 = gtk.TreeViewColumn(_('Allow list:'), render1, text=0)
        col1.set_sizing(gtk.TREE_VIEW_COLUMN_FIXED)
        col1.set_cell_data_func(render1, self._render_lists)
        self.allow_view.append_column(col1)

        # buttons
        vbox = gtk.VBox()
        button1 = gtk.Button()
        image1 = gtk.image_new_from_stock(gtk.STOCK_GO_BACK,
                                          gtk.ICON_SIZE_BUTTON)
        button1.set_image(image1)
        button1.connect('clicked', self.unblock)
        vbox.pack_start(button1, True, False)

        button2 = gtk.Button()
        image2 = gtk.image_new_from_stock(gtk.STOCK_GO_FORWARD,
                                          gtk.ICON_SIZE_BUTTON)
        button2.set_image(image2)
        button2.connect('clicked', self.block)
        vbox.pack_start(button2, True, False)

        hbox.pack_start(vbox, False)

        # block list
        scroll2 = gtk.ScrolledWindow()
        scroll2.set_policy(gtk.POLICY_NEVER, gtk.POLICY_AUTOMATIC)
        scroll2.set_shadow_type(gtk.SHADOW_OUT)
        hbox.add(scroll2)

        self.block_model = gtk.ListStore(str)
        # 0 as there are only 1 column
        self.block_model.set_sort_func(0, self._treesort_compare)
        self.block_view = gtk.TreeView(self.block_model)
        self.block_view.connect("key-press-event", self._on_key_press)
        self.block_view.connect('button-press-event',
                                self._on_right_click, self.block_model)
        scroll2.add(self.block_view)

        render2 = gtk.CellRendererText()
        col2 = gtk.TreeViewColumn(_('Block list:'), render2, text=0)
        col2.set_sizing(gtk.TREE_VIEW_COLUMN_FIXED)
        col2.set_cell_data_func(render2, self._render_lists)
        self.block_view.append_column(col2)

        # append contacts to the models
        self._update_lists()

        # subscribe to signals
        self.session.signals.contact_add_succeed.subscribe(self._update_lists)
        self.session.signals.contact_remove_succeed.subscribe(self._update_lists)
        self.session.signals.contact_block_succeed.subscribe(self._update_lists)
        self.session.signals.contact_unblock_succeed.subscribe(self._update_lists)
        self.session.signals.contact_added_you.subscribe(self._update_lists)

    def _treesort_compare(self, model, iter1, iter2, data=None):
        data1 = model.get_value(iter1, 0).lower()
        data2 = model.get_value(iter2, 0).lower()
        return cmp(data1, data2)

    def remove_subscriptions(self):
        self.session.signals.contact_add_succeed.unsubscribe(self._update_lists)
        self.session.signals.contact_remove_succeed.unsubscribe(self._update_lists)
        self.session.signals.contact_block_succeed.unsubscribe(self._update_lists)
        self.session.signals.contact_unblock_succeed.unsubscribe(self._update_lists)
        self.session.signals.contact_added_you.unsubscribe(self._update_lists)

    def _update_lists(self, contact=None):
        ''' clears all the values of the models and fill them again '''
        self.allow_model.clear()
        self.block_model.clear()

        for contact in self.session.get_allowed_contacts():
            self.allow_model.append([contact])
        self.allow_model.set_sort_column_id(0, gtk.SORT_ASCENDING)

        for contact in self.session.get_blocked_contacts():
            self.block_model.append([contact])
        self.block_model.set_sort_column_id(0, gtk.SORT_ASCENDING)

    def _on_right_click(self, view, event, model):
        ''' shows a popup menu when a list is clicked '''
        if event.button != 3:
            return

        # deselect the other view
        if view is self.allow_view:
            selection = self.block_view.get_selection()
            selection.unselect_all()
        else:
            selection = self.allow_view.get_selection()
            selection.unselect_all()

        path = view.get_path_at_pos(int(event.x), int(event.y))
        if not path:
            selection = view.get_selection()
            selection.unselect_all()
            return

        iter = model.get_iter(path[0])
        contact = model.get_value(iter, 0)

        menu = gtk.Menu()
        item1 = gtk.MenuItem(_('Add to contacts'))
        item1.connect('activate', lambda x: self.session.add_contact(contact))

        # desactive this item if you already have the contact in your list
        if self.session.is_forward(contact):
            item1.set_sensitive(False)

        if model is self.allow_model:
            item2 = gtk.MenuItem(_('Move to block list'))
            item2.connect('activate', lambda x: self.session.block(contact))
        else:
            item2 = gtk.MenuItem(_('Move to allow list'))
            item2.connect('activate', lambda x: self.session.unblock(contact))

        item3 = gtk.MenuItem(_('Delete'))
        item3.connect('activate', self._delete_confirmation, iter, model)

        # desactive these items if you don't have the contact in your list
        if self.session.is_only_reverse(contact):
            item3.set_sensitive(False)
            # you can't block/unblock the contact either
            item2.set_sensitive(False)

        menu.append(item1)
        menu.append(item2)
        menu.append(item3)
        menu.popup(None, None, None, event.button, event.time)
        menu.show_all()

    def block(self, button):
        ''' blocks the selected contact '''
        iter = self.allow_view.get_selection().get_selected()[1]
        if not iter:
            return

        contact = self.allow_model.get_value(iter, 0)
        self.session.block(contact)

    def unblock(self, button):
        ''' unblocks the selected contact '''
        iter = self.block_view.get_selection().get_selected()[1]
        if not iter:
            return

        contact = self.block_model.get_value(iter, 0)
        self.session.unblock(contact)

    def _render_lists(self, column, render, model, iter, *args):
        ''' changes the cell background according to the contact condition '''
        contact = model.get_value(iter, 0)

        if self.session.is_only_reverse(contact):
            render.set_property('background', '#DC1415') #red
        elif self.session.is_only_forward(contact):
            render.set_property('background', '#E7E711') #yellow
        else:
            render.set_property('background', None)

    def _on_key_press(self, widget, event):
        ''' handles the keyboard events '''
        if widget is self.allow_view and \
            event.keyval in [gtk.keysyms.Right, gtk.keysyms.Return]:

            self.block(None)

        elif widget is self.block_view and \
            event.keyval in [gtk.keysyms.Left, gtk.keysyms.Return]:

            self.unblock(None)

    def _delete_confirmation(self, item, iter, model):
        ''' shows a confirmation dialog before delete the contact '''
        message = _('Are you sure you want to delete %s from your authorized contacts?') % \
                    model.get_value(iter, 0)

        dialog = extension.get_default('dialog')
        dialog.yes_no(message, self._delete_response, iter, model)

    def _delete_response(self, action, iter=None, model=None):
        ''' called when the delete is confirmed '''
        try:
            if action == stock.YES:
                self.session.remove_contact(model.get_value(iter, 0))
        except TypeError:
            pass
