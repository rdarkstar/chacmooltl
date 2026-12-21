# -*- coding: utf-8 -*-
'''YouTube preview: under every YouTube link in a conversation shows a card
with the thumbnail, the title and the channel; a click opens the video in
the web browser. Works the same on Linux and Windows.

The title and the channel come from YouTube's public oEmbed service (no key
or account needed); the thumbnail from i.ytimg.com.'''

import logging
import re

from plugin_base import PluginBase
from gui.base import LinkPreview

log = logging.getLogger('youtube_preview')

OEMBED = 'https://www.youtube.com/oembed'
THUMBNAIL = 'https://i.ytimg.com/vi/%s/mqdefault.jpg'
TIMEOUT = 10

# watch?v=ID, youtu.be/ID, shorts/ID, live/ID, embed/ID; www., m. y music.
VIDEO = re.compile(
    r'^(?:https?://)?(?:(?:www|m|music)\.)?'
    r'(?:youtube\.com/(?:watch\?(?:\S*?&)?v=|shorts/|live/|embed/|v/)'
    r'|youtu\.be/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])', re.I)
TRAILING = '.,;:!?)]}>"\''


def _(text):
    try:
        import builtins
        return builtins._(text)
    except Exception:
        return text


class YouTubeProvider(object):
    '''reconoce enlaces de YouTube y pide sus datos'''

    name = 'YouTube'

    def match(self, text):
        for word in text.split():
            word = word.strip('([{<"\'').rstrip(TRAILING)
            found = VIDEO.match(word)
            if not found:
                continue
            video_id = found.group(1)
            url = word if '://' in word else 'https://' + word
            return LinkPreview.Preview(url, 'YouTube', THUMBNAIL % video_id,
                                       key='youtube:' + video_id)
        return None

    def fetch(self, preview):
        import requests
        video_id = preview.key.split(':', 1)[1]
        response = requests.get(OEMBED, timeout=TIMEOUT, params={
            'url': 'https://www.youtube.com/watch?v=' + video_id,
            'format': 'json'},
            headers={'User-Agent': 'ChacMool-Messenger'})
        if response.status_code in (401, 403, 404):
            # privado, eliminado o con la inserción desactivada
            log.info('youtube %s: %s', video_id, response.status_code)
            return
        response.raise_for_status()
        data = response.json()
        preview.title = data.get('title') or ''
        preview.author = data.get('author_name') or None


class Plugin(PluginBase):
    '''the YouTube preview plugin'''

    def __init__(self):
        PluginBase.__init__(self)
        self.provider = YouTubeProvider()

    def start(self, session):
        session.config.get_or_set('b_link_preview_thumbnail', True)
        LinkPreview.register(self.provider)
        return True

    def stop(self):
        LinkPreview.unregister(self.provider)
        return False

    def config(self, session):
        '''show or hide the thumbnail'''
        from gi.repository import Gtk
        config = session.config

        dialog = Gtk.Dialog(title=_('YouTube preview'))
        dialog.add_button(_('Cancel'), Gtk.ResponseType.CANCEL)
        dialog.add_button(_('Save'), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_resizable(False)
        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)

        check = Gtk.CheckButton(label=_('Show the video thumbnail'))
        check.set_active(config.get_or_set('b_link_preview_thumbnail', True))
        box.pack_start(check, False, False, 0)

        hint = Gtk.Label(label=_('Without the thumbnail only the title and '
                                 'the channel are shown. It applies to new '
                                 'messages.'))
        hint.set_xalign(0)
        hint.set_line_wrap(True)
        hint.set_max_width_chars(48)
        hint.set_opacity(0.7)
        box.pack_start(hint, False, False, 0)

        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            config.b_link_preview_thumbnail = check.get_active()
        dialog.destroy()
