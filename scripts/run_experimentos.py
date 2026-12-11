
import csv
import math
import random
import sys


from pathlib import Path



CARPETA = Path(__file__).resolve().parent.parent  

sys.path.insert(0, str(CARPETA / "reference"))

from push_pull_gossip import spread, cycle


ESCENARIOS = [

    ("base", 30, "completo"),

    ("escenario1", 60, "completo"),


    ("escenario2", 30, "anillo"),

              ]


semillas = range(1, 31)

rondas_maximas = 20

umbral_informados = 0.9

modo = "push-pull"


def grafo(n, topologia):

    # none, cualquiera llama a cualquiera
    # cycle, anillo

    return None if topologia == "completo" else cycle(n)



def una_ejecucion(n, topologia, semilla):

    adj = grafo(n, topologia)

    rondas,mensajes,historia = spread(n, modo, random.Random(semilla), adj = adj, max_rounds= rondas_maximas)

    objetivo = math.ceil(n * umbral_informados)

    r90 = next((r for r, i in enumerate(historia) if i >= objetivo), None)

    m90 = None


    if r90 is not None:

        m90 = spread(n, modo, random.Random(semilla), adj = adj, max_rounds = r90)[1]


    return {


        "n": n,
        "topologia": topologia,
        "semilla": semilla,
        "llega_90": r90 is not None,
        "rondas_90": r90,
        "mensajes_90": m90,
        "cobertura_limite": historia[-1] / n,              # informados tras las rondas jugadas
        "rondas_100": rondas if historia[-1] == n else None,
        "nunca_baja": all(a <= b for a, b in zip(historia, historia[1:])),
        "historia": historia,

    }


def main():

    (CARPETA / "results").mkdir(exist_ok=True)

    filas, curvas = [], []

    for nombre, n, topologia in ESCENARIOS:
        
        for semilla in semillas:

            resultado = una_ejecucion(n, topologia, semilla)

            historia = resultado.pop("historia")

            filas.append({"escenario": nombre, **resultado})

            historia = historia + [historia[-1]] * (rondas_maximas + 1 - len(historia)) 

            for ronda, k in enumerate(historia):

                curvas.append({"escenario": nombre, "semilla": semilla, "ronda": ronda, "informados": k, "covertura": k / n})


    with open(CARPETA / "results" / "resultados.csv", "w", newline="") as f:


        w = csv.DictWriter(f, fieldnames=filas[0].keys())

        w.writeheader()

        w.writerows(filas)



    with open(CARPETA / "results" / "curvas.csv", "w", newline="") as f:

        w = csv.DictWriter(f, fieldnames=curvas[0].keys())

        w.writeheader()

        w.writerows(curvas)



    for nombre, n, _ in ESCENARIOS:

        ok = [f for f in filas if f["escenario"] == nombre and f["llega_90"]]

        total = sum(1 for f in filas if f["escenario"] == nombre)

        media_r = sum(f["rondas_90"] for f in ok) / len(ok)

        media_m = sum(f["mensajes_90"] for f in ok) / len(ok)
        
        print(f"{nombre:11s} llegan al 90 %: {len(ok)}/{total}   "
              f"rondas: {media_r:.2f}   mensajes: {media_m:.1f}   por nodo: {media_m / n:.2f}")
    
    print("Guardado: results/runs.csv y results/curvas.csv")


if __name__ == "__main__":

    main()





