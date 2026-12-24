# -*- coding: utf-8 -*-
'''Funciones de Python 2 que no existen en Python 3'''

def cmp(a, b):
    '''Compara a y b: -1 si a < b, 0 si son iguales, 1 si a > b.
    Como en Python 2, None va antes que cualquier otro valor y dos tipos
    distintos no se comparan entre sí (no truena: se comparan como texto)'''
    if a is None or b is None:
        return (a is not None) - (b is not None)
    try:
        return (a > b) - (a < b)
    except TypeError:
        a, b = str(a), str(b)
        return (a > b) - (a < b)
