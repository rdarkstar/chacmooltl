# -*- coding: utf-8 -*-
'''TikTok preview: under every TikTok link in a conversation shows a card
with the thumbnail, the description and the author; a click opens it in the
web browser.

The data comes from TikTok's public oEmbed service (no key or account
needed). Short links (vm.tiktok.com, vt.tiktok.com, tiktok.com/t/) are
followed first to find the video.'''

import logging
import re

from plugin_base import PluginBase
from gui.base import LinkPreview

log = logging.getLogger('tiktok_preview')

OEMBED = 'https://www.tiktok.com/oembed'

HOST = r'^(?:https?://)?(?:(?:www|m)\.)?tiktok\.com/'
VIDEO = re.compile(HOST + r'@([\w.-]+)/(?:video|photo)/(\d+)', re.I)
PROFILE = re.compile(HOST + r'@([\w.-]+)/?(?:[?#]\S*)?$', re.I)
SHORT = re.compile(r'^(?:https?://)?(?:(?:vm|vt)\.tiktok\.com/|'
                   r'(?:www\.)?tiktok\.com/t/)([\w-]+)/?', re.I)
TRAILING = '.,;:!?)]}>"\''


def _(text):
    try:
        import builtins
        return builtins._(text)
    except Exception:
        return text


class TikTokProvider(object):
    '''reconoce enlaces de TikTok y pide sus datos'''

    name = 'TikTok'

    def match(self, text):
        for word in text.split():
            word = word.strip('([{<"\'').rstrip(TRAILING)
            url = word if '://' in word else 'https://' + word
            found = VIDEO.match(word)
            if found:
                return LinkPreview.Preview(
                    url, 'TikTok', key='tiktok:' + found.group(2),
                    thumb_size=LinkPreview.Preview.TALL)
            found = SHORT.match(word)
            if found:
                return LinkPreview.Preview(
                    url, 'TikTok', key='tiktok-short:' + found.group(1),
                    thumb_size=LinkPreview.Preview.TALL)
            found = PROFILE.match(word)
            if found:
                return LinkPreview.Preview(
                    url, 'TikTok', key='tiktok-user:' + found.group(1).lower(),
                    thumb_size=LinkPreview.Preview.SQUARE)
        return None

    def fetch(self, preview):
        url = preview.url
        if preview.key.startswith('tiktok-short:'):
            url = LinkPreview.final_url(url)
        url = url.split('?')[0]
        data = LinkPreview.http_get(OEMBED, params={'url': url},
                                    as_json=True)
        if not data:
            return
        preview.title = data.get('title') or ''
        preview.author = data.get('author_name') or None
        if data.get('thumbnail_url'):
            preview.thumbnail = data['thumbnail_url']
        if preview.key.startswith('tiktok-user:') and not preview.title:
            preview.title = preview.author or ''


class Plugin(PluginBase):
    '''the TikTok preview plugin'''

    def __init__(self):
        PluginBase.__init__(self)
        self.provider = TikTokProvider()

    def start(self, session):
        session.config.get_or_set('b_link_preview_thumbnail', True)
        LinkPreview.register(self.provider)
        return True

    def stop(self):
        LinkPreview.unregister(self.provider)
        return False

    def config(self, session):
        LinkPreview.config_dialog(session, _('TikTok preview'))
