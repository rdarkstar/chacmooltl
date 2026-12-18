# -*- coding: utf-8 -*-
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
# Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
#

from .common import *

import xml.sax.saxutils as xml
import logging

logger = logging.getLogger('papyon.service.sharing')

def transport_headers():
    """Returns a dictionary, containing transport (http) headers
    to use for the request"""

    return {}

def soap_action():
    """Returns the SOAPAction value to pass to the transport
    or None if no SOAPAction needs to be specified"""

    return "http://www.msn.com/webservices/AddressBook/FindMembership"

def soap_body(services_types, deltas_only, last_change):
    """Returns the SOAP xml body"""

    services = ''
    for service in services_types:
        services += """<ServiceType xmlns="http://www.msn.com/webservices/AddressBook">
                     %s
                </ServiceType>""" % xml.escape(service)

    return """
        <FindMembership xmlns="http://www.msn.com/webservices/AddressBook">
            <serviceFilter xmlns="http://www.msn.com/webservices/AddressBook">
                <Types xmlns="http://www.msn.com/webservices/AddressBook">
                    %(services)s
                </Types>
            </serviceFilter>
            <View xmlns="http://www.msn.com/webservices/AddressBook">
                Full
            </View>
            <deltasOnly xmlns="http://www.msn.com/webservices/AddressBook">
                %(delta_only)s
            </deltasOnly>
            <lastChange xmlns="http://www.msn.com/webservices/AddressBook">
                %(last_change)s
            </lastChange>
        </FindMembership>""" % {'services' : services, 'delta_only' : deltas_only, 'last_change': last_change}

def _service_type(service):
    return (service.findtext("./ab:Info/ab:Handle/ab:Type") or "").strip()


def process_response(soap_response):
    """Devuelve ({rol: [miembros]}, last_change) del servicio Messenger.

    El servidor puede mandar varios servicios (Messenger, Invitation,
    SocialNetwork...) en cualquier orden; las listas Allow, Block, Reverse
    y Pending son las del servicio Messenger. Antes solo se leía el primer
    servicio, y si no era Messenger no se veía ninguna lista."""
    result = {'Allow':{}, 'Block':{}, 'Reverse':{}, 'Pending':{}}
    services = soap_response.body.findall("./ab:FindMembershipResponse/"
                                          "ab:FindMembershipResult/ab:Services/"
                                          "ab:Service")
    service = None
    for candidate in services:
        if _service_type(candidate).lower() == "messenger":
            service = candidate
            break
    if service is None and services:
        service = services[0]

    counts = {}
    if service is not None:
        memberships = service.find("./ab:Memberships")
        if memberships is not None:
            for membership in memberships:
                role = membership.find("./ab:MemberRole")
                members = membership.findall("./ab:Members/ab:Member")
                if role is None or len(members) == 0:
                    continue
                result[role.text] = members
                counts[role.text] = len(members)
        last_change = service.findtext("./ab:LastChange")
    else:
        last_change = None

    logger.info("FindMembership: servicios=%s, usado=%s, miembros por lista=%s",
                [_service_type(s) or "?" for s in services],
                _service_type(service) if service is not None else None,
                counts)
    return (result, last_change)
