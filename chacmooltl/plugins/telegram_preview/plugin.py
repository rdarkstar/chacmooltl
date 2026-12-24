# -*- coding: utf-8 -*-
'''Telegram preview: under every public t.me link (channels, groups, users,
bots, invitations and posts of public channels) shows a card with the
picture, the name and the text; a click opens it in the web browser (or in
Telegram, if it is installed).

The data comes from the Open Graph tags of the public t.me page, the same
ones Telegram uses for its own previews. Private chats show nothing.'''

import logging
import re

from plugin_base import PluginBase
from gui.base import LinkPreview

log = logging.getLogger('telegram_preview')

LINK = re.compile(r'^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|'
                  r'telegram\.dog)/(?:s/)?([A-Za-z0-9_+][A-Za-z0-9_/+-]*)',
                  re.I)
POST = re.compile(r'^[A-Za-z0-9_]+/\d+$')
# páginas de t.me que no son de un chat
SKIP = ('share', 'iv', 'proxy', 'socks', 'setlanguage', 'addtheme',
        'login', 'confirmphone')
# textos genéricos de t.me cuando no hay descripción
GENERIC = ('you can contact', 'you can view and join', 'if you have telegram')
TRAILING = '.,;:!?)]}>"\''


def _(text):
    try:
        import builtins
        return builtins._(text)
    except Exception:
        return text


class TelegramProvider(object):
    '''reconoce enlaces públicos de t.me y lee su página'''

    name = 'Telegram'

    def match(self, text):
        for word in text.split():
            word = word.strip('([{<"\'').rstrip(TRAILING)
            found = LINK.match(word)
            if not found:
                continue
            path = found.group(1).rstrip('/')
            if path.split('/')[0].lower() in SKIP:
                continue
            url = word if '://' in word else 'https://' + word
            preview = LinkPreview.Preview(
                url, 'Telegram', key='telegram:' + path.lower(),
                thumb_size=LinkPreview.Preview.SQUARE)
            preview.path = path
            return preview
        return None

    def fetch(self, preview):
        page = LinkPreview.http_get('https://t.me/' + preview.path)
        if not page:
            return
        meta = LinkPreview.page_meta(page)
        name = meta.get('og:title') or meta.get('twitter:title') or ''
        text = meta.get('og:description') or \
            meta.get('twitter:description') or ''
        if text.lower().startswith(GENERIC):
            text = ''
        if not name or name.lower().startswith('telegram'):
            # el chat no existe o es privado
            return
        if POST.match(preview.path) and text:
            # publicación de un canal: el texto es lo principal
            preview.title, preview.author = text, name
        else:
            preview.title, preview.author = name, text or None
        image = meta.get('og:image') or meta.get('twitter:image')
        if image and 'telegram.org/img/t_logo' not in image:
            preview.thumbnail = image


class Plugin(PluginBase):
    '''the Telegram preview plugin'''

    def __init__(self):
        PluginBase.__init__(self)
        self.provider = TelegramProvider()

    def start(self, session):
        session.config.get_or_set('b_link_preview_thumbnail', True)
        LinkPreview.register(self.provider)
        return True

    def stop(self):
        LinkPreview.unregister(self.provider)
        return False

    def config(self, session):
        LinkPreview.config_dialog(session, _('Telegram preview'))
