


import csv

import math

from pathlib import Path

import matplotlib.pyplot as plt



CARPETA = Path(__file__).resolve().parent.parent

ARCHIVO_RESULTADOS = CARPETA / "results" / "resultados.csv"

ARCHIVO_CURVAS = CARPETA / "results" / "curvas.csv"

ARCHIVO_TABLA = CARPETA / "results" / "tabla_resultados.md"

ARCHIVO_GRAFICA = CARPETA / "figures" / "grafica_comparacion.png"



ESCENARIOS = [
    
    ("base", 30, "completo", "Base: 30 nodos, grafo completo", "tab:blue"),
    
    ("escenario1", 60, "completo", "Escenario 1: 60 nodos, grafo completo", "tab:orange"),
    
    ("escenario2", 30, "anillo", "Escenario 2: 30 nodos, anillo", "tab:green"),
    ]



# Hasta qué ronda se dibuja: la misma que rondas_curvas en run_experimentos.py
ULTIMA_RONDA = 22


def leer_csv_resultados(ruta):

    filas = []

    with open(ruta, newline="") as archivo:

        lector = csv.DictReader(archivo)

        for fila in lector:

            filas.append(fila)

    return filas


def leer_csv_curvas(ruta):

    # Igual que leer_csv_resultados, pero para curvas.csv

    curvas = []

    with open(ruta, newline="") as archivo:

        lector = csv.DictReader(archivo)

        for fila in lector:

            curvas.append(fila)

    return curvas



def calc_datos_escenario(resultados,nombre,n):

    numero_de_ejecuciones = 0

    numero_que_llegan = 0

    suma_de_rondas = 0

    suma_de_mensajes = 0

    semillas_que_no_llegan = []

    rondas_limite = ""

    for fila in resultados:

        if fila["escenario"] == nombre:

            numero_de_ejecuciones += 1

            # El límite de rondas es el mismo en todas las ejecuciones del escenario
            rondas_limite = fila["rondas_maximas"]


            if fila["llega_90"] == "True":

                    numero_que_llegan += 1

                    suma_de_rondas = suma_de_rondas + int(fila["rondas_90"])

                    suma_de_mensajes = suma_de_mensajes + int(fila["mensajes_90"])

            else:

                semillas_que_no_llegan.append(fila["semilla"])


    # Si ninguna ejecución llega al 90 % no hay media (no se puede dividir entre 0)

    media_de_rondas = None

    media_de_mensajes = None

    mensajes_por_nodo = None

    if numero_que_llegan > 0:

        media_de_rondas = suma_de_rondas / numero_que_llegan

        media_de_mensajes = suma_de_mensajes / numero_que_llegan

        mensajes_por_nodo = media_de_mensajes / n


    return (numero_de_ejecuciones, numero_que_llegan, media_de_rondas,
            media_de_mensajes, mensajes_por_nodo, semillas_que_no_llegan,
            rondas_limite
           )





# crear_tabla : generado con IA

def crear_tabla(resultados):

    lineas = []

    lineas.append("| Escenario | Rondas límite | Llegan al 90 % | Rondas hasta el 90 % (media) "
                  "| Mensajes hasta el 90 % (media) | Mensajes por nodo | Semillas que no llegan |")
    lineas.append("|---|---|---|---|---|---|---|")

    for nombre, n, topologia, texto, color in ESCENARIOS:
        datos = calc_datos_escenario(resultados, nombre, n)
        numero_de_ejecuciones = datos[0]
        numero_que_llegan = datos[1]
        media_de_rondas = datos[2]
        media_de_mensajes = datos[3]
        mensajes_por_nodo = datos[4]
        semillas_que_no_llegan = datos[5]
        rondas_limite = datos[6]

        # Las semillas que no llegan, separadas por comas (o "ninguna")
        texto_semillas = ""
        for semilla in semillas_que_no_llegan:
            if texto_semillas == "":
                texto_semillas = semilla
            else:
                texto_semillas = texto_semillas + ", " + semilla
        if texto_semillas == "":
            texto_semillas = "ninguna"
        if len(semillas_que_no_llegan) == numero_de_ejecuciones:
            texto_semillas = "todas"

        # Si ninguna llega al 90 %, en las medias se pone "-"
        if numero_que_llegan == 0:
            texto_rondas = "-"
            texto_mensajes = "-"
            texto_por_nodo = "-"
        else:
            texto_rondas = str(round(media_de_rondas, 2))
            texto_mensajes = str(round(media_de_mensajes, 1))
            texto_por_nodo = str(round(mensajes_por_nodo, 2))

        linea = (f"| {texto} "
                 f"| {rondas_limite} "
                 f"| {numero_que_llegan}/{numero_de_ejecuciones} "
                 f"| {texto_rondas} "
                 f"| {texto_mensajes} "
                 f"| {texto_por_nodo} "
                 f"| {texto_semillas} |")
        lineas.append(linea)

    # Mostrar la tabla en la terminal y guardarla en un archivo
    with open(ARCHIVO_TABLA, "w", encoding="utf-8") as archivo:
        for linea in lineas:
            print(linea)
            archivo.write(linea + "\n")
    print("Tabla guardada en", ARCHIVO_TABLA)




 # Para cada ronda: % medio de nodos informados en las 30 ejecuciones.

def curva_simulacion(curvas, nombre, n):

    porcentajes = []

    for ronda in range(0, ULTIMA_RONDA + 1):

        suma_informados = 0

        numero_de_ejecuciones = 0

        for fila in curvas:

            if fila["escenario"] == nombre and int(fila["ronda"]) == ronda:

                suma_informados += int(fila["informados"])

                numero_de_ejecuciones += 1

        media_informados = suma_informados / numero_de_ejecuciones

        porcentaje_informados = media_informados / n * 100

        porcentajes.append(porcentaje_informados)
    
    return porcentajes






def curva_teorica(n):

    porcentajes = []

    mu = (n-1) / n

    for ronda in range(0, ULTIMA_RONDA + 1):

            # mu' = mu * mu * e^-(1-mu), con mu = fraccion SIN informar.

            porcentaje_informados = (1 - mu) * 100

            porcentajes.append(porcentaje_informados)

            mu = mu * mu * math.exp(-(1 - mu)) 

    return porcentajes


def curva_teorica_anillo(n):

    porcentajes = []

    for ronda in range(0, ULTIMA_RONDA + 1):

        informados = 1 + 1.5 * ronda

        if informados > n:

            informados = n

        porcentaje_informados = informados / n * 100

        porcentajes.append(porcentaje_informados)

    return porcentajes





def crear_grafica(curvas):
    rondas = []
    for ronda in range(0, ULTIMA_RONDA + 1):
        rondas.append(ronda)

    plt.figure(figsize=(8, 5))

    for nombre, n, topologia, texto, color in ESCENARIOS:
        simulacion = curva_simulacion(curvas, nombre, n)
        if topologia == "completo":
            teoria = curva_teorica(n)
        else:
            teoria = curva_teorica_anillo(n)

        plt.plot(rondas, simulacion, color=color, marker="o", markersize=3,
                 label=texto + " (simulación)")
        plt.plot(rondas, teoria, color=color, linestyle="--",
                 label=texto + " (teoría)")

    plt.axhline(90, color="gray", linestyle=":", label="Umbral del 90 %")

    plt.title("Push-pull gossip: nodos informados en cada ronda")
    plt.xlabel("Ronda")
    plt.ylabel("Nodos informados (%)")
    plt.xlim(0, ULTIMA_RONDA)
    plt.ylim(0, 105)
    plt.xticks(rondas)
    plt.grid(alpha=0.3)
    plt.legend(fontsize=8)
    plt.tight_layout()

    ARCHIVO_GRAFICA.parent.mkdir(exist_ok=True)
    plt.savefig(ARCHIVO_GRAFICA, dpi=150)
    plt.close()
    print("Gráfica guardada en", ARCHIVO_GRAFICA)




def main():

    resultados = leer_csv_resultados(ARCHIVO_RESULTADOS)

    curvas = leer_csv_curvas(ARCHIVO_CURVAS)

    crear_tabla(resultados)

    crear_grafica(curvas)

main()










