'''Language module, allows the user to change the language on demand'''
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
import sys
import gettext
import locale
import glob
import warnings


def _windows_ui_language():
    '''idioma de la interfaz de Windows, por ejemplo es_MX'''
    try:
        import ctypes
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return locale.windows_locale.get(lang_id)
    except Exception:
        return None


def detect_system_language():
    '''idioma del sistema (es_MX, pt_BR, en_US...) o None.
    En Linux sale de LANGUAGE/LC_ALL/LC_MESSAGES/LANG; en Windows esas
    variables no existen y se pregunta el idioma de la interfaz.'''
    for name in ('LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG'):
        value = os.environ.get(name, '').split(':')[0].split('.')[0]
        if value and value not in ('C', 'POSIX'):
            return value
    if sys.platform == 'win32':
        value = _windows_ui_language()
        if value:
            return value
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', DeprecationWarning)
            return locale.getdefaultlocale()[0]
    except Exception:
        return None


class Language(object):
    """
    A class for language management
    """
    NAME = 'Language'
    DESCRIPTION = 'Language management module'
    AUTHOR = 'Lucas F. Ottaviano (lfottaviano)'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'
    # los idiomas que mantiene Chac Mool TL, con su nombre en ese idioma
    LANGUAGES_DICT = {
        'ar': 'العربية',
        'ca': 'Català',
        'de': 'Deutsch',
        'el': 'Ελληνικά',
        'en': 'English',
        'es': 'Español',
        'fa': 'فارسی',
        'fr': 'Français',
        'he': 'עברית',
        'hi': 'हिन्दी',
        'it': 'Italiano',
        'ja': '日本語',
        'ko': '한국어',
        'nl': 'Nederlands',
        'pl': 'Polski',
        'pt_BR': 'Português (Brasil)',
        'ro': 'Română',
        'ru': 'Русский',
        'tr': 'Türkçe',
        'uk': 'Українська',
        'zh_CN': '简体中文',
        'zh_TW': '繁體中文',
    }
    # variantes sin traducción propia: se usa la más cercana
    LANGUAGE_ALIASES = {
        'pt': 'pt_BR',       # Portugal, Angola, Mozambique...
        'zh': 'zh_CN',
        'zh_SG': 'zh_CN',
        'zh_HK': 'zh_TW',    # Hong Kong y Macao: chino tradicional
        'zh_MO': 'zh_TW',
    }

    def __init__(self):
        """ constructor """
        self._languages = None

        self._default_locale = detect_system_language()
        self._lang = self._default_locale
        self._locales_path = 'po/' if os.path.exists('po/') else None

        self._get_languages_list()

    def install_desired_translation(self,  language):
        """
        installs translation of the given @language
        @language, a string with the language code or None
        """
        if not language:
            # «Detección automática»: el idioma del sistema
            language = self._default_locale

        if language:
            #if default_locale is something like es_UY or en_XX, strip the end
            #if it's not in LANGUAGES_DICT
            if language not in self.LANGUAGES_DICT:
                language = self.LANGUAGE_ALIASES.get(language, language)
            if language not in self.LANGUAGES_DICT:
                language = language.split("_")[0]
                language = self.LANGUAGE_ALIASES.get(language, language)

            self._lang = language
            # también para otras bibliotecas que leen LANGUAGE
            os.environ['LANGUAGE'] = language

            # gettext.translation() receives a _list_ of languages, so make it a list.
            language = [language]

        #now it's a nice language in LANGUAGE_DICT or, if not, it's english or
        #some unsupported translation so we fall back to english in those cases
        translation = gettext.translation('chacmooltl',
                                          localedir=self._locales_path,
                                          languages=language,
                                          fallback=True)

        if not isinstance(translation, gettext.GNUTranslations):
            self._lang = 'en'

        translation.install()
        self.apply_layout_direction()

    # idiomas que se escriben de derecha a izquierda
    RTL_LANGUAGES = ('ar', 'fa', 'he')

    def is_rtl(self):
        '''True si el idioma puesto se escribe de derecha a izquierda'''
        return (self._lang or '').split('_')[0] in self.RTL_LANGUAGES

    def apply_layout_direction(self):
        '''las ventanas de derecha a izquierda en árabe, hebreo y persa (si
        la interfaz de Qt ya está cargada; si no, la pone al crearse)'''
        if 'PySide6.QtWidgets' not in sys.modules:
            return
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(Qt.RightToLeft if self.is_rtl()
                                   else Qt.LeftToRight)

    def install_default_translation(self):
        """
        installs a translation relative to system enviroment
        """
        self.install_desired_translation(self._default_locale)

    # Getters
    def get_available_languages(self):
        """ returns a list of available languages """
        return self._get_languages_list()

    def _get_languages_list(self):
        """ fills languages list"""
        if self._languages is None:
            paths = glob.glob(os.path.join(self._locales_path, '*',
                                      'LC_MESSAGES', 'chacmooltl.mo'))

            self._languages = [path.split(os.path.sep)[-3] for path in paths]
            self._languages.append('en')
            self._languages.sort()

        return self._languages


_instance = None
def get_language_manager():
    '''instance Language object, if needed. otherwise, return it'''
    global _instance
    if _instance:
        return _instance
    _instance = Language()
    return _instance
