# -*- coding: utf-8 -*-
'''pruebas de e3/telegram/formatting.py: el formato de los mensajes de
Telegram (entidades con posiciones en UTF-16) en HTML, y de vuelta'''

import gettext
import os
import sys
import unittest

gettext.install('chacmooltl')

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..'))

from e3.telegram import formatting  # noqa: E402


def entity(name, text, part, occurrence=0):
    '''una entidad name que cubre part dentro de text (en UTF-16)'''
    wide = formatting.add_surrogate(text)
    target = formatting.add_surrogate(part)
    start = -1
    for _ in range(occurrence + 1):
        start = wide.index(target, start + 1)
    return formatting._entity_class(name)(start, len(target))


class TelegramFormattingTestCase(unittest.TestCase):

    def test_sin_formato_es_texto_escapado(self):
        self.assertEqual(formatting.to_html('a < b & "c"', []),
                         'a &lt; b &amp; &quot;c&quot;')
        self.assertFalse(formatting.has_style([]))

    def test_negrita_cursiva_juntas(self):
        text = 'hola mundo'
        html = formatting.to_html(text, [
            entity('MessageEntityBold', text, 'hola mundo'),
            entity('MessageEntityItalic', text, 'mundo')])
        self.assertEqual(html, '<b>hola </b><b><i>mundo</i></b>')

    def test_todos_los_formatos(self):
        text = 'n c s t m'
        names = ('MessageEntityBold', 'MessageEntityItalic',
                 'MessageEntityUnderline', 'MessageEntityStrike',
                 'MessageEntityCode')
        html = formatting.to_html(text, [
            entity(name, text, part) for name, part in
            zip(names, ('n', 'c', 's', 't', 'm'))])
        self.assertEqual(html, '<b>n</b> <i>c</i> <u>s</u> <s>t</s> '
                               '<code>m</code>')

    def test_emoji_cuenta_doble_en_utf16(self):
        # el emoji ocupa dos unidades: lo de después debe quedar bien
        text = '\U0001f600 negrita'
        html = formatting.to_html(text, [
            entity('MessageEntityBold', text, 'negrita')])
        self.assertEqual(html, '\U0001f600 <b>negrita</b>')

    def test_spoiler_con_su_identificador(self):
        text = 'el final: muere'
        html = formatting.to_html(text, [
            entity('MessageEntitySpoiler', text, 'muere')], 'chat:7')
        self.assertEqual(html, 'el final: '
                               '<a href="tgspoiler:chat:7:0">muere</a>')

    def test_enlace_dentro_de_spoiler_no_es_enlace(self):
        text = 'mira esto'
        link = entity('MessageEntityTextUrl', text, 'esto')
        link.url = 'https://ejemplo.org'
        html = formatting.to_html(text, [
            entity('MessageEntitySpoiler', text, 'esto'), link], 'x')
        self.assertNotIn('ejemplo.org', html)
        self.assertIn('tgspoiler:x:0', html)

    def test_enlace_con_texto(self):
        text = 'ver aqui'
        link = entity('MessageEntityTextUrl', text, 'aqui')
        link.url = 'https://ejemplo.org/?a=1&b=2'
        self.assertEqual(formatting.to_html(text, [link]),
                         'ver <a href="https://ejemplo.org/?a=1&amp;b=2">'
                         'aqui</a>')

    def test_cita_de_varios_renglones(self):
        text = 'antes\nuno\ndos\ndespues'
        html = formatting.to_html(text, [
            entity('MessageEntityBlockquote', text, 'uno\ndos\n')])
        self.assertEqual(html, 'antes\n<tgquote>uno\ndos</tgquote>despues')

    def test_entidades_fuera_del_texto_no_truenan(self):
        cls = formatting._entity_class('MessageEntityBold')
        self.assertEqual(formatting.to_html('abc', [cls(2, 50), cls(9, 3)]),
                         'ab<b>c</b>')

    def test_ida_y_vuelta_desde_el_cuadro(self):
        # posiciones del cuadro de escribir (caracteres) → UTF-16
        text = 'hola \U0001f642 secreto'
        ranges = [('bold', 0, 4), ('spoiler', 7, 14)]
        entities = formatting.from_ranges(text, ranges)
        self.assertEqual([(type(e).__name__, e.offset, e.length)
                          for e in entities],
                         [('MessageEntityBold', 0, 4),
                          ('MessageEntitySpoiler', 8, 7)])
        html = formatting.to_html(text, entities, 'own1')
        self.assertEqual(html, '<b>hola</b> \U0001f642 '
                               '<a href="tgspoiler:own1:1">secreto</a>')

    def test_mensaje_con_etiqueta_de_foto(self):
        class Msg(object):
            id = 5
            message = 'pie de foto'
            entities = [formatting._entity_class('MessageEntityItalic')(0, 3)]
        html = formatting.message_html(Msg(), '[Foto]\npie de foto', 'c')
        self.assertEqual(html, '[Foto]\n<i>pie</i> de foto')

    def test_mensaje_sin_formato_da_none(self):
        class Msg(object):
            id = 1
            message = 'hola'
            entities = []
        self.assertIsNone(formatting.message_html(Msg(), 'hola', 'c'))


if __name__ == '__main__':
    unittest.main()
