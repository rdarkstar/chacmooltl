#!/usr/bin/env python3
'''Mete en una carpeta (vendor/) las bibliotecas de Python que necesita
Chac Mool TL y que el sistema no trae. Lo usan el .deb, el Flatpak y el
Windows portátil, para que los tres lleven lo mismo:

    python3 packaging/vendor_libs.py CARPETA [--qt] [--todo]

- siempre: Telethon, py-tgcalls y NTgCalls (llamadas), OMEMO, segno (QR),
  aiodns y pyasn1, y slixmpp 1.8.5 (la versión con la que se probó; solo
  existe como código fuente, se copia la parte de Python);
- con --qt: también PySide6 (Qt 6), recortado a lo que usa el programa;
- con --todo: también requests y numpy (el .deb los toma del sistema).

Se arma para el Python con el que se corre este script (las bibliotecas
compiladas dependen de su versión y del sistema operativo). Necesita pip
e internet. SLIXMPP_SDIST=ruta usa un slixmpp-1.8.5.tar.gz ya descargado.
'''

import glob
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prune_qt  # noqa: E402

SLIXMPP_VERSION = '1.8.5'
LIBS = [
    'telethon>=1.40,<2',
    'py-tgcalls>=3,<4',
    'segno',
    # OMEMO (cifrado de XMPP) sin el slixmpp nuevo: va el 1.8.5 de abajo
    'omemo>=2,<3', 'oldmemo[xml]>=2,<3', 'twomemo[xml]>=2,<3',
    'pyasn1', 'pyasn1-modules', 'aiodns',
]
QT = ['PySide6-Essentials>=6.6,<7']
EXTRA = ['requests', 'numpy']
NO_DEPS = ['slixmpp-omemo>=2,<3']


def pip(*args):
    command = [sys.executable, '-m', 'pip', 'install', '--quiet',
               '--disable-pip-version-check', '--prefer-binary'] + list(args)
    print('   pip install', ' '.join(a for a in args if not a.startswith('-')))
    subprocess.check_call(command)


def copy_slixmpp(target, tmp):
    sdist = os.environ.get('SLIXMPP_SDIST')
    if not sdist:
        subprocess.check_call([
            sys.executable, '-m', 'pip', 'download', '--quiet',
            '--disable-pip-version-check', '--no-deps', '--no-binary', ':all:',
            'slixmpp==' + SLIXMPP_VERSION, '-d', tmp])
        sdist = glob.glob(os.path.join(tmp, 'slixmpp-*.tar.gz'))[0]
    with tarfile.open(sdist) as archive:
        try:
            archive.extractall(tmp, filter='data')
        except TypeError:  # Python < 3.12
            archive.extractall(tmp)
    src = os.path.join(tmp, 'slixmpp-' + SLIXMPP_VERSION)
    dest = os.path.join(target, 'slixmpp')
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(os.path.join(src, 'slixmpp'), dest)
    shutil.copy(os.path.join(src, 'LICENSE'), os.path.join(dest, 'LICENSE'))
    for base, _dirs, files in os.walk(dest):
        for name in files:
            if name.endswith(('.c', '.pyx', '.so', '.pyd')):
                os.remove(os.path.join(base, name))


def clean(target):
    '''lo que pip deja y no hace falta para correr'''
    for name in ('bin', 'share', 'Scripts'):
        shutil.rmtree(os.path.join(target, name), ignore_errors=True)
    for base, dirs, _files in os.walk(target):
        for name in list(dirs):
            if name == '__pycache__':
                shutil.rmtree(os.path.join(base, name))
                dirs.remove(name)
    # las bibliotecas compiladas de Linux traen información de depuración
    # (NTgCalls baja de ~140 MB a ~55 MB sin ella)
    strip = shutil.which('strip')
    if strip and os.name == 'posix':
        for base, _dirs, files in os.walk(target):
            for name in files:
                if name.endswith('.so') or '.so.' in name:
                    subprocess.call([strip, '--strip-debug',
                                     os.path.join(base, name)],
                                    stderr=subprocess.DEVNULL)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    target = os.path.abspath(args[0])
    os.makedirs(target, exist_ok=True)
    wanted = list(LIBS)
    if '--qt' in sys.argv:
        wanted += QT
    if '--todo' in sys.argv:
        wanted += EXTRA
    print('== bibliotecas para Python %d.%d en %s' % (
        sys.version_info[0], sys.version_info[1], target))
    pip('--target', target, *wanted)
    pip('--target', target, '--no-deps', *NO_DEPS)
    print('== slixmpp %s (solo Python)' % SLIXMPP_VERSION)
    with tempfile.TemporaryDirectory() as tmp:
        copy_slixmpp(target, tmp)
    if '--qt' in sys.argv:
        sys.argv = ['prune_qt.py', os.path.join(target, 'PySide6')]
        prune_qt.main()
    clean(target)


if __name__ == '__main__':
    main()
