#!/usr/bin/env python3
'''Deja en una copia de PySide6 (la de pip) solo lo que usa Chac Mool TL:
QtCore, QtGui, QtWidgets, QtNetwork y QtDBus, los complementos para
dibujar ventanas (X11, Wayland, Windows), imágenes, íconos y TLS, y las
bibliotecas de Qt que todo eso necesita. Quita QML, Quick, Designer, etc.

    python3 packaging/prune_qt.py CARPETA/PySide6

Sirve para el .deb y para Windows. Las bibliotecas que necesita cada
archivo se leen de él mismo (ELF en Linux, PE en Windows), así que no se
borra nada que todavía se use.
'''

import os
import re
import shutil
import struct
import sys

MODULES = {'QtCore', 'QtGui', 'QtWidgets', 'QtNetwork', 'QtDBus'}
PLUGINS = {'platforms', 'platformthemes', 'platforminputcontexts',
           'imageformats', 'iconengines', 'xcbglintegrations',
           'egldeviceintegrations', 'tls', 'networkinformation', 'generic',
           'styles', 'wayland-decoration-client',
           'wayland-graphics-integration-client',
           'wayland-shell-integration'}
# carpetas y archivos de PySide6 que no hacen falta para correr
DROP = ['Qt/qml', 'Qt/libexec', 'Qt/metatypes', 'qml', 'metatypes',
        'resources', 'translations/qtwebengine_locales', 'doc', 'include',
        'typesystems', 'glue', 'scripts', 'examples', 'svgtoqml',
        'designer', 'assistant', 'linguist', 'lupdate', 'lrelease', 'uic',
        'rcc', 'qmlls', 'qmlformat', 'qmllint', 'qmltyperegistrar',
        'qmlimportscanner', 'qmlcachegen', 'balsam', 'balsamui',
        'lib/cmake', 'lib/pkgconfig']
LIB_RE = re.compile(r'(\.so(\.\d+)*$|\.dll$|\.pyd$)', re.I)


def needed_elf(data):
    '''nombres DT_NEEDED de un ELF de 64 bits'''
    if data[:4] != b'\x7fELF' or data[4] != 2:
        return []
    shoff, = struct.unpack_from('<Q', data, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', data, 0x3A)
    sections = []
    for i in range(shnum):
        off = shoff + i * shentsize
        stype, = struct.unpack_from('<I', data, off + 4)
        addr, offset, size, link = struct.unpack_from('<QQQI', data, off + 16)
        sections.append((stype, offset, size, link))
    names = []
    for stype, offset, size, link in sections:
        if stype != 6:  # SHT_DYNAMIC
            continue
        strtab = sections[link][1]
        for pos in range(offset, offset + size, 16):
            tag, val = struct.unpack_from('<qQ', data, pos)
            if tag == 0:
                break
            if tag == 1:  # DT_NEEDED
                end = data.index(b'\0', strtab + val)
                names.append(data[strtab + val:end].decode())
    return names


def needed_pe(data):
    '''DLL importadas por un PE (Windows); búsqueda simple en el texto'''
    if data[:2] != b'MZ':
        return []
    return [m.decode() for m in set(re.findall(rb'[A-Za-z0-9_.\-]+\.dll',
                                               data, re.I))]


def needed(path):
    with open(path, 'rb') as handle:
        data = handle.read()
    return needed_elf(data) or needed_pe(data)


def all_files(top):
    for base, _dirs, files in os.walk(top):
        for name in files:
            yield os.path.join(base, name)


def remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit('uso: prune_qt.py CARPETA/PySide6')
    top = os.path.abspath(sys.argv[1])
    before = sum(os.path.getsize(p) for p in all_files(top))

    for rel in DROP:
        for base in (top, os.path.join(top, 'Qt')):
            remove(os.path.join(base, rel))

    # programas de Qt (designer.exe, uic.exe...) y archivos para compilar
    for name in os.listdir(top):
        if name.lower().endswith(('.exe', '.lib')) or \
                name.lower() == 'opengl32sw.dll':
            remove(os.path.join(top, name))
    # traducciones: solo las de Qt mismo (diálogos estándar en español)
    for tdir in (os.path.join(top, 'translations'),
                 os.path.join(top, 'Qt', 'translations')):
        if os.path.isdir(tdir):
            for name in os.listdir(tdir):
                if not name.startswith(('qt_', 'qtbase_')):
                    remove(os.path.join(tdir, name))

    # módulos de Python que no se usan (QtQuick.abi3.so, QtSql.pyd...)
    for name in os.listdir(top):
        match = re.match(r'^(Qt[A-Za-z0-9]+)\.(abi3\.so|pyd|pyi)$', name)
        if match and match.group(1) not in MODULES:
            remove(os.path.join(top, name))
        if re.match(r'^(lib)?pyside6qml', name, re.I):
            remove(os.path.join(top, name))

    # complementos de Qt: solo las carpetas que sirven
    for plugdir in (os.path.join(top, 'Qt', 'plugins'),
                    os.path.join(top, 'plugins')):
        if os.path.isdir(plugdir):
            for name in os.listdir(plugdir):
                if name not in PLUGINS:
                    remove(os.path.join(plugdir, name))
            # y de esas, fuera las que piden QML/Quick (teclado virtual...)
            # o una parte de Qt que no viene (libqpdf sin QtPdf)
            present = {os.path.basename(p).lower() for p in all_files(top)}
            for path in list(all_files(plugdir)):
                if not LIB_RE.search(path):
                    continue
                for dep in needed(path):
                    if re.match(r'^(lib)?qt6(qml|quick)', dep, re.I) or (
                            re.match(r'^(lib)?qt6', dep, re.I)
                            and dep.lower() not in present):
                        remove(path)
                        break

    # bibliotecas de Qt: las que alguien de lo que queda todavía pide
    libs = {}
    for path in all_files(top):
        name = os.path.basename(path)
        if LIB_RE.search(name) and (name.lower().startswith(('libqt6',
                'qt6', 'libicu', 'icu', 'libpyside', 'pyside', 'libshiboken',
                'shiboken')) or os.sep + 'lib' + os.sep in path):
            if not name.endswith(('.abi3.so', '.pyd')):
                libs[name.lower()] = path
    roots = [p for p in all_files(top) if LIB_RE.search(p)
             and os.path.basename(p).lower() not in libs]
    keep, pending = set(), list(roots)
    while pending:
        path = pending.pop()
        for dep in needed(path):
            dep = dep.lower()
            if dep in libs and dep not in keep:
                keep.add(dep)
                pending.append(libs[dep])
    for name, path in libs.items():
        if name not in keep:
            remove(path)

    after = sum(os.path.getsize(p) for p in all_files(top))
    print('PySide6: %d MB -> %d MB' % (before // 2 ** 20, after // 2 ** 20))


if __name__ == '__main__':
    main()
