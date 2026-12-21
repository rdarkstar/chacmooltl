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
#
#    module created by Andrea Stagi stagi.andrea(at)gmail.com
#

'''Download extension catalogs (themes, plugins) from GitHub.

The list of files comes from the GitHub API (one request per catalog); the
files themselves come from raw.githubusercontent.com, which does not count
against the API limit of 60 requests per hour.'''

from urllib.parse import quote

import requests

# dueño de los repositorios de temas y complementos de Chac Mool
OWNER = 'rdarkstar'
BRANCH = 'master'
TIMEOUT = 20

API_GITHUB_FETCHTREE = "https://api.github.com/repos/%s/%s/git/trees/%s?recursive=1"
RAW_GITHUB = "https://raw.githubusercontent.com/%s/%s/%s/%s"

HEADERS = {'User-Agent': 'ChacMool-Messenger'}


class Github(object):

    def __init__(self, org=OWNER, branch=BRANCH):
        self._org = org
        self._branch = branch

    def get_raw(self, repo, path):
        '''the content (bytes) of one file of the repository'''
        url = RAW_GITHUB % (self._org, repo, self._branch, quote(path))
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        response.raise_for_status()
        return response.content

    def fetch_tree(self, repo):
        '''the list of every file in the repository'''
        url = API_GITHUB_FETCHTREE % (self._org, repo, self._branch)
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
