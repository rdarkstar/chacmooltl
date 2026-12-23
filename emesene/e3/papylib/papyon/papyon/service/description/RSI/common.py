# -*- coding: utf-8 -*-
#
# papyon - a python client library for Msn
#
# Copyright (C) 2007 Johann Prieur <johann.prieur@gmail.com>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA

import xml.sax.saxutils as xml

def soap_header(security_token):
    """Returns the SOAP xml header"""

    t, p = security_token.split('&')

    return """
      <PassportCookie xmlns="http://www.hotmail.msn.com/ws/2004/09/oim/rsi">
          <t>%s</t> 
          <p>%s</p>
      </PassportCookie>""" % (xml.escape(t[2:]), 
                              xml.escape(p[2:]))


# Cabeceras como las de Windows Live Messenger 2009 (capturadas con Fiddler).
# El servicio de mensajes sin conexión de Escargot responde «Schema
# validation error» a Chac Mool aunque el XML es idéntico al de WLM; la
# diferencia que queda es el User-Agent, con el que el servidor puede elegir
# qué versión del protocolo espera.
WLM_HEADERS = {
    # WLM pide los mensajes con HTTP/1.1 (Chac Mool usa 1.0 en lo demás)
    "X-Papyon-HTTP-Version": "1.1",
    "User-Agent": "Mozilla/4.0 (compatible; MSIE 7.0; Windows NT 6.2; WOW64; Trident/7.0; .NET4.0C; .NET4.0E; .NET CLR 2.0.50727; .NET CLR 3.0.30729; .NET CLR 3.5.30729; Windows Live Messenger 14.0.8117.0416)",
    "Accept": "*/*",
}
