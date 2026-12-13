"""
demo.py - Arranca el prototipo completo, inyecta un peligro y mide la difusión.

Uso (desde la carpeta gossip_trabajo):

    python v2x_local/demo.py        ->  5 repeticiones con 10 RSUs
    python v2x_local/demo.py 1      ->  una sola repetición (para enseñarlo en clase)

Qué hace en cada repetición:

    1. Arranca el monitor y las N RSUs, cada una en su propio proceso.
    2. Espera a que todas contesten.
    3. Hace de coche: envía un peligro_carretera a rsu-1 (POST /evento).
    4. Espera a que la alerta deje de circular (regla de edad).
    5. Pide al monitor lo que ha visto y calcula en qué ronda se enteró cada RSU,
       las rondas hasta el 90 % y el 100 % y los mensajes.
    6. Para todos los procesos.

Al final lo compara con la simulación de referencia y guarda dos CSV en results/.
"""

import csv
import json
import math
import random
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Para poder usar la implementación de referencia (igual que en scripts/ejemplo.py)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reference"))

from push_pull_gossip import spread, push_pull_with_age

from config import PUERTO_BASE, PUERTO_MONITOR, PERIODO, calcular_t_max


# =====================================================================
# 1. CONFIGURACIÓN (la común está en config.py)
# =====================================================================

N_RSUS = 10
REPETICIONES = 5
UMBRAL = 0.9                       # 90 % de RSUs informadas
TOLERANCIA = 0.05                  # segundos de margen al pasar tiempos a rondas
SEMILLAS_SIMULACION = range(1, 31)

# Si se pasa un número al ejecutar (python demo.py 1), cambia las repeticiones
if len(sys.argv) > 1:
    REPETICIONES = int(sys.argv[1])

# La misma regla de edad que usan las RSUs
T_MAX = calcular_t_max(N_RSUS)

CARPETA = Path(__file__).resolve().parent         # .../gossip_trabajo/v2x_local
CARPETA_LOGS = CARPETA / "logs"                    # un log por RSU
CARPETA_RESULTADOS = CARPETA.parent / "results"    # .../gossip_trabajo/results

URL_MONITOR = "http://127.0.0.1:" + str(PUERTO_MONITOR)


# =====================================================================
# 2. FUNCIONES PARA HABLAR CON LOS PROCESOS (HTTP)
# =====================================================================

def pedir_get(url):
    """Hace un GET y devuelve el JSON de la respuesta, o None si falla."""
    try:
        with urllib.request.urlopen(url, timeout=1) as respuesta:
            texto = respuesta.read().decode("utf-8")
            return json.loads(texto)
    except Exception:
        return None


def enviar_post(url, datos):
    """Hace un POST con 'datos' en JSON y devuelve la respuesta, o None si falla."""
    cuerpo = json.dumps(datos).encode("utf-8")
    peticion = urllib.request.Request(url, data=cuerpo, method="POST")
    peticion.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(peticion, timeout=1) as respuesta:
            texto = respuesta.read().decode("utf-8")
            return json.loads(texto)
    except Exception:
        return None


def esperar_a_que_conteste(url):
    """Prueba la URL cada 0,1 s durante 5 s como mucho. True si contesta."""
    for intento in range(50):
        if pedir_get(url) is not None:
            return True
        time.sleep(0.1)
    return False


def url_rsu(numero, ruta):
    return "http://127.0.0.1:" + str(PUERTO_BASE + numero) + ruta


# =====================================================================
# 3. ARRANCAR Y PARAR LOS PROCESOS
# =====================================================================

def arrancar_todo(semilla):
    """Arranca el monitor y las N RSUs. Devuelve los procesos y los archivos de log."""
    CARPETA_LOGS.mkdir(exist_ok=True)
    procesos = []
    archivos_log = []

    # El monitor escribe en esta misma consola, para verlo en directo.
    #   -X utf8: que use UTF-8 para escribir (tildes bien en Windows)
    #   -u:      que escriba al momento, sin guardarse el texto
    monitor = subprocess.Popen([sys.executable, "-X", "utf8", "-u",
                                str(CARPETA / "monitor.py"), str(N_RSUS)])
    procesos.append(monitor)

    if not esperar_a_que_conteste(URL_MONITOR + "/avisos"):
        print("AVISO: el monitor no contesta")

    # Cada RSU escribe en su propio archivo: v2x_local/logs/rsu-N.log
    for numero in range(1, N_RSUS + 1):
        ruta_log = CARPETA_LOGS / ("rsu-" + str(numero) + ".log")
        archivo_log = open(ruta_log, "w", encoding="utf-8")
        archivos_log.append(archivo_log)

        rsu = subprocess.Popen([sys.executable, "-X", "utf8", "-u",
                                str(CARPETA / "rsu.py"), str(numero), str(N_RSUS), str(semilla)],
                               stdout=archivo_log, stderr=subprocess.STDOUT)
        procesos.append(rsu)

    # Espero a que todas las RSUs contesten
    for numero in range(1, N_RSUS + 1):
        if not esperar_a_que_conteste(url_rsu(numero, "/estado")):
            print("AVISO: rsu-" + str(numero) + " no contesta")

    return procesos, archivos_log


def parar_todo(procesos, archivos_log):
    """Para todos los procesos y cierra los logs."""
    for proceso in procesos:
        proceso.terminate()
    for proceso in procesos:
        proceso.wait()
    for archivo in archivos_log:
        archivo.close()


# =====================================================================
# 4. HACER DE COCHE: INYECTAR UN PELIGRO EN rsu-1
# =====================================================================

def inyectar_peligro():
    """Envía a rsu-1 un evento con el mismo formato que los de coches.py en el V2X."""
    evento = {
        "event_id": str(uuid.uuid4()),
        "source_id": "veh-1",
        "rsu_id": "rsu-1",
        "event_type": "peligro_carretera",
        "event_time": datetime.now(timezone.utc).isoformat(),
        "location": "segmento_1",
        "payload": {"speed": 60, "position": 2, "density": 5},
    }
    return enviar_post(url_rsu(1, "/evento"), evento)


# =====================================================================
# 5. ANALIZAR LO QUE HA VISTO EL MONITOR
# =====================================================================

def analizar(avisos, alert_id, repeticion):
    """Calcula, a partir de los avisos, la ronda de cada RSU y el resumen de la repetición."""

    # 5.1 Separo los avisos: quién se enteró (solo la primera vez) y los envíos
    informadas = {}    # "rsu-4" -> aviso de "informada"
    envios = []
    for aviso in avisos:
        if aviso["tipo"] == "informada" and aviso["alert_id"] == alert_id:
            if aviso["rsu"] not in informadas:
                informadas[aviso["rsu"]] = aviso
        if aviso["tipo"] == "envio":
            envios.append(aviso)

    # 5.2 El instante cero es cuando rsu-1 recibió el peligro del coche
    t0 = informadas["rsu-1"]["t"]

    # 5.3 Ronda en que se enteró cada RSU = segundos desde t0 / periodo, redondeado hacia arriba.
    #     Le quito TOLERANCIA para que 2,003 s cuente como ronda 2 y no como ronda 3
    #     (los relojes de las RSUs van casi a la par y los avisos caen justo en el segundo)
    filas = []
    for numero in range(1, N_RSUS + 1):
        nombre = "rsu-" + str(numero)
        if nombre in informadas:
            segundos = informadas[nombre]["t"] - t0
            ronda = math.ceil((segundos - TOLERANCIA) / PERIODO)
            filas.append({"repeticion": repeticion, "rsu": nombre, "informada": True,
                          "ronda": ronda, "segundos": round(segundos, 3),
                          "de": informadas[nombre]["de"]})
        else:
            filas.append({"repeticion": repeticion, "rsu": nombre, "informada": False,
                          "ronda": "", "segundos": "", "de": ""})

    # 5.4 Curva de cobertura: cuántas RSUs conocen la alerta al final de cada ronda
    ultima_ronda = 0
    for fila in filas:
        if fila["informada"] and fila["ronda"] > ultima_ronda:
            ultima_ronda = fila["ronda"]

    curva = []
    for k in range(ultima_ronda + 1):
        cuantas = 0
        for fila in filas:
            if fila["informada"] and fila["ronda"] <= k:
                cuantas = cuantas + 1
        curva.append(cuantas)

    # 5.5 Rondas hasta el 90 % y hasta el 100 %
    rondas_90 = ""
    for k in range(len(curva)):
        if curva[k] >= UMBRAL * N_RSUS:
            rondas_90 = k
            break

    total_informadas = len(informadas)
    rondas_100 = ""
    if total_informadas == N_RSUS:
        rondas_100 = ultima_ronda

    # 5.6 Mensajes: todos, y los enviados hasta que se enteró la última RSU
    t_ultima = t0
    for nombre in informadas:
        if informadas[nombre]["t"] > t_ultima:
            t_ultima = informadas[nombre]["t"]

    mensajes_totales = 0
    mensajes_hasta_ultima = 0
    for envio in envios:
        mensajes_totales = mensajes_totales + envio["cantidad"]
        if envio["t"] <= t_ultima:
            mensajes_hasta_ultima = mensajes_hasta_ultima + envio["cantidad"]

    resumen = {
        "repeticion": repeticion,
        "n_rsus": N_RSUS,
        "t_max": T_MAX,
        "informadas": total_informadas,
        "rondas_90": rondas_90,
        "rondas_100": rondas_100,
        "mensajes_hasta_ultima": mensajes_hasta_ultima,
        "mensajes_totales": mensajes_totales,
        "mensajes_por_rsu": round(mensajes_totales / N_RSUS, 2),
        "curva": curva,
    }
    return resumen, filas


def imprimir_repeticion(resumen, filas):
    """Tabla de la repetición: cada RSU, en qué ronda se enteró y quién se lo dijo."""
    print()
    print("  RSU     | se enteró en la ronda | segundos | se lo dijo")
    print("  --------+-----------------------+----------+-----------")
    for fila in filas:
        # ljust / center / rjust rellenan con espacios para que las columnas cuadren
        if fila["informada"]:
            linea = ("  " + fila["rsu"].ljust(7)
                     + " | " + str(fila["ronda"]).center(21)
                     + " | " + str(round(fila["segundos"], 2)).rjust(8)
                     + " | " + fila["de"])
        else:
            linea = ("  " + fila["rsu"].ljust(7)
                     + " | " + "NO SE ENTERÓ".center(21)
                     + " | " + "".rjust(8)
                     + " |")
        print(linea)
    print()
    print("  Cobertura por ronda:", resumen["curva"])
    print("  Informadas:", resumen["informadas"], "de", N_RSUS,
          "| rondas hasta el 90 %:", resumen["rondas_90"],
          "| hasta el 100 %:", resumen["rondas_100"])
    print("  Mensajes hasta que se enteró la última:", resumen["mensajes_hasta_ultima"],
          "| totales (hasta que la alerta muere):", resumen["mensajes_totales"])


# =====================================================================
# 6. UNA REPETICIÓN COMPLETA
# =====================================================================

def una_repeticion(repeticion):
    print()
    print("=" * 70)
    print("Repetición", repeticion, "de", REPETICIONES)
    print("=" * 70)

    procesos, archivos_log = arrancar_todo(repeticion)
    avisos = None
    alert_id = None

    # try/finally: pase lo que pase (error o Ctrl+C), los procesos se paran
    try:
        respuesta = inyectar_peligro()
        if respuesta is None:
            print("ERROR: rsu-1 no ha contestado al evento")
        else:
            alert_id = respuesta["alert_id"]
            espera = (T_MAX + 3) * PERIODO
            print("[demo] veh-1 avisa de un peligro a rsu-1 ->", alert_id)
            print("[demo] Esperando", espera, "s a que la alerta deje de circular (T_MAX =", T_MAX, "rondas)")
            time.sleep(espera)
            avisos = pedir_get(URL_MONITOR + "/avisos")
    finally:
        parar_todo(procesos, archivos_log)

    if avisos is None:
        return None

    resumen, filas = analizar(avisos, alert_id, repeticion)
    imprimir_repeticion(resumen, filas)
    return resumen, filas


# =====================================================================
# 7. LA MISMA SITUACIÓN EN LA SIMULACIÓN DE REFERENCIA
# =====================================================================

def simulacion_de_referencia():
    """Media de 30 semillas con la implementación de referencia y el mismo número de nodos."""
    lista_rondas_90 = []
    lista_rondas_100 = []
    lista_informadas_edad = []
    lista_mensajes_edad = []

    for semilla in SEMILLAS_SIMULACION:
        # Sin regla de parada: hasta que todos lo saben
        rondas, mensajes, historia = spread(N_RSUS, "push-pull", random.Random(semilla))
        lista_rondas_100.append(rondas)
        for k in range(len(historia)):
            if historia[k] >= UMBRAL * N_RSUS:
                lista_rondas_90.append(k)
                break

        # Con la regla de edad, igual que el prototipo
        informadas, mensajes = push_pull_with_age(N_RSUS, random.Random(semilla), T_MAX)
        lista_informadas_edad.append(informadas)
        lista_mensajes_edad.append(mensajes)

    resultado = {
        "rondas_90": sum(lista_rondas_90) / len(lista_rondas_90),
        "rondas_100": sum(lista_rondas_100) / len(lista_rondas_100),
        "informadas": sum(lista_informadas_edad) / len(lista_informadas_edad),
        "mensajes_totales": sum(lista_mensajes_edad) / len(lista_mensajes_edad),
    }
    return resultado


# =====================================================================
# 8. GUARDAR LOS CSV
# =====================================================================

def guardar_csv(resumenes, todas_las_filas):
    CARPETA_RESULTADOS.mkdir(exist_ok=True)

    ruta_resumen = CARPETA_RESULTADOS / "v2x_local_resumen.csv"
    columnas = ["repeticion", "n_rsus", "t_max", "informadas", "rondas_90", "rondas_100",
                "mensajes_hasta_ultima", "mensajes_totales", "mensajes_por_rsu"]
    with open(ruta_resumen, "w", newline="", encoding="utf-8") as archivo:
        # extrasaction="ignore": el resumen también tiene "curva", que no va en el CSV
        escritor = csv.DictWriter(archivo, fieldnames=columnas, extrasaction="ignore")
        escritor.writeheader()
        for resumen in resumenes:
            escritor.writerow(resumen)

    ruta_detalle = CARPETA_RESULTADOS / "v2x_local_detalle.csv"
    columnas = ["repeticion", "rsu", "informada", "ronda", "segundos", "de"]
    with open(ruta_detalle, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas)
        escritor.writeheader()
        for fila in todas_las_filas:
            escritor.writerow(fila)

    print("Guardado:", ruta_resumen)
    print("Guardado:", ruta_detalle)


# =====================================================================
# 9. PROGRAMA PRINCIPAL
# =====================================================================

def media(resumenes, clave):
    """Media de una columna, sin contar las repeticiones donde está vacía."""
    valores = []
    for resumen in resumenes:
        if resumen[clave] != "":
            valores.append(resumen[clave])
    if len(valores) == 0:
        return None
    return sum(valores) / len(valores)


def a_texto(valor):
    """Número redondeado a 2 decimales como texto, o "-" si no hay valor."""
    if valor is None:
        return "-"
    return str(round(valor, 2))


def imprimir_fila(nombre, prototipo, simulacion):
    """Una fila de la tabla final, con las columnas alineadas."""
    print(nombre.ljust(32) + " | " + prototipo.rjust(10) + " | " + simulacion.rjust(10))


def main():
    print("Prototipo V2X local: push-pull gossip entre", N_RSUS, "RSUs (grafo completo)")
    print("Periodo de ronda:", PERIODO, "s | T_MAX =", T_MAX, "rondas |", REPETICIONES, "repeticiones")

    resumenes = []
    todas_las_filas = []
    for repeticion in range(1, REPETICIONES + 1):
        resultado = una_repeticion(repeticion)
        if resultado is not None:
            resumen, filas = resultado
            resumenes.append(resumen)
            for fila in filas:
                todas_las_filas.append(fila)

    if len(resumenes) == 0:
        print("No hay resultados.")
        return

    simulacion = simulacion_de_referencia()

    llegan_100 = 0
    for resumen in resumenes:
        if resumen["informadas"] == N_RSUS:
            llegan_100 = llegan_100 + 1

    print()
    print("=" * 70)
    print("RESUMEN:", N_RSUS, "RSUs, grafo completo, T_MAX =", T_MAX)
    print("=" * 70)
    imprimir_fila("", "prototipo", "simulación")
    imprimir_fila("Llegan al 100 %",
                  str(llegan_100) + "/" + str(len(resumenes)),
                  "")
    imprimir_fila("RSUs informadas (media)",
                  a_texto(media(resumenes, "informadas")),
                  a_texto(simulacion["informadas"]))
    imprimir_fila("Rondas hasta el 90 % (media)",
                  a_texto(media(resumenes, "rondas_90")),
                  a_texto(simulacion["rondas_90"]))
    imprimir_fila("Rondas hasta el 100 % (media)",
                  a_texto(media(resumenes, "rondas_100")),
                  a_texto(simulacion["rondas_100"]))
    imprimir_fila("Mensajes totales (media)",
                  a_texto(media(resumenes, "mensajes_totales")),
                  a_texto(simulacion["mensajes_totales"]))
    print()
    print("Simulación: implementación de referencia con", len(SEMILLAS_SIMULACION),
          "semillas (rondas: spread; informadas y mensajes: push_pull_with_age con el mismo T_MAX).")
    print()
    guardar_csv(resumenes, todas_las_filas)


if __name__ == "__main__":
    main()
