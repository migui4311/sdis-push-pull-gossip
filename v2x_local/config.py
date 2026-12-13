"""
config.py - Configuración común del prototipo.

La usan rsu.py, monitor.py y demo.py, así que los puertos y el periodo
de ronda se cambian aquí y valen para los tres a la vez.
"""

import math

PUERTO_BASE = 8080      # rsu-1 escucha en 8081, rsu-2 en 8082, ...
PUERTO_MONITOR = 9000   # el observador (monitor.py)
PERIODO = 1.0           # segundos que dura una ronda
MARGEN = 2              # rondas de más en la regla de edad


def calcular_t_max(total_rsus):
    """Regla de edad: T_MAX = log3(n) + log2(ln n), redondeado hacia arriba, + MARGEN.
    Con 10 RSUs: 2,10 + 1,20 = 3,30  ->  4  ->  4 + 2 = 6 rondas."""
    parte_1 = math.log(total_rsus, 3)          # log en base 3 de n
    parte_2 = math.log2(math.log(total_rsus))  # log en base 2 de (ln n)
    return math.ceil(parte_1 + parte_2) + MARGEN
