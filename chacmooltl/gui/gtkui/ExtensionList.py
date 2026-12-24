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

import os
import shutil
import gtk

import logging
log = logging.getLogger('gtkui.ExtensionList')

from . import utils
import extension
import e3
import gobject

from e3.common.pluginmanager import get_pluginmanager

class ExtensionListView(gtk.TreeView):
    def __init__(self, store, radio=False):
        gtk.TreeView.__init__(self, store)
        self.toggle_renderer = gtk.CellRendererToggle()
        self.toggle_renderer.set_radio(radio)
        self.append_column(gtk.TreeViewColumn(_('Status'),
                           self.toggle_renderer,
                           active=0,
                           activatable=3,
                           visible=4))

        self.append_column(gtk.TreeViewColumn(_('Name'),
                           gtk.CellRendererText(),
                           markup=1))
        self.set_rules_hint(True)

class ExtensionListStore(gtk.ListStore):
    def __init__(self):
        # running, pretty name and description, name
        gtk.ListStore.__init__(self, bool, str, str, bool, bool, str, str)

class ExtensionList(gtk.VBox):
    def __init__(self, session, on_toggled, on_cursor_changed, radio, type_):
        gtk.VBox.__init__(self)

        self.set_border_width(2)

        self.session = session
        self.session.config.get_or_set('l_active_plugins', [])

        self.list_store = ExtensionListStore()
        self.list_view = ExtensionListView(self.list_store, radio)
        self.list_view.toggle_renderer.connect("toggled",
                                               on_toggled,
                                               self.list_store,
                                               type_)

        self.list_view.connect("cursor_changed", on_cursor_changed, type_)
        self.extension_list = []
        self.extension_type = type_

        scroll = gtk.ScrolledWindow()
        scroll.add(self.list_view)
        scroll.set_policy(gtk.POLICY_NEVER, gtk.POLICY_AUTOMATIC)
        scroll.set_shadow_type(gtk.SHADOW_IN)
        scroll.set_border_width(1)

        self.pack_start(scroll)

    def clear_all(self):
        '''clear the liststore'''
        self.list_store.clear()
        self.extension_list = []

    def prettify_name(self, name, description):
        '''return a prettier name for the plugin with its description in a new
        line, using Pango markup.
        '''
        name = name.replace('_', ' ')
        if description:
            pretty_name = '<span><b>%s</b>\n<small>%s</small></span>' % \
                          (name.capitalize(), description)
        else:
            pretty_name = '<span><b>%s</b></span>' % name.capitalize()
        return pretty_name

    def append(self, is_active, label, name, sensitive=True, visible=True, path='', type_='', description=''):
        '''append an item'''
        pretty_name = self.prettify_name(label, description)
        if not sensitive:
            pretty_name = '<span foreground="#696969">%s</span>' % pretty_name
        if name not in self.extension_list:
            self.list_store.append((is_active, pretty_name, name, sensitive, visible, path, type_))
            self.extension_list.append(name)

class ExtensionListTab(gtk.VBox):
    def __init__(self, session, radio=False, use_tabs=False):
        gtk.VBox.__init__(self)

        self.session = session
        self.boxes = []
        self.extension_types = []
        if use_tabs:
            self.lists = gtk.Notebook()
        else:
            self.lists = gtk.HBox()
            self.append_list('plugin', radio)

            self.list_store = self.boxes[0].list_store
            self.list_view = self.boxes[0].list_view
            self.extension_list = self.boxes[0].extension_list
            self.append = self.boxes[0].append
            self.clear_all = self.boxes[0].clear_all

        self.buttonbox = gtk.HButtonBox()
        self.buttonbox.set_layout(gtk.BUTTONBOX_EDGE)
        self.buttonbox.set_border_width(2)

        self.pack_start(self.lists)
        self.pack_start(self.buttonbox, False)

    def _make_list(self, type_, radio):
        '''make a new extension list'''
        extension_list = ExtensionList(
            self.session, self.on_toggled, self.on_cursor_changed, radio, type_)
        self.boxes.append(extension_list)
        self.extension_types.append(type_)
        return extension_list

    def append_list(self, type_, radio=False):
        '''append an ExtensionList vbox'''
        extension_list = self._make_list(type_, radio)
        self.lists.pack_start(extension_list)

    def append_tab(self, name, type_, radio=False):
        '''append an ExtensionList tab'''
        extension_list = self._make_list(type_, radio)
        label = gtk.Label(name)
        self.lists.append_page(extension_list, label)
        return extension_list

    def strip_name(self, name, *args):
        '''called to strip names when needed'''
        return name

    def on_toggled(self, *args):
        '''called when a checkbox is toggled'''
        pass

    def on_cursor_changed(self, *args):
        '''called when a row is selected'''
        pass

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

class InstalledList(ExtensionListTab):
    '''lista de lo que ya está instalado (complementos o temas): los que
    trae el programa y los que el usuario puso en su carpeta de
    configuración; estos últimos se pueden quitar'''
    def __init__(self, session, list_type, init_path,
                 radio=False, use_tabs=False):
        '''constructor'''
        ExtensionListTab.__init__(self, session, radio, use_tabs)

        self.config_dir = e3.common.ConfigDir()
        self.list_types = [list_type]
        self.removable_list = {}

        self.remove_button = gtk.Button(stock=gtk.STOCK_REMOVE)
        self.remove_button.connect('clicked', self.remove)
        self.remove_button.set_property('no-show-all', True)

        self.no_button = gtk.HBox()
        self.no_button2 = gtk.HBox()

        self.buttonbox.pack_start(self.no_button)
        self.buttonbox.pack_start(self.no_button2)
        self.buttonbox.pack_start(self.remove_button, fill=False)

    def on_update(self, widget=None, refresh=False):
        '''called when the page is shown'''
        self.show_update()

    def show_update(self, installed_only=False):
        '''llenan la lista las clases hijas'''
        pass

    def on_cursor_changed(self, list_view, type_, extra_button=None):
        '''called when a row is selected'''
        self.extra_button = extra_button
        if self.extra_button is None:
            self.extra_button = self.no_button

        value = self.get_selected_name(list_view)
        if value is not None:
            if value in self.removable_list.get(type_, {}):
                self.remove_item = (type_, value)
                self.show_remove_button(True)
            else:
                self.show_remove_button(False)

    def show_remove_button(self, value):
        '''show remove buttons when action can be performed'''
        if value:
            self.no_button2.hide()
            self.remove_button.show()
        else:
            self.no_button2.show()
            self.remove_button.hide()

    def get_selected_name(self, list_view):
        '''Gets the current selected name in the list view.'''
        selection = list_view.get_selection()
        if not selection is None:
            model, iter = selection.get_selected()
            if iter is not None:
                name = model.get_value(iter, 2)
                return name
        return None

    def remove(self, widget):
        '''quita un complemento o tema de la carpeta del usuario'''
        path = self.removable_list[self.remove_item[0]][self.remove_item[1]]
        # solo dentro de la carpeta de configuración, nunca los del programa
        if os.path.abspath(path).startswith(
                os.path.abspath(self.config_dir.base_dir) + os.sep):
            try:
                shutil.rmtree(path)
            except OSError as error:
                log.warning('could not remove %s: %s', path, error)
        self.removable_list[self.remove_item[0]].pop(self.remove_item[1])
        self.show_update()

        self.show_remove_button(False)

class ThemeList(InstalledList):
    def __init__(self, session):
        self.config_dir = e3.common.ConfigDir()
        InstalledList.__init__(
            self, session, 'themes',
            self.config_dir.join('themes'), True, True)

        self.themes = {}
        self.theme_configs = {}
        self.callbacks = {}

    def on_toggled(self, widget, path, model, type_):
        '''called when the toggle button in list view is pressed'''
        for row in model:
            if row[0]:
                if model[path][5].startswith(self.config_dir.base_dir):
                    self.removable_list[type_][row[2]] = row[5]
                row[0] = False
        model[path][0] = True
        self.removable_list[type_].pop(model[path][2], None)
        self.callbacks[type_](self.theme_configs[type_], model[path][2])

    def set_theme(self, property_name, value):
        self.set_attr(property_name, value)

    def show_update(self, installed_only=False):
        '''called when the liststore need to be changed'''
        self.removable_list = {}

        for box in self.boxes:
            if box.extension_type not in self.removable_list:
                self.removable_list[box.extension_type] = {}
            box.clear_all()
            box.append(False, _('Installed'),
                       'installed', visible=False)

            current = self.get_attr(self.theme_configs[box.extension_type])
            for path in self.themes[box.extension_type].list():
                label = self.themes[box.extension_type].get_name_from_path(path)
                name = os.path.basename(path)
                is_current = name == current or label == current
                if path.startswith(self.config_dir.base_dir) and not is_current:
                    self.removable_list[box.extension_type][name] = path
                box.append(is_current, label, name, path=path)

    def strip_name(self, name, type_):
        '''return a stripped version of theme name.'''
        name = name.replace('_', ' ')
        name = self.themes[type_].pattern.sub('', name)
        return '%s' % name

    def append_theme_tab(self, name, theme_type, theme, theme_config,
                         callback=None):
        self.themes[theme_type] = theme
        self.theme_configs[theme_type] = theme_config
        if callback:
            self.callbacks[theme_type] = callback
        else:
            self.callbacks[theme_type] = self.set_theme
        box = self.append_tab(name, theme_type, True)
        return box
