# -*- coding: utf-8 -*-
'''Funciones de Python 2 que no existen en Python 3'''

def cmp(a, b):
    '''Compara a y b: -1 si a < b, 0 si son iguales, 1 si a > b'''
    return (a > b) - (a < b)
