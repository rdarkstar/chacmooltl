# -*- coding: utf-8 -*-
'''pruebas del historial guardado en el equipo (e3/base/Logger.py): la base
SQLite, los mensajes entre dos cuentas, los cambios de estado y nick, borrar
conversaciones y que todo siga ahí al volver a abrirla.

Se prueba la clase Logger directo (la que usa el hilo LoggerProcess del
programa), cada prueba con su base nueva en una carpeta temporal.'''

import gettext
import os
import shutil
import sys
import tempfile
import time
import unittest

gettext.install('chacmooltl')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..'))

import e3  # noqa: E402
from e3.base import Logger as logger_module  # noqa: E402
from e3.base.Logger import Logger, Account  # noqa: E402

ME = 'ramon@ejemplo.org'
YOU = 'ana@ejemplo.org'
OTHER = 'beto@ejemplo.org'


def account(cid, name, nick='', message='', status=e3.status.ONLINE):
    return Account(cid, None, name, status, nick or name.split('@')[0],
                   message, '')


class Contact(object):
    '''lo que add_contacts espera de cada contacto'''

    def __init__(self, name, cid, groups=()):
        self.account = name
        self.cid = cid
        self.groups = list(groups)


class GroupInfo(object):
    def __init__(self, name):
        self.name = name


class LoggerTestCase(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix='chacmooltl-log-')
        self.logger = Logger(self.folder)

    def tearDown(self):
        try:
            self.logger.close()
        except Exception:
            pass
        shutil.rmtree(self.folder, ignore_errors=True)

    def reopen(self):
        self.logger.close()
        self.logger = Logger(self.folder)

    def chat(self, payload, src, dest, when=None):
        return self.logger.add_event('message', e3.status.ONLINE, payload,
                                     src, dest, ext_time=when)

    def test_crea_la_base(self):
        self.assertTrue(os.path.exists(os.path.join(self.folder, 'base.db')))
        for event in Logger.EVENTS:
            self.assertIn(event, self.logger.events)

    def test_conversacion_en_los_dos_sentidos(self):
        me, you = account(1, ME), account(2, YOU)
        self.chat('hola', me, you)
        self.chat('¿qué tal?', you, me)
        self.chat('bien', me, you)
        chats = self.logger.get_chats(ME, YOU, 10)
        self.assertEqual([row[2] for row in chats],
                         ['hola', '¿qué tal?', 'bien'])
        # quién mandó cada uno
        self.assertEqual([row[4] for row in chats], [ME, YOU, ME])
        # en el otro orden de cuentas es la misma conversación
        self.assertEqual(len(self.logger.get_chats(YOU, ME, 10)), 3)

    def test_solo_los_enviados(self):
        me, you = account(1, ME), account(2, YOU)
        self.chat('uno', me, you)
        self.chat('respuesta', you, me)
        self.chat('dos', me, you)
        sent = self.logger.get_sent_messages(ME, YOU, 10)
        self.assertEqual([row[1] for row in sent], ['uno', 'dos'])

    def test_limite_da_los_ultimos(self):
        me, you = account(1, ME), account(2, YOU)
        for number in range(5):
            self.chat('mensaje %d' % number, me, you, when=1000 + number)
        chats = self.logger.get_chats(ME, YOU, 2)
        self.assertEqual([row[2] for row in chats],
                         ['mensaje 3', 'mensaje 4'])

    def test_entre_fechas(self):
        me, you = account(1, ME), account(2, YOU)
        self.chat('viejo', me, you, when=1000)
        self.chat('medio', you, me, when=2000)
        self.chat('nuevo', me, you, when=3000)
        chats = self.logger.get_chats_between(ME, YOU, 1500, 2500, 10)
        self.assertEqual([row[2] for row in chats], ['medio'])

    def test_buscar_palabra(self):
        me, you = account(1, ME), account(2, YOU)
        now = time.time()
        self.chat('vamos al cine', me, you, when=now - 30)
        self.chat('mejor al parque', you, me, when=now - 20)
        self.chat('va, al cine', me, you, when=now - 10)
        found = self.logger.get_chats_by_keyword(ME, YOU, 0, now + 10,
                                                 'cine', 10)
        self.assertEqual([row[2] for row in found],
                         ['vamos al cine', 'va, al cine'])

    def test_cambios_de_estado_y_nick(self):
        me = account(1, ME)
        self.logger.add_event('status change', e3.status.BUSY, '', me)
        self.logger.add_event('nick change', e3.status.ONLINE, 'Ramón', me)
        status = self.logger.get_status(ME, 5)
        self.assertEqual([row[0] for row in status], [e3.status.BUSY])
        nicks = self.logger.get_nicks(ME, 5)
        self.assertEqual([row[2] for row in nicks], ['Ramón'])

    def test_cuentas_desconocidas(self):
        self.assertIsNone(self.logger.get_messages('nadie@ejemplo.org', 5))
        self.assertIsNone(self.logger.get_chats(ME, YOU, 5))
        self.assertIsNone(self.logger.get_event(ME, 'no existe', 5))

    def test_borrar_una_conversacion(self):
        me, you, other = account(1, ME), account(2, YOU), account(3, OTHER)
        self.chat('para ana', me, you)
        self.chat('de ana', you, me)
        self.chat('para beto', me, other)
        self.assertEqual(self.logger.delete_chats(YOU), 2)
        self.assertEqual(self.logger.get_chats(ME, YOU, 10), [])
        self.assertEqual(len(self.logger.get_chats(ME, OTHER, 10)), 1)
        self.assertEqual(self.logger.delete_chats('nadie@ejemplo.org'), 0)

    def test_borrar_todo(self):
        me, you, other = account(1, ME), account(2, YOU), account(3, OTHER)
        self.chat('a', me, you)
        self.chat('b', me, other)
        self.assertEqual(self.logger.delete_chats(), 2)
        self.assertEqual(self.logger.get_chats(ME, OTHER, 10), [])

    def test_sigue_ahi_al_volver_a_abrir(self):
        me, you = account(1, ME), account(2, YOU)
        self.chat('guardado', me, you)
        self.reopen()
        self.assertIn(ME, self.logger.accounts)
        self.assertIn(YOU, self.logger.accounts)
        chats = self.logger.get_chats(ME, YOU, 10)
        self.assertEqual([row[2] for row in chats], ['guardado'])

    def test_contactos_y_grupos(self):
        contacts = {YOU: Contact(YOU, 2, ['amigos']),
                    OTHER: Contact(OTHER, 3)}
        groups = {'amigos': GroupInfo('Amigos')}
        self.logger.add_contact_by_group(contacts, groups)
        self.assertIn(YOU, self.logger.accounts)
        self.assertIn(OTHER, self.logger.accounts)
        self.assertIn('amigos', self.logger.groups)
        self.reopen()
        self.assertEqual(set(self.logger.accounts), {YOU, OTHER})
        self.assertEqual(self.logger.groups['amigos'].name, 'Amigos')
        self.assertIn(YOU, self.logger.groups['amigos'].accounts)
        self.assertIn('amigos', self.logger.accounts[YOU].groups)


class ExportTestCase(unittest.TestCase):
    '''exportar una conversación (CSV y JSON)'''

    ROWS = [(e3.status.ONLINE, 1700000000.0, 'hola', 'Ana', YOU),
            (e3.status.ONLINE, 1700000060.0, 'adiós, "amigo"', 'Ramón', ME)]

    def test_csv(self):
        import io
        handle = io.StringIO()
        logger_module.ExporterCsv.export(self.ROWS, handle)
        text = handle.getvalue()
        self.assertIn('hola', text)
        self.assertIn('adiós', text)

    def test_json(self):
        import io
        import json
        handle = io.StringIO()
        logger_module.ExporterJSON.export(self.ROWS, handle)
        data = json.loads(handle.getvalue())
        self.assertEqual(len(data if isinstance(data, list)
                             else next(iter(data.values()))), 2)


if __name__ == '__main__':
    unittest.main()
