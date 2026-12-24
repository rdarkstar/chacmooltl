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
import subprocess
import e3

try:
    from . import sound_gst
    HAVE_GSTREAMER = True
except ImportError:
    HAVE_GSTREAMER = False

def is_on_path(fname):
    """
    returns True if fname is the name of an executable on path (*nix only)
    """
    for p in os.environ['PATH'].split(os.pathsep):
        if os.path.isfile(os.path.join(p, fname)):
            return True

    return False

IS_WIN = True
try:
    import winsound
except ImportError:
    IS_WIN = False

IS_MAC = True
try:
    from AppKit import NSSound
except ImportError:
    IS_MAC = False

class SoundPlayer(object):
    '''Class used to play sounds'''
    def __init__(self, session):
        self.session = session
        if os.name == 'nt' and IS_WIN:
            self._play = self.win_play
        elif IS_MAC:
            self._play = self.mac_play
        elif os.name == 'posix':
            self._play = self.dummy_play
            if HAVE_GSTREAMER:
                try:
                    self.gst_player = sound_gst.GstPlayer()
                    self._play = self.gstreamer_play
                except Exception as ex:
                    print('GStreamer not usable: %s' % ex)
            if self._play == self.dummy_play:
                # PipeWire, PulseAudio, SoX o ALSA, el primero que haya
                for command in ('pw-play', 'paplay', 'play', 'aplay'):
                    if is_on_path(command):
                        self._command = command
                        self._play = self.command_play
                        break
        else:
            self._play = self.dummy_play

    def play(self, path):
        if self.session.contacts.me.status != e3.status.BUSY and not \
           self.session.config.b_mute_sounds:
            self._play(path)

    def win_play(self, path):
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)

    def dummy_play(self, path):
        """
        dummy method used when no method is available
        """
        print("can't play", path)

    def mac_play(self, path):
        """
        play a sound using mac api
        """
        macsound = NSSound.alloc()
        macsound.initWithContentsOfFile_byReference_(path, True)
        macsound.play()

    def gstreamer_play(self, path):
        self.gst_player.play(path)

    def command_play(self, path):
        subprocess.Popen([self._command, path], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
