'''utilities for unit tests'''
import builtins
if not hasattr(builtins, '_'):
    builtins._ = lambda text: text
import os
import string
import random

def random_string(length=8, with_spaces=True, with_new_lines=False,
        with_tabs=False):
    letters = string.ascii_letters

    if with_spaces:
        letters += ' '

    if with_new_lines:
        letters += '\n'

    if with_tabs:
        letters += '\t'

    return ''.join([random.choice(letters) for x in range(length)])

def random_binary_data(length):
    return bytes(random.randrange(256) for x in range(length))

def create_binary_file(path, name_length=8, content_length=4096):
    '''create a file containing random binary data, save it and return the
    path
    '''
    name = random_string(name_length)
    file_path = os.path.join(path, name)
    content = random_binary_data(content_length)
    handle = open(file_path, 'wb')
    handle.write(content)
    handle.close()
    return file_path
