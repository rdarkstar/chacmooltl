# -*- coding: utf-8 -*-
'''Show what you are listening to (♫ Artist - Song), like the classic
messengers did.

XMPP gets it as a User Tune (XEP-0118), which Gajim and other clients show.
Your personal message comes back when the music stops.'''

import logging
import threading

from gi.repository import GLib

from plugin_base import PluginBase

from . import players

log = logging.getLogger('nowplaying')

POLL_SECONDS = 3
# vueltas sin música antes de quitar la canción (entre una canción y otra
# algunos reproductores se quedan un momento sin datos)
MISSES_BEFORE_CLEAR = 2


def _(text):
    try:
        import builtins
        return builtins._(text)
    except Exception:
        return text


class Plugin(PluginBase):
    '''the now playing plugin'''

    def __init__(self):
        PluginBase.__init__(self)
        self.session = None
        self.source = None
        self.shown = None        # (artist, title) que estamos mostrando
        self.misses = 0
        self.last_tracks = []
        self._stop = threading.Event()
        self._thread = None

    # ------------------------------------------------------------------
    def start(self, session):
        self.session = session
        session.config.get_or_set('s_nowplaying_player', '')
        self.shown = None
        self.misses = 0
        self.source = players.make_source()
        if self.source is None:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop,
                                        name='nowplaying', daemon=True)
        self._thread.start()
        log.info('now playing: watching players')

    def stop(self):
        self._stop.set()
        if self.source is not None:
            self.source.close()
            self.source = None
        if self.shown is not None and self.session is not None:
            try:
                self.session.set_media(None)
            except Exception:
                pass
        self.shown = None

    # ------------------------------------------------------------------
    def _loop(self):
        stop = self._stop
        source = self.source
        while not stop.is_set():
            try:
                tracks = source.tracks()
            except Exception as ex:
                log.debug('could not read players: %s', ex)
                tracks = []
            if stop.is_set():
                break
            GLib.idle_add(self._update, tracks, stop)
            stop.wait(POLL_SECONDS)

    def _update(self, tracks, stop):
        if stop.is_set() or self.session is None:
            return False
        self.last_tracks = tracks
        wanted = self.session.config.get_or_set('s_nowplaying_player', '')
        track = players.choose(tracks, wanted)
        media = track.media() if track else None

        if media is None:
            self.misses += 1
            if self.shown is not None and self.misses >= MISSES_BEFORE_CLEAR:
                log.info('now playing: nothing')
                self.shown = None
                self.session.set_media(None)
            return False

        self.misses = 0
        if media != self.shown:
            log.info('now playing (%s): %s - %s', track.player, *media)
            self.shown = media
            self.session.set_media(media)
        return False

    # ------------------------------------------------------------------
    def config(self, session):
        '''choose which player to follow'''
        config = session.config
        current = config.get_or_set('s_nowplaying_player', '')
        auto = _('Automatic (whatever is playing)')

        players_found = []
        for track in self.last_tracks:
            if track.player not in players_found:
                players_found.append(track.player)
        lines = []
        for track in self.last_tracks:
            what = ' - '.join(p for p in (track.artist, track.title) if p)
            line = '%s (%s)%s' % (track.name, track.player,
                                  ': ' + what if what else '')
            if track.playing:
                line = '▶ ' + line
            else:
                line = '     ' + line + ' ' + _('(paused)')
            lines.append(line)
        if lines:
            hint_text = _('Players found now:') + '\n' + '\n'.join(lines)
        else:
            hint_text = _('No player found right now. Open your player '
                          'and play something, or type its name.')

        def save(value):
            if value == auto:
                value = ''
            config.s_nowplaying_player = value.lower()
            self.misses = MISSES_BEFORE_CLEAR  # aplicar en la próxima vuelta

        import toolkit
        if toolkit.is_qt():
            import extension
            extension.get_default('dialog').option_text_choice(
                _('What I\'m listening to'), _('Player to watch:'),
                [auto] + players_found, current or auto, hint_text, save)
            return

        from gi.repository import Gtk

        dialog = Gtk.Dialog(title=_('What I\'m listening to'))
        dialog.add_button(_('Cancel'), Gtk.ResponseType.CANCEL)
        dialog.add_button(_('Save'), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_resizable(False)

        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)

        label = Gtk.Label(label=_('Player to watch:'))
        label.set_xalign(0)
        box.pack_start(label, False, False, 0)

        combo = Gtk.ComboBoxText.new_with_entry()
        for name in [auto] + players_found:
            combo.append_text(name)
        entry = combo.get_child()
        entry.set_activates_default(True)
        entry.set_text(current or auto)
        box.pack_start(combo, False, False, 0)

        hint = Gtk.Label()
        hint.set_xalign(0)
        hint.set_line_wrap(True)
        hint.set_max_width_chars(48)
        hint.set_text(hint_text)
        box.pack_start(hint, False, False, 0)

        dialog.show_all()
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            save(entry.get_text().strip())
        dialog.destroy()
