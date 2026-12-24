# -*- coding: utf-8 -*-
'''X (formerly Twitter) preview: under every link to a post on X shows a
card with the text of the post and its author; a click opens it in the web
browser.

The data comes from X's public oEmbed service (publish.twitter.com, no key
or account needed). It does not give images, so the card has none.'''

import logging
import re

from plugin_base import PluginBase
from gui.base import LinkPreview

log = logging.getLogger('x_preview')

OEMBED = 'https://publish.twitter.com/oembed'

POST = re.compile(r'^(?:https?://)?(?:(?:www|mobile)\.)?(?:twitter|x)\.com/'
                  r'(\w{1,15})/status(?:es)?/(\d+)', re.I)
PARAGRAPH = re.compile(r'<p[^>]*>(.*?)</p>', re.I | re.S)
# enlaces que X agrega al final del texto (fotos y enlaces acortados)
TAIL_LINKS = re.compile(r'(\s*(?:pic\.(?:twitter|x)\.com/\S+|'
                        r'https?://t\.co/\S+))+\s*$')
TRAILING = '.,;:!?)]}>"\''


class XProvider(object):
    '''reconoce enlaces a publicaciones de X y pide su texto'''

    name = 'X'

    def match(self, text):
        for word in text.split():
            word = word.strip('([{<"\'').rstrip(TRAILING)
            found = POST.match(word)
            if not found:
                continue
            url = word if '://' in word else 'https://' + word
            preview = LinkPreview.Preview(url, 'X',
                                          key='x:' + found.group(2))
            preview.user = found.group(1)
            return preview
        return None

    def fetch(self, preview):
        user = getattr(preview, 'user', 'i')
        post_id = preview.key.split(':', 1)[1]
        data = LinkPreview.http_get(OEMBED, as_json=True, params={
            'url': 'https://x.com/%s/status/%s' % (user, post_id),
            'omit_script': 'true', 'dnt': 'true', 'lang': 'es'})
        if not data:
            return
        found = PARAGRAPH.search(data.get('html') or '')
        text = LinkPreview.html_text(found.group(1)) if found else ''
        text = TAIL_LINKS.sub('', text)
        preview.title = text
        name = data.get('author_name')
        handle = (data.get('author_url') or '').rstrip('/').rsplit('/', 1)[-1]
        if name and handle:
            preview.author = '%s (@%s)' % (name, handle)
        else:
            preview.author = name or None


class Plugin(PluginBase):
    '''the X preview plugin'''

    def __init__(self):
        PluginBase.__init__(self)
        self.provider = XProvider()

    def start(self, session):
        LinkPreview.register(self.provider)
        return True

    def stop(self):
        LinkPreview.unregister(self.provider)
        return False
