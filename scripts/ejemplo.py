


import random

import sys

from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent.parent/ "reference" ))

from push_pull_gossip import spread



# 1) 1024 nodos, semilla 7

rondas, mensajes, informados = spread(1024, "push-pull", random.Random(7))
print("n = 1024, semilla 7")

print("  informados tras cada ronda:", informados)

print("  rondas:", rondas, "  mensajes:", mensajes)




# 2) 8 nodos, semilla 40

rondas, mensajes, informados = spread(8, "push-pull", random.Random(40))

print("n = 8, semilla 40")

print("  informados tras cada ronda:", informados)

print("  rondas:", rondas, "  mensajes:", mensajes)


# 3) 1024 nodos, semilla 30, Solo push

rondas, mensajes, informados = spread(1024, "push", random.Random(30))

print("n = 1024, semilla 30, solo push")

print("  informados tras cada ronda:", informados)

print("  rondas:", rondas, "  mensajes:", mensajes)










