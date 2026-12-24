#!/usr/bin/env python3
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

"""Genera CONTRIBUTORS (raíz del repositorio y chacmooltl/CONTRIBUTORS, que es
el que lee "Acerca de") con los autores de los commits, de más a menos
commits.

Uso, desde cualquier carpeta del repositorio:

    python3 codestats.py

Si una persona aparece repetida con otro nombre o correo, agregar la
equivalencia en .mailmap (formato estándar de git) y volver a correrlo.
"""

import os
import subprocess

# autores que no deben aparecer en la lista (nombre exacto, como en git)
EXCLUDE = ()

SEPARATOR = "\x1f"


class Contributor(object):
    def __init__(self):
        self.names = {}   # nombre -> commits
        self.mails = {}   # correo -> commits
        self.commits = 0

    def add(self, name, mail):
        self.names[name] = self.names.get(name, 0) + 1
        self.mails[mail] = self.mails.get(mail, 0) + 1
        self.commits += 1

    def __str__(self):
        # el nombre y el correo que más ha usado
        name = max(self.names, key=self.names.get)
        mail = max(self.mails, key=self.mails.get)
        return "%s %s" % (name, mail)


def main():
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True, check=True,
                          cwd=os.path.dirname(os.path.abspath(__file__))
                          ).stdout.strip()

    # %aN y %aE ya aplican .mailmap
    out = subprocess.run(
        ["git", "log", "--all", "--format=%aN" + SEPARATOR + "<%aE>"],
        capture_output=True, text=True, check=True, cwd=root).stdout

    by_name = {}
    by_mail = {}
    contributors = []
    for line in out.splitlines():
        if SEPARATOR not in line:
            continue
        name, mail = line.split(SEPARATOR, 1)
        if name in EXCLUDE:
            continue
        contributor = by_name.get(name) or by_mail.get(mail)
        if contributor is None:
            contributor = Contributor()
            contributors.append(contributor)
        by_name.setdefault(name, contributor)
        by_mail.setdefault(mail, contributor)
        contributor.add(name, mail)

    contributors.sort(key=lambda contributor: contributor.commits,
                      reverse=True)
    text = "".join("%s\n" % contributor for contributor in contributors)

    for path in ("CONTRIBUTORS", os.path.join("chacmooltl", "CONTRIBUTORS")):
        with open(os.path.join(root, path), "w", encoding="utf-8") as f:
            f.write(text)
    print("%d colaboradores escritos en CONTRIBUTORS y chacmooltl/CONTRIBUTORS"
          % len(contributors))


if __name__ == "__main__":
    main()
