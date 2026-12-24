'''a base module to manage cache subdirectories'''
# -*- coding: utf-8 -*-

#   This file is part of emesene.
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
import abc
import hashlib
import subprocess
import logging
log = logging.getLogger('e3.cache.Cache.py')

def directory_exists(path):
    '''return true if path exists and is a directory
    '''
    return os.path.exists(path) and os.path.isdir(path)

def get_file_path_hash(file_path):
    '''return the hash of a file content located at file_path
    returns None if can't read from file
    '''

    if not os.access(file_path, os.R_OK):
        log.warning("Can't read file to hash")
        return None

    with open(file_path, "rb") as handle:
        return get_file_hash(handle)

def get_file_hash(file_like_obj):
    '''return the hash (base64) of a file like object
    '''
    return get_file_digest(file_like_obj).hex()

def _as_bytes(data):
    '''datos binarios que lleguen como str latin-1 (un carácter por
    byte) a bytes; los archivos y los hash necesitan bytes.'''
    if isinstance(data, str):
        return data.encode('latin-1')
    return data

def get_file_digest(file_like_obj):
    '''return a sha digest of a file like object
    '''
    sha = hashlib.sha1()

    chunk = file_like_obj.read(1024)
    while chunk:
        sha.update(_as_bytes(chunk))
        chunk = file_like_obj.read(1024)
    return sha.digest()

class Cache(object, metaclass=abc.ABCMeta):
    '''a base class to manage cache subdirectories
    '''

    def __init__(self, base_path, name='cache', init=True):
        '''constructor
        base_path -- the base path where the cache dir will be located
        name -- the name of the cache directory
        init -- if not found init
        '''
        self.base_path = os.path.abspath(base_path)
        self.path = os.path.join(self.base_path, name)
        self.info_name = name + '.info'
        self.info_path = os.path.join(self.path, self.info_name)
        self.name = name

        if init and not directory_exists(self.path):
            self.init()

    def init(self):
        '''create the directory
        '''
        os.makedirs(self.path)
        # just create the info file
        open(self.info_path, 'w', encoding='utf-8').close()

    @abc.abstractmethod
    def parse(self):
        '''parse the file that contains the dir information and return it
        you have to implement it
        '''
        pass

    @abc.abstractmethod
    def list(self):
        '''return a list of the elements on the cache directory
        sorted by the order defined by the subclass
        '''
        pass

    @abc.abstractmethod
    def insert(self, item):
        '''insert a new item into the cache
        return True on success False otherwise
        '''
        pass

    @abc.abstractmethod
    def remove(self, item):
        '''remove an item from cache
        return True on success False otherwise
        '''
        pass

    @abc.abstractmethod
    def __contains__(self, name):
        '''return True if name is in cache, False otherwise
        this method is used to do something like
        if 'lolw00t' in cache: asd()
        '''
        pass

    def create_file(self, path, data):
        '''saves data to path
        '''
        data.seek(0)
        handle = open(path, 'w+b')
        handle.write(_as_bytes(data.read()))
        handle.close()

    def resize_with_imagemagick(self, image_path, new_path, new_width, new_height):
        '''reduce una imagen (también GIF animados) con ImageMagick, si está
        instalado (comando "magick" de la versión 7 o "convert").
        Devuelve True si lo logró.'''
        import shutil
        exe = shutil.which('magick')
        if exe is None and os.name != 'nt':
            # en Windows «convert» es C:\\Windows\\System32\\convert.exe (el
            # que convierte discos FAT a NTFS), no el de ImageMagick
            exe = shutil.which('convert')
        if exe is None:
            log.warning("Can't resize animated gifs, install ImageMagick")
            return False
        # sin shell: el nombre del archivo va como argumento aparte
        command = [exe, image_path, '-coalesce',
                   '-resize', '%sx%s>' % (new_width, new_height), new_path]
        try:
            value = subprocess.call(command)
        except OSError as ex:
            log.debug("Error while resizing image: %s" % ex)
            return False
        if value != 0:
            log.debug("Error while resizing image: %s" % value)
        return value == 0
