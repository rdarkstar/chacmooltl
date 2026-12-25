# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Enviar archivos por XMPP con subida HTTP (XEP-0363), como Conversations
y Gajim: se le pide al servidor un lugar para subir el archivo, se sube
por https y se manda el enlace (con XEP-0066 para que otros clientes lo
muestren como archivo o imagen).

Si la conversación va cifrada con OMEMO, el archivo se cifra antes de
subirlo (AES-256-GCM, XEP-0454, ver e3/common/aesgcm.py) y lo que se manda,
dentro del mensaje cifrado, es un enlace aesgcm:// con la llave: el
servidor solo guarda datos cifrados.

No se usa el complemento xep_0363 de slixmpp porque necesita aiohttp; el
lugar se pide con un IQ y se sube con requests en otro hilo.
'''

import logging
import mimetypes
import os
import time
import uuid
import xml.etree.ElementTree as ET

import e3
from e3.common import aesgcm

log = logging.getLogger('e3.xmpp.upload')

NS = 'urn:xmpp:http:upload:0'
# versión vieja del protocolo (solo para avisar en el registro)
NS_LEGACY = 'urn:xmpp:http:upload'
# encabezados que el servidor puede pedir que se manden al subir
ALLOWED_HEADERS = ('authorization', 'cookie', 'expires')
UPLOAD_TIMEOUT = 60 * 30
PROGRESS_EVERY = 0.25    # segundos entre avisos de avance


class _Canceled(Exception):
    pass


class _Body(object):
    '''lo que se sube: requests lo lee de a pedazos; así se sabe el avance
    y se puede cancelar a medias'''

    def __init__(self, data, transfer, on_progress):
        self.data = data
        self.position = 0
        self.transfer = transfer
        self.on_progress = on_progress
        self.last = 0

    def __len__(self):
        return len(self.data)

    def read(self, size=-1):
        if getattr(self.transfer, 'canceled', False):
            raise _Canceled()
        if size is None or size < 0:
            size = len(self.data) - self.position
        size = min(size, 65536)
        chunk = self.data[self.position:self.position + size]
        self.position += len(chunk)
        now = time.time()
        if now - self.last >= PROGRESS_EVERY or \
                self.position >= len(self.data):
            self.last = now
            self.on_progress(self.position)
        return chunk


class UploadManager(object):

    def __init__(self, worker):
        self.worker = worker
        self.session = worker.session
        self._service = None      # (jid, tamaño máximo o None)

    @property
    def client(self):
        return self.worker.client

    # --- servicio de subida ---

    async def find_service(self):
        '''(dirección del servicio, tamaño máximo en bytes o None), o None
        si el servidor no tiene subida de archivos'''
        # si ya se encontró se reutiliza; si no, se vuelve a buscar cada vez
        # (una respuesta lenta o un error pasajero no debe dejar la sesión
        # sin poder mandar archivos)
        if self._service is not None:
            return self._service
        disco = self.client['xep_0030']
        domain = self.client.boundjid.domain
        candidates = [domain]
        try:
            items = await disco.get_items(jid=domain, timeout=20)
            candidates += [str(item[0]) for item in
                           items['disco_items']['items']]
        except Exception as ex:
            log.info('HTTP upload: no service list from %s: %s', domain,
                     ex.__class__.__name__)
        log.info('HTTP upload: looking in %s', ', '.join(candidates))
        legacy = []
        for jid in candidates:
            try:
                info = await disco.get_info(jid=jid, timeout=20)
            except Exception as ex:
                log.info('HTTP upload: %s did not answer: %s', jid,
                         ex.__class__.__name__)
                continue
            features = info['disco_info']['features']
            if NS in features:
                self._service = (jid, self._max_size(info))
                log.info('HTTP upload service: %s (max %s)', jid,
                         self._service[1])
                return self._service
            if NS_LEGACY in features:
                legacy.append(jid)
        if legacy:
            log.info('HTTP upload: only the old version of the protocol at '
                     '%s (not supported)', ', '.join(legacy))
        else:
            log.info('HTTP upload: no service found')
        return None

    @staticmethod
    def _max_size(info):
        for form in info.xml.iter('{jabber:x:data}x'):
            fields = {}
            for field in form.iter('{jabber:x:data}field'):
                value = field.find('{jabber:x:data}value')
                fields[field.get('var')] = value.text if value is not None \
                    else None
            if fields.get('FORM_TYPE') == NS:
                try:
                    return int(fields.get('max-file-size'))
                except (TypeError, ValueError):
                    return None
        return None

    async def request_slot(self, service, filename, size, content_type):
        '''(dirección para subir, encabezados, dirección para bajar)'''
        iq = self.client.make_iq_get(ito=service)
        request = ET.Element('{%s}request' % NS, {
            'filename': filename, 'size': str(size),
            'content-type': content_type})
        iq.append(request)
        result = await iq.send(timeout=30)
        slot = result.xml.find('{%s}slot' % NS)
        if slot is None:
            raise ValueError('no upload slot')
        put = slot.find('{%s}put' % NS)
        get = slot.find('{%s}get' % NS)
        headers = {}
        for header in put.findall('{%s}header' % NS):
            name = (header.get('name') or '').strip()
            if name.lower() in ALLOWED_HEADERS and header.text:
                headers[name] = header.text.replace('\n', '').strip()
        return put.get('url'), headers, get.get('url')

    # --- enviar un archivo ---

    def send_file(self, transfer, cid, recipient):
        self.worker.loop.create_task(self._send_file(transfer, cid,
                                                     recipient))

    async def _send_file(self, transfer, cid, recipient):
        session = self.session
        transfer.cid = cid
        session.filetransfer_invitation(transfer, cid)
        try:
            await self._upload_and_send(transfer, cid, recipient)
        except _Canceled:
            transfer.state = transfer.CANCELED
            session.filetransfer_canceled(transfer)
        except Exception as ex:
            log.warning('file upload failed: %s', ex)
            transfer.state = transfer.FAILED
            session.filetransfer_canceled(transfer)
            self._info(cid, recipient, _('The file %s was not sent: %s') %
                       (transfer.filename, self._reason(ex)))

    @staticmethod
    def _reason(ex):
        text = str(ex) or ex.__class__.__name__
        return text[:200]

    def _info(self, cid, account, text):
        msgobj = e3.Message(e3.Message.TYPE_INFO, text, account)
        self.session.conv_message(cid, account, msgobj)

    async def _wants_encryption(self, recipient):
        omemo = self.worker.omemo
        if omemo is None:
            return False
        muc = self.worker.muc
        if muc is not None and muc.is_room_bare(recipient):
            mode = omemo.wants_room_encryption(recipient)
            if mode == 'auto':
                if omemo.room_ok.get(recipient) is None:
                    omemo.room_ok[recipient] = \
                        await omemo._room_suitable(recipient)
                return bool(omemo.room_ok[recipient])
            return bool(mode)
        mode = omemo.wants_encryption(recipient)
        if mode == 'auto':
            if omemo.support.get(recipient) is None:
                omemo._found_support(recipient,
                                     await omemo._has_devices(recipient))
            return bool(omemo.support.get(recipient))
        return bool(mode)

    async def _upload_and_send(self, transfer, cid, recipient):
        loop = self.worker.loop
        service = await self.find_service()
        if service is None:
            raise ValueError(_('your server does not offer file uploads'))
        service_jid, max_size = service

        encrypt = await self._wants_encryption(recipient)
        if encrypt and not aesgcm.available():
            raise ValueError(_('the encryption library is missing'))

        path = transfer.completepath
        data = await loop.run_in_executor(None, _read_file, path)
        filename = os.path.basename(path) or 'archivo'
        content_type = mimetypes.guess_type(filename)[0] or \
            'application/octet-stream'
        if encrypt:
            data, iv, key = await loop.run_in_executor(
                None, aesgcm.encrypt, data)
            # en el servidor solo un nombre al azar (con la extensión, para
            # que otros clientes sepan si es imagen)
            filename = uuid.uuid4().hex + os.path.splitext(filename)[1]
            content_type = 'application/octet-stream'
        if max_size is not None and len(data) > max_size:
            raise ValueError(_('the file is too big for your server (the '
                               'limit is %s)') % _size_text(max_size))

        transfer.size = len(data)
        put_url, headers, get_url = await self.request_slot(
            service_jid, filename, len(data), content_type)
        if encrypt and not get_url.startswith('https://'):
            raise ValueError(_('the server does not offer https uploads'))

        transfer.state = transfer.TRANSFERRING
        transfer.time_start = time.time()
        self.session.filetransfer_accepted(transfer)

        def progress(done):
            transfer.received_data = done
            self.session.filetransfer_progress(transfer)

        await loop.run_in_executor(
            None, _put, put_url, headers, content_type,
            _Body(data, transfer, progress))

        transfer.state = transfer.RECEIVED
        transfer.time_finished = time.time()
        transfer.received_data = transfer.size

        link = aesgcm.make_url(get_url, iv, key) if encrypt else get_url
        sent = await self._send_link(cid, recipient, link, encrypt)
        if sent:
            self.session.filetransfer_completed(transfer)
            own = e3.Message(e3.Message.TYPE_MESSAGE, link,
                             self.session.account.account)
            own.own = True
            own.encrypted = encrypt
            own.style.size = self.session.config.i_font_size
            self.session.conv_message(cid, recipient, own)
            e3.Logger.log_message(self.session, [recipient], own, True)
        else:
            transfer.state = transfer.FAILED
            self.session.filetransfer_canceled(transfer)

    async def _send_link(self, cid, recipient, link, encrypt):
        omemo = self.worker.omemo
        muc = self.worker.muc
        is_room = muc is not None and muc.is_room_bare(recipient)
        if encrypt:
            if is_room:
                return await omemo.send_group(cid, recipient, link, True)
            return await omemo.send(cid, recipient, link, True)
        msg = self.client.make_message(
            recipient, link, mtype='groupchat' if is_room else 'chat')
        msg['oob']['url'] = link
        msg.send()
        return True


def _read_file(path):
    with open(path, 'rb') as handle:
        return handle.read()


def _put(url, headers, content_type, body):
    import requests
    headers = dict(headers)
    headers['Content-Type'] = content_type
    response = requests.put(url, data=body, headers=headers,
                            timeout=UPLOAD_TIMEOUT)
    if response.status_code not in (200, 201):
        raise ValueError('HTTP %s' % response.status_code)


def _size_text(size):
    size = float(size)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return ('%d %s' if unit == 'B' else '%.1f %s') % (size, unit)
        size /= 1024
