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
import re
import datetime
import copy
import hashlib
import shutil
import tempfile
import gtk
import glib
import urllib.request, urllib.parse, urllib.error

from . import stock
from . import utils
import gui
from gui.gtkui import check_gtk3
import extension
import logging
log = logging.getLogger("gtkui.Conversation")
import e3


class Conversation(gtk.VBox, gui.Conversation):
    '''a widget that contains all the components inside'''
    NAME = 'Conversation'
    DESCRIPTION = 'The widget that displays a conversation'
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, cid, update_win, tab_label, members=None):
        '''constructor'''
        gtk.VBox.__init__(self)
        gui.Conversation.__init__(self, session, cid, update_win, members)
        self.set_border_width(2)

        self.typing_timeout = None
        self.tab_label = tab_label

        self._header_visible = session.config.b_show_header
        self._image_visible = session.config.b_show_info
        self._toolbar_visible = session.config.b_show_toolbar

        self.panel = gtk.VPaned()

        self.show_avatar_in_taskbar = self.session.config.get_or_set(
                                                    'b_show_avatar_in_taskbar',
                                                    True)

        Header = extension.get_default('conversation header')
        OutputText = extension.get_default('conversation output')
        InputText = extension.get_default('conversation input')
        ContactInfo = extension.get_default('conversation info')
        ConversationToolbar = extension.get_default(
            'conversation toolbar')
        TransfersBar = extension.get_default('filetransfer pool')
        CallWidget = extension.get_default('call widget')

        BelowConversation = extension.get_default('below conversation')
        if BelowConversation is not None:
            self.below_conversation = BelowConversation(self, session)

        # ¿Es una sala MUC (o un privado desde una sala)? Se le pregunta a
        # la sesión, que sabe a qué salas nos unimos. Los protocolos sin
        # salas (MSN) no tienen is_muc_conversation y quedan en False.
        is_muc = False
        is_muc_conversation = getattr(session, 'is_muc_conversation', None)
        if self.members and is_muc_conversation is not None:
            try:
                is_muc = bool(is_muc_conversation(self.members[0]))
            except Exception:
                is_muc = False
        self._is_muc = is_muc

        # ventana de la sala misma (no un privado): lleva lista de gente
        self._is_muc_room = False
        is_muc_room = getattr(session, 'is_muc_room', None)
        if self._is_muc and self.members and is_muc_room is not None:
            try:
                self._is_muc_room = bool(is_muc_room(self.members[0]))
            except Exception:
                self._is_muc_room = False
        self.occupant_list = None

        # En grupos el header se crea igual, pero sin interacción. No se
        # destruye ningún widget: el resto del código sigue usándolos y
        # tocar un widget ya destruido tumba el programa (segfault).
        self.header = Header(session, members)
        if self.is_group_chat or self._is_muc:
            self.header.set_sensitive(False)

        toolbar_handler = gui.base.ConversationToolbarHandler(self.session,
            gui.theme, self)
        self.toolbar = ConversationToolbar(toolbar_handler, self.session)
        self.toolbar.set_property('can-focus', False)
        outputview_handler = gui.base.OutputViewHandler(self)
        self.output = OutputText(self.session.config, outputview_handler)
        if self.session.conversation_start_locked:
            self.output.lock()

        self.output.set_size_request(-1, 30)
        self.input = InputText(self.session, self._on_send_message,
                               self.cycle_history, self.on_drag_data_received,
                               self._send_typing_notification)
        self.output.set_size_request(-1, 25)
        self.input.set_size_request(-1, 25)

        # El panel de avatares se crea siempre (otras partes del código
        # usan self.info.his_avatar), pero en una sala MUC no se mete en
        # la ventana: así no se ve ni se le puede dar clic derecho.
        self.info = ContactInfo(self.session, self.members)
        if self.is_group_chat or self._is_muc:
            self.info.set_sensitive(False)

        self.transfers_bar = TransfersBar(self.session)
        self.call_widget = CallWidget(self.session)

        frame_input = gtk.Frame()
        frame_input.set_shadow_type(gtk.SHADOW_IN)

        input_box = gtk.VBox()
        input_box.pack_start(self.toolbar, False)
        # campo de texto y, a la derecha, el botón Enviar (opcional)
        input_row = gtk.HBox(spacing=4)
        input_row.pack_start(self.input, True, True)
        self.send_button = gtk.Button(_('Send'))
        self.send_button.set_tooltip_text(_('Send the message'))
        self.send_button.set_property('can-focus', False)
        self.send_button.set_valign(gtk.Align.END)
        self.send_button.set_margin_bottom(2)
        self.send_button.set_margin_end(2)
        self.send_button.set_no_show_all(True)
        self.send_button.connect('clicked', self._on_send_button_clicked)
        input_row.pack_start(self.send_button, False, False)
        input_box.pack_start(input_row, True, True)
        config = self.session.config
        config.get_or_set('b_show_send_button', False)
        config.get_or_set('b_send_with_enter', True)
        config.get_or_set('b_show_typing', True)
        config.subscribe(self._on_send_options_changed, 'b_show_send_button')
        config.subscribe(self._on_send_options_changed, 'b_send_with_enter')
        self._on_send_options_changed()

        frame_input.add(input_box)

        # salas: barra para pedir mensajes más antiguos al servidor
        self.older_bar = None
        if self._is_muc_room and hasattr(self.session, 'muc_load_older'):
            self.keep_transcript = True
            self.older_bar = self._build_older_bar()
            output_box = gtk.VBox()
            output_box.pack_start(self.older_bar, False, False)
            output_box.pack_start(self.output, True, True)
            self.session.signals.muc_older_messages.subscribe(
                self._on_muc_older_messages)
        else:
            output_box = gtk.VBox()
            output_box.pack_start(self.output, True, True)
        # "Fulano está escribiendo...", debajo de los mensajes
        self.typing_bar = self._build_typing_bar()
        output_box.pack_start(self.typing_bar, False, False)
        self.typing_bar_timeout = None
        self.panel.pack1(output_box, True, False)

        # avatares de quienes escriben en la sala (si el visor los muestra)
        self._avatar_dir = None
        self._avatar_files = {}
        self._avatar_serial = 0
        self._room_avatars = bool(
            self._is_muc_room and
            getattr(self.output, 'SHOWS_AVATARS', False) and
            hasattr(self.session, 'muc_request_avatar'))
        if self._room_avatars:
            self.session.signals.muc_occupant_avatar.subscribe(
                self._on_muc_occupant_avatar)
        self.panel.pack2(frame_input, False, False)

        if not check_gtk3():
            self.panel_signal_id = self.panel.connect_after('expose-event',
                    self.update_panel_position)
        else:
            self.panel_signal_id = self.panel.connect_after('draw',
                    self.update_panel_position)
        self.panel.connect('button-release-event', self.on_input_panel_resize)

        self.hbox = gtk.HBox()
        if self._is_muc:
            self.hbox.pack_start(self.panel, True, True)
            if self._is_muc_room:
                from .MucOccupants import MucOccupantList
                self.occupant_list = MucOccupantList(self.session,
                                                     self.members[0])
                self.hbox.pack_start(self.occupant_list, False, False)
        elif self.session.config.get_or_set('b_avatar_on_left', False):
            self.hbox.pack_start(self.info, False)
            self.hbox.pack_start(self.panel, True, True)
        else:
            self.hbox.pack_start(self.panel, True, True)
            self.hbox.pack_start(self.info, False)

        self.pack_start(self.header, False)
        self.pack_start(self.hbox, True, True)
        self.pack_start(self.transfers_bar, False)
        if self.below_conversation is not None:
            self.pack_start(self.below_conversation, False)

        if len(self.members) == 0:
            self.header.information = ('connecting', 'creating conversation')
        else:
            #update adium theme header/footer
            account = self.members[0]
            contact = self.session.contacts.safe_get(account)
            his_picture = contact.picture or \
                utils.path_to_url(os.path.abspath(gui.theme.image_theme.user))
            nick = contact.nick
            display_name = contact.display_name
            self.set_sensitive(not contact.blocked, True)
            my_picture = self.session.contacts.me.picture or \
                utils.path_to_url(os.path.abspath(gui.theme.image_theme.user))
            self.output.clear(account, nick, display_name,
                              my_picture, his_picture)

        self._load_style()
        self.subscribe_signals()
        self.tab_index = -1  # used to select an existing conversation

    @staticmethod
    def _luminance(color):
        '''brillo aproximado de un color e3, de 0 (negro) a 1 (blanco).
        Algunos diálogos guardan los componentes en 16 bits (0-65535).'''
        parts = [color.red, color.green, color.blue]
        if max(parts) > 255:
            parts = [p / 257.0 for p in parts]
        red, green, blue = parts
        return (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0

    def _theme_text_color(self):
        '''color de texto del tema GTK actual (como color e3), o None si
        no se puede leer'''
        try:
            from gi.repository import Gtk
            rgba = self.output.get_style_context().get_color(
                Gtk.StateFlags.NORMAL)
            return e3.base.Color(int(round(rgba.red * 255)),
                                 int(round(rgba.green * 255)),
                                 int(round(rgba.blue * 255)))
        except Exception:
            return None

    def readable_received_color(self, color):
        '''Si el color de un mensaje recibido casi no se distingue del
        fondo (negro en un tema oscuro, blanco o muy claro en un tema
        claro), se usa el color de texto del tema. Un color que sí se lee
        (verde, azul, rojo...) se respeta.'''
        if getattr(self.output, 'OWN_COLORS', False):
            # el tema (Adium) pone su propio fondo
            return color
        theme = self._theme_text_color()
        if theme is None:
            return color
        if color is None:
            return theme
        try:
            brightness = self._luminance(color)
        except Exception:
            return color
        dark_theme = self._luminance(theme) > 0.5  # texto claro = fondo oscuro
        if dark_theme and brightness < 0.35:
            return theme
        if not dark_theme and brightness > 0.75:
            return theme
        return color

    def on_conversation_info_extension_changed(self, new_extension):
        if type(self.info) != new_extension:
            if self.info.get_parent() is not None:
                self.hbox.remove(self.info)
            self.info = None

            if new_extension:
                self.info = new_extension(self.session, self.members)
                if self.is_group_chat or self._is_muc:
                    self.info.set_sensitive(False)
                if self._is_muc:
                    # en salas MUC el panel no se mete en la ventana
                    return
                if self.session.config.get_or_set('b_avatar_on_left', False):
                    self.hbox.pack_start(self.info, False)
                else:
                    self.hbox.pack_end(self.info, False)

            if self.info is not None and self.session.config.b_show_info:
                self.info.show()

    def on_below_conversation_changed(self, newvalue):
        if type(self.below_conversation) != newvalue:
            #replace the below conversation
            if not self.below_conversation is None:
                self.remove(self.below_conversation)
                self.below_conversation = None

            if newvalue:
                self.below_conversation = newvalue(self, self.session)
                self.pack_end(self.below_conversation, False)
                self.below_conversation.show()

    def check_visible(self):
        return self.get_visible()

    def steal_emoticon(self, path_uri):
        '''receives the path or the uri for the emoticon to be added'''
        if path_uri.startswith("file://"):
            path_uri = path_uri[7:]
            path_uri = urllib.request.url2pathname(path_uri)
        directory = os.path.dirname(path_uri).lower()
        emcache = self.session.caches.get_emoticon_cache(self.session.account.account)
        dialog = extension.get_default('dialog')

        if directory.endswith(gui.theme.emote_theme.path.lower()):
            dialog.information(_("Can't add, default emoticon"))
        elif directory == emcache.path.lower():
            dialog.information(_("Can't add, own emoticon"))
        else:
            def on_response(response, shortcut):
                if response == stock.ACCEPT:
                    shortcut = dialog.entry.get_text()
                    if shortcut not in emcache.list():
                        self.emcache.insert((shortcut, path_uri))
                    # TODO: check if the file's hash is not already on the cache
                    else:
                        dialog.information(_("Shortcut already in use"))

            matches = re.search(r'<img src="' + path_uri + \
                r'" alt="(?P<alt>\S*)" name="(?P<name>\w*)"',
                self.output.view.text)
            groupdict = {'alt': ''} if not matches else matches.groupdict()
            dialog = dialog.entry_window(
                        _("Type emoticon's shortcut: "), groupdict['alt'],
                        on_response, _("Choose custom emoticon's shortcut"))
            dialog.entry.set_max_length(7)
            dialog.show()

    def _on_icon_size_change(self, value):
        '''callback called when config.b_toolbar_small changes'''
        self.toolbar.draw()

    def _on_show_toolbar_changed(self, value):
        '''callback called when config.b_show_toolbar changes'''
        self.toolbar.set_visible(value)

    def _on_show_header_changed(self, value):
        '''callback called when config.b_show_header changes'''
        self.header.set_visible(value)

    def _on_show_info_changed(self, value):
        '''callback called when config.b_show_info changes'''
        if not self._is_muc:
            self.info.set_visible(value)
        self.toolbar.update_toggle_avatar_icon(value)

    def _on_show_avatar_onleft(self, value):
        '''callback called when config.b_avatar_on_left changes'''
        if self._is_muc:
            return
        self.hbox.reorder_child(self.panel, value)
        self.hbox.reorder_child(self.info, not value)

    # ------------------------------------------------------------------
    # mensajes más antiguos de la sala

    def _build_older_bar(self):
        '''botón "Cargar mensajes anteriores" y una etiqueta de estado'''
        bar = gtk.HBox(spacing=6)
        self.older_button = gtk.Button(_('Load older messages'))
        self.older_button.set_relief(gtk.RELIEF_NONE)
        self.older_button.set_property('can-focus', False)
        self.older_button.connect('clicked', self._on_load_older_clicked)
        self.older_label = gtk.Label('')
        self.older_label.set_alignment(0.0, 0.5)
        bar.pack_start(self.older_button, False, False)
        bar.pack_start(self.older_label, True, True)
        bar.show_all()
        return bar

    def _on_load_older_clicked(self, button):
        self.older_button.set_sensitive(False)
        self.older_label.set_text(_('Loading...'))
        self.session.muc_load_older(self.members[0],
                                    self.transcript_oldest_time())

    @staticmethod
    def _older_key(body, stamp):
        if stamp is not None:
            stamp = stamp.replace(microsecond=0)
        return (body, stamp)

    # ------------------------------------------------------------------
    # historial local: al abrir una conversación con alguien, mostrar los
    # últimos mensajes guardados en este equipo (para protocolos que no
    # guardan las conversaciones en el servidor, como Escargot)

    def load_local_history(self, limit):
        '''pide al historial local los últimos limit mensajes con el
        contacto; se ponen arriba de lo que ya se esté mostrando'''
        logger = getattr(self.session, 'logger', None)
        if logger is None or not self.members or limit <= 0:
            return
        account = self.members[0]
        me = self.session.contacts.me.account

        def ready(rows):
            # llega desde el hilo del historial
            glib.idle_add(self._show_local_history, account, me, rows or [])

        logger.get_chats(me, account, int(limit), ready)

    def _show_local_history(self, account, me, rows):
        if not self.members or self.members[0] != account:
            return False

        # lo que ya está en la ventana (p. ej. el mensaje que la abrió, que
        # también quedó guardado) no se repite
        shown = [(message.body, message.timestamp)
                 for _kind, message, _c, _ce, _cp in self._transcript]

        def already_shown(body, stamp):
            for other_body, other_stamp in shown:
                if other_body == body and other_stamp is not None and \
                        abs((other_stamp - stamp).total_seconds()) <= 5:
                    return True
            return False

        entries = []
        for _status, stamp, body, _nick, sender in rows:
            if not body:
                continue
            when = datetime.datetime.utcfromtimestamp(stamp)
            if already_shown(body, when):
                continue
            message = e3.Message(e3.Message.TYPE_MESSAGE, body, sender,
                                 timestamp=when)
            message.history = True
            message.style.size = self.session.config.i_font_size
            if sender == me:
                entries.append(('out', message, None, None, None))
            else:
                message.style.color = \
                    self.readable_received_color(message.style.color)
                contact = self.session.contacts.safe_get(sender)
                cepath = self.caches.get_emoticon_cache(sender).path
                entries.append(('in', message, contact, None, cepath))

        if entries:
            self.prepend_messages(entries)
            if hasattr(self.output, 'scroll_to_end'):
                glib.timeout_add(150, self._scroll_output_to_end)
        return False

    def _scroll_output_to_end(self):
        try:
            self.output.scroll_to_end()
        except Exception:
            pass
        return False

    def _on_muc_older_messages(self, room, result):
        '''llegaron mensajes del archivo de la sala (del más viejo al
        más nuevo)'''
        if self.older_bar is None or \
           str(room).lower() != str(self.members[0]).lower():
            return

        shown = set(self._older_key(body, stamp)
                    for body, stamp in ((key[1], key[2])
                                        for key in self.transcript_keys()))
        entries = []
        for item in result.get('messages', []):
            key = self._older_key(item['body'], item['stamp'])
            if key in shown:
                continue
            shown.add(key)
            message = e3.Message(e3.Message.TYPE_MESSAGE, item['body'],
                                 item['nick'], timestamp=item['stamp'])
            message.history = True
            message.style.size = self.session.config.i_font_size
            if item['own']:
                entries.append(('out', message, None, None, None))
            else:
                message.style.color = \
                    self.readable_received_color(message.style.color)
                contact = self.session.contacts.safe_get(item['nick'])
                if self._room_avatars:
                    contact = copy.copy(contact)
                    contact.picture = self._avatar_file(item['nick'])
                cepath = self.caches.get_emoticon_cache(item['nick']).path
                entries.append(('in', message, contact, None, cepath))

        if entries:
            self.prepend_messages(entries)
            if hasattr(self.output, 'scroll_to_boundary'):
                # visor de texto: volver a lo que se estaba leyendo
                glib.timeout_add(150, self.output.scroll_to_boundary)

        error = result.get('error', '')
        if error == 'no-archive':
            self.older_label.set_text(
                _('This room does not keep messages on the server'))
            self.older_button.hide()
        elif error:
            self.older_label.set_text(
                _('Could not load older messages: %s') % error)
            self.older_button.set_sensitive(True)
        elif result.get('complete'):
            self.older_label.set_text(_('There are no older messages'))
            self.older_button.set_sensitive(False)
        else:
            if entries:
                self.older_label.set_text(
                    _('%d older messages loaded; scroll up to read them') %
                    len(entries))
            else:
                self.older_label.set_text('')
            self.older_button.set_sensitive(True)

    # ------------------------------------------------------------------
    # avatares de los participantes de la sala

    def input_message(self, message, contact, cedict, cepath):
        # llegó su mensaje: ya no está escribiendo
        self._hide_typing()
        if self._room_avatars and message.account:
            contact = copy.copy(contact)
            contact.picture = self._avatar_file(message.account)
        gui.Conversation.input_message(self, message, contact,
                                            cedict, cepath)

    def _avatar_file(self, nick):
        '''archivo que muestra la foto de nick en esta ventana: empieza
        con el avatar genérico y se reemplaza cuando llega la foto'''
        path = self._avatar_files.get(nick)
        if path is not None:
            return path
        if self._avatar_dir is None:
            self._avatar_dir = tempfile.mkdtemp(prefix='chacmool-muc-')
        name = hashlib.sha1(nick.encode('utf-8')).hexdigest()
        path = os.path.join(self._avatar_dir, name)
        try:
            shutil.copyfile(os.path.abspath(gui.theme.image_theme.user),
                            path)
        except (OSError, IOError) as ex:
            log.debug('could not create avatar file: %s', ex)
            return None
        self._avatar_files[nick] = path
        self.session.muc_request_avatar(self.members[0], nick)
        return path

    def _on_muc_occupant_avatar(self, room, nick, source):
        if str(room).lower() != str(self.members[0]).lower():
            return
        old_path = self._avatar_files.get(nick)
        if old_path is None:
            return
        # cada foto va en un archivo con nombre nuevo: WebKit guarda en
        # memoria las imágenes por su dirección, y si se reutilizara el
        # nombre, al insertar mensajes volvería a salir el avatar genérico
        self._avatar_serial += 1
        name = '%s-%d' % (hashlib.sha1(nick.encode('utf-8')).hexdigest(),
                          self._avatar_serial)
        path = os.path.join(self._avatar_dir, name)
        try:
            shutil.copyfile(source, path)
        except (OSError, IOError) as ex:
            log.debug('could not update avatar of %s: %s', nick, ex)
            return
        self._avatar_files[nick] = path
        self.output.refresh_image(old_path, path)

    def _scroll_output_to_start(self):
        self.output.scroll_to_start()
        return False

    def on_close(self):
        '''called when the conversation is closed'''
        if self._room_avatars:
            self.session.signals.muc_occupant_avatar.unsubscribe(
                self._on_muc_occupant_avatar)
        if self._avatar_dir is not None:
            shutil.rmtree(self._avatar_dir, ignore_errors=True)
        if self.older_bar is not None:
            self.session.signals.muc_older_messages.unsubscribe(
                self._on_muc_older_messages)
        if self.occupant_list is not None:
            self.occupant_list.unsubscribe()
        if self.typing_bar_timeout is not None:
            glib.source_remove(self.typing_bar_timeout)
            self.typing_bar_timeout = None
        self.session.config.unsubscribe(self._on_send_options_changed,
                                        'b_show_send_button')
        self.session.config.unsubscribe(self._on_send_options_changed,
                                        'b_send_with_enter')
        self.unsubscribe_signals()
        self.destroy()
        self.info.destroy()
        self.header.destroy()

    def show(self):
        '''override the show method'''
        gtk.VBox.show(self)

        if self.session.config.b_show_header:
            self.header.show_all()

        if not self._is_muc:
            self.info.show_all()
            if not self.session.config.b_show_info:
                self.info.hide()

        self.hbox.show()
        self.panel.show_all()
        if self.occupant_list is not None:
            self.occupant_list.show_all()

        if not self.session.config.b_show_toolbar:
            self.toolbar.hide()

    def input_grab_focus(self):
        '''
        sets the focus on the input widget
        '''
        self.input.grab_focus()

    def update_panel_position(self, *args):
        """update the panel position to be on the 80% of the height
        """
        height = self.panel.get_allocation().height
        if height > 0:
            pos = self.session.config.get_or_set("i_input_panel_position",
                    int(height*0.8))
            self.panel.set_position(pos)
            self.panel.disconnect(self.panel_signal_id)
            del self.panel_signal_id

    def on_input_panel_resize(self, *args):
        pos = self.panel.get_position()
        self.session.config.i_input_panel_position = pos

    def show_tab_menu(self):
        '''callback called when the user press a button over a widget
        chek if it's the right button and display the menu'''
        pass

    def update_tab(self):
        '''update the values of the tab'''
        self.typing_timeout = None

        self.tab_label.set_image(self.icon)
        self.tab_label.set_text(self.text)

        if (self.show_avatar_in_taskbar and self.info is not None and
                not self._is_muc):
            self.update_window(self.text, self.info.his_avatar.filename,
                               self.tab_index)
        else:
            self.update_window(self.text, self.icon, self.tab_index)

    def set_sensitive(self, is_sensitive, force_sensitive_block_button=False):
        """
        used to make the conversation insensitive while the conversation
        is still open while the user is disconnected and to set it back to
        sensitive when the user is reconnected.
        """
        self.input.set_sensitive(is_sensitive)
        self.info.set_sensitive(is_sensitive or force_sensitive_block_button)
        self.toolbar.set_sensitive(is_sensitive, force_sensitive_block_button)

        # redraws block button to its corresponding icon and tooltip
        contact_unblocked = not force_sensitive_block_button or is_sensitive
        self.toolbar.redraw_ublock_button(contact_unblocked)

    def set_image_visible(self, is_visible):
        """
        set the visibility of the widget that displays the images of the members

        is_visible -- boolean that says if the widget should be shown or hidden
        """
        if not self._is_muc:
            self.info.set_visible(is_visible)

    def set_header_visible(self, is_visible):
        '''
        hide or show the widget according to is_visible

        is_visible -- boolean that says if the widget should be shown or hidden
        '''
        self.header.set_visible(is_visible)

    def set_toolbar_visible(self, is_visible):
        '''
        hide or show the widget according to is_visible

        is_visible -- boolean that says if the widget should be shown or hidden
        '''
        self.toolbar.set_visible(is_visible)

    def get_preview(self, completepath):
        return utils.makePreview(completepath)

    def on_user_typing(self, account):
        """
        inform that the other user has started typing
        """
        if account in self.members:
            self.tab_label.set_image(gui.theme.image_theme.typing)
            if self.typing_timeout is not None:
                glib.source_remove(self.typing_timeout)
            self.typing_timeout = glib.timeout_add_seconds(3, self.update_tab)
            self._show_typing(account)

    # ------------------------------------------------------------------
    # botón Enviar

    def _on_send_button_clicked(self, button):
        self.input.send()
        self.input.grab_focus()

    def _on_send_options_changed(self, *args):
        '''muestra u oculta el botón Enviar y decide qué hace Enter'''
        config = self.session.config
        show = bool(config.b_show_send_button)
        self.send_button.set_visible(show)
        # sin botón, Enter siempre envía (si no, no habría cómo enviar)
        enter_sends = not show or config.b_send_with_enter is not False
        if hasattr(self.input, 'set_enter_sends'):
            self.input.set_enter_sends(enter_sends)

    # ------------------------------------------------------------------
    # "está escribiendo"

    def _build_typing_bar(self):
        box = gtk.HBox(spacing=4)
        image = gtk.Image()
        try:
            image.set_from_pixbuf(utils.safe_gtk_pixbuf_load(
                gui.theme.image_theme.typing, (16, 16)))
        except Exception:
            pass
        self.typing_label = gtk.Label()
        self.typing_label.set_alignment(0.0, 0.5)
        self.typing_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        box.pack_start(image, False, False)
        box.pack_start(self.typing_label, True, True)
        box.set_border_width(2)
        box.show_all()
        box.set_no_show_all(True)
        box.hide()
        return box

    def _show_typing(self, account):
        if not self.session.config.get_or_set('b_show_typing', True):
            return
        contact = self.session.contacts.get(account)
        name = account
        if contact is not None:
            name = contact.alias or contact.display_name or account
        try:
            from gui.base import Plus
            name = Plus.msnplus_strip(name)
        except Exception:
            pass
        self.typing_label.set_markup('<i><small>%s</small></i>' %
            glib.markup_escape_text(_('%s is typing...') % name))
        self.typing_bar.show()
        if self.typing_bar_timeout is not None:
            glib.source_remove(self.typing_bar_timeout)
        # si no vuelve a avisar en unos segundos, dejó de escribir
        self.typing_bar_timeout = glib.timeout_add_seconds(
            6, self._hide_typing)

    def _hide_typing(self):
        if self.typing_bar_timeout is not None:
            glib.source_remove(self.typing_bar_timeout)
            self.typing_bar_timeout = None
        self.typing_bar.hide()
        return False

    def on_emote(self, emote):
        '''called when an emoticon is selected'''
        self.input.append(glib.markup_escape_text(emote))
        self.input_grab_focus()

    def on_gif_button(self):
        '''abre el buscador de GIF; el elegido se manda como enlace'''
        from e3.common import gifsearch
        from .GifPicker import GifPicker
        provider = gifsearch.get_provider(self.session.config)
        if provider is None:
            extension.get_default('dialog').error(
                _('GIF search is disabled or has no API key. You can set '
                  'it up in Preferences, General.'))
            return
        picker = getattr(self, '_gif_picker', None)
        if picker is not None and not picker._closed:
            picker.present()
            return
        self._gif_picker = GifPicker(provider, self._on_gif_chosen,
                                     self.get_toplevel())

    def _on_gif_chosen(self, item):
        self._gif_picker = None
        self._on_send_message(item.url)
        self.input_grab_focus()

    def on_filetransfer_invitation(self, transfer, cid):
        ''' called when a new file transfer is issued '''
        if transfer.contact.account == self.members[0]:
            self.transfers_bar.add(transfer)

    def on_filetransfer_accepted(self, transfer):
        ''' called when the file transfer is accepted '''
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.accepted(transfer)

        if transfer.contact.account == self.members[0]:
            contact = self._member_to_contact(self.members[0])
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
            _('File transfer accepted by %s') % (contact.display_name), \
            transfer.contact.account)
            msg = gui.Message.from_information(contact, message)
            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    def on_filetransfer_progress(self, transfer):
        ''' called every chunk received '''
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.update(transfer)

    def on_filetransfer_rejected(self, transfer):
        ''' called when a file transfer is rejected '''
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.canceled(transfer)

        if transfer.contact.account == self.members[0]:
            contact = self._member_to_contact(self.members[0])
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
            _('File transfer rejected by %s') % (contact.display_name), \
            transfer.contact.account)
            msg = gui.Message.from_information(contact, message)
            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    def on_filetransfer_canceled(self, transfer):
        ''' called when a file transfer is canceled '''
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.canceled(transfer)

        if transfer.contact.account == self.members[0]:
            contact = self._member_to_contact(self.members[0])
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
            _('File transfer canceled by %s') % (contact.display_name), \
            transfer.contact.account)
            msg = gui.Message.from_information(contact, message)
            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    def on_filetransfer_completed(self, transfer):
        ''' called when a file transfer is completed '''
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.finished(transfer)

        if transfer.contact.account == self.members[0]:
            contact = self._member_to_contact(self.members[0])
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
            _('File transfer completed!'), transfer.contact.account)
            msg = gui.Message.from_information(contact, message)
            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    def on_call_invitation(self, call, cid, westart=False):
        '''called when a new call is issued both from us or other party'''
        if cid == self.cid:
            self.call_widget.add_call(call, westart)
            self.call_widget.show_all_widgets()
            self.call_widget.set_xids()

    def on_video_call(self):
        '''called when the user is requesting a video-only call'''
        account = self.members[0]
        self.call_widget.show_all()
        x_other, x_self = self.call_widget.get_xids()
        self.session.call_invite(self.cid, account, 0,
                                 x_other, x_self) # 0 = Video only

    def on_voice_call(self):
        '''called when the user is requesting an audio-only call'''
        account = self.members[0]
        self.call_widget.show_all()
        x_other, x_self = self.call_widget.get_xids()
        self.session.call_invite(self.cid, account, 1,
                                 x_other, x_self) # 1 = Audio only

    def on_av_call(self):
        '''called when the user is requesting an audio-video call'''
        account = self.members[0]
        self.call_widget.show_all()
        x_other, x_self = self.call_widget.get_xids()
        self.session.call_invite(self.cid, account, 2,
                                 x_other, x_self) # 2 = Audio/Video

    def on_drag_data_received(self, widget, context,
                              posx, posy, selection,
                              info, timestamp):
        '''called when a file is received by text input widget'''

        if hasattr(selection, 'data'):
            data = selection.data
        else:
            data = selection.get_data()

        # skip group from contact list, it is None now
        if data is None:
            return

        # user invitation
        if selection.get_target() == 'emesene-invite':
            inviter = self.session.contacts.safe_get(self.members[0])
            invitee = self.session.contacts.get(data.strip())
            if invitee and not invitee.blocked and \
               not inviter.blocked:
                self.on_invite(invitee.account)
                return

        # file transfer
        uri = data.strip()
        uri_splitted = uri.split()
        for uri in uri_splitted:
            path = self.__get_file_path_from_dnd_dropped_uri(uri)
            if os.path.isfile(path):
                filename = os.path.basename(path)
                self.on_filetransfer_invite(filename, path)

    def __get_file_path_from_dnd_dropped_uri(self, uri):
        '''Parses an URI received from dnd and return the real path'''

        if os.name != 'nt':
            path = urllib.request.url2pathname(uri) # escape special chars
        else:
            path = urllib.parse.unquote(uri) # escape special chars
        path = path.strip('\r\n\x00') # remove \r\n and NULL

        # get the path to file
        if re.match('^file:///[a-zA-Z]:/', path): # windows
            path = path[8:] # 8 is len('file:///')
        elif path.startswith('file://'): # nautilus, rox
            path = path[7:] # 7 is len('file://')
        elif path.startswith('file:'): # xffm
            path = path[5:] # 5 is len('file:')
        return path