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

import gtk

class EmptyWidget(gtk.VBox):
    '''a widget to be used as a placeholder for empty extensions'''
    NAME = _('Nothing (empty space)')
    DESCRIPTION = _('Shows nothing in this place. Plugins can put things '
                    'here, for example the history of contact status '
                    'changes.')
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, *args, **kwargs):
        gtk.VBox.__init__(self)
        self.set_border_width(0)
