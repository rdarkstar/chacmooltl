import unittest

import os
import sys
import io
import gettext
import tempfile
gettext.install('chacmooltl')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# los archivos de prueba van a una carpeta temporal, no al código
TMP = os.path.join(tempfile.gettempdir(), 'chacmooltl-pruebas')

from e3 import cache

class CacheManagerTestCase(unittest.TestCase):
    def setUp(self):
        self.cache = cache.CacheManager(TMP)

    def test_get_avatar_cache(self):
        # once to create the instance
        avatar_cache = self.cache.get_avatar_cache('some@user.com')
        self.assertEqual(type(avatar_cache), cache.AvatarCache)
        # another to test the retrieval
        avatar_cache_1 = self.cache.get_avatar_cache('some@user.com')
        self.assertTrue(avatar_cache is avatar_cache_1)

    def test_get_emoticon_cache(self):
        # once to create the instance
        emoticon_cache = self.cache.get_emoticon_cache('some@user.com')
        self.assertEqual(type(emoticon_cache), cache.EmoticonCache)
        # once to create the instance
        emoticon_cache_1 = self.cache.get_emoticon_cache('some@user.com')
        self.assertTrue(emoticon_cache is emoticon_cache_1)

if __name__ == '__main__':
    unittest.main()

