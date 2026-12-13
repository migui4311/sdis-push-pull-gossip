"""
rsu.py - Una RSU (unidad de carretera) que difunde alertas con push-pull gossip.

Cada RSU es un programa independiente con su propio servidor HTTP.
Cada PERIODO segundos hace una ronda, y todas la hacen A LA VEZ porque se guían
por el reloj (ver ronda_global): están coordinadas sin hablar entre ellas.

    L1. elige otra RSU al azar (grafo completo: cualquiera menos ella misma)
    L2. push: le envía sus alertas activas          (POST /gossip)
    L3. pull: la otra RSU le contesta con las suyas  (en la respuesta)
    L4. las alertas nuevas se guardan y se entregan a sus coches una sola vez

Para parar se usa la regla de edad: una alerta se reenvía mientras su edad
(rondas desde que se creó) sea menor que T_MAX. La edad se calcula con la hora
de creación de la alerta, que viaja con ella (las RSUs reales tienen el reloj
sincronizado por GPS; aquí todas usan el reloj del mismo ordenador).

Uso (normalmente lo lanza demo.py):

    python rsu.py <numero> <total_rsus> <semilla>

    ejemplo: python rsu.py 3 10 1   ->  rsu-3 de 10, escucha en el puerto 8083
"""

import json
import random
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from config import PUERTO_BASE, PUERTO_MONITOR, PERIODO, calcular_t_max



# 1. CONFIGURACIÓN (la común está en config.py)


TIEMPO_MAXIMO_LLAMADA = 0.5   # si la otra RSU no contesta en 0,5 s, la llamada falla
COCHES_POR_RSU = 3



# 2. QUIÉN SOY (lo leo de la línea de comandos)


if len(sys.argv) != 4:
    print("Uso: python rsu.py <numero> <total_rsus> <semilla>")
    sys.exit(1)

numero = int(sys.argv[1])
total_rsus = int(sys.argv[2])
semilla = int(sys.argv[3])

MI_NOMBRE = "rsu-" + str(numero)
MI_PUERTO = PUERTO_BASE + numero
URL_MONITOR = "http://127.0.0.1:" + str(PUERTO_MONITOR) + "/aviso"

# Regla de edad: una alerta deja de enviarse cuando su edad llega a T_MAX (6 con 10 RSUs)
T_MAX = calcular_t_max(total_rsus)

# Generador de números aleatorios propio de esta RSU
# (cada RSU tiene una semilla distinta para que no elijan todas lo mismo)
generador = random.Random(semilla * 1000 + numero)

# Las otras RSUs a las que puedo llamar (grafo completo: todas menos yo)
otras_rsus = []
for otra in range(1, total_rsus + 1):
    if otra != numero:
        otras_rsus.append(otra)

# Mis coches simulados: rsu-1 tiene veh-1, veh-2 y veh-3; rsu-2 tiene veh-4, veh-5 y veh-6; ...
mis_coches = []
for i in range(COCHES_POR_RSU):
    numero_coche = (numero - 1) * COCHES_POR_RSU + i + 1
    mis_coches.append("veh-" + str(numero_coche))



# 3. ESTADO DE LA RSU


# Todas las alertas que conozco.
#   clave: alert_id
#   valor: {"alerta": {...}, "creada": 1734.52, "ronda_aprendida": 3}
#          "creada" es la hora (en segundos) a la que la RSU de origen creó la alerta
alertas = {}

ronda_actual = 0          # la ronda en la que estoy (la del reloj, ver ronda_global)
mensajes_enviados = 0     # alertas que he transmitido yo (en push y en pull)
llamadas_fallidas = 0     # llamadas en las que la otra RSU no contestó

# Dos hilos tocan este estado a la vez: el de las rondas y el del servidor HTTP.
# El candado hace que solo uno lo toque cada vez.
candado = threading.Lock()



# 4. FUNCIONES DE AYUDA


def escribir(texto):
    """Imprime una línea con la hora y el nombre de la RSU."""
    hora = time.strftime("%H:%M:%S")
    print("[" + hora + "] [" + MI_NOMBRE + "] " + texto, flush=True)


def enviar_post(url, datos):
    """Envía 'datos' en JSON por POST.
    Devuelve la respuesta (un diccionario) o None si algo falla."""
    cuerpo = json.dumps(datos).encode("utf-8")
    peticion = urllib.request.Request(url, data=cuerpo, method="POST")
    peticion.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_MAXIMO_LLAMADA) as respuesta:
            texto = respuesta.read().decode("utf-8")
            return json.loads(texto)
    except Exception:
        # La otra parte no está, tarda demasiado o contesta algo raro
        return None


def avisar_monitor(datos):
    """Le cuenta algo al observador.
    Si el monitor no está, no pasa nada: el gossip sigue igual."""
    datos["rsu"] = MI_NOMBRE
    datos["t"] = time.time()
    enviar_post(URL_MONITOR, datos)


def ronda_global():
    """Número de ronda común a todas las RSUs, sacado del reloj.
    Es cuántos periodos han pasado desde el 1/1/1970 (lo que cuenta time.time()).
    Como todas las RSUs miran el mismo reloj, en el mismo instante todas obtienen
    el mismo número. En RSUs reales el reloj común lo da el GPS."""
    return int(time.time() / PERIODO)


def calcular_edad(datos_alerta):
    """Edad de una alerta = rondas enteras que han pasado desde que se creó."""
    segundos = time.time() - datos_alerta["creada"]
    return int(segundos / PERIODO)


def es_enviable(datos_alerta):
    """Decide si puedo enviar esta alerta en la ronda actual."""
    # Regla de edad: cuando llega a T_MAX, deja de enviarse
    if calcular_edad(datos_alerta) >= T_MAX:
        return False
    # Lo nuevo espera una ronda: solo envío lo que aprendí en una ronda ANTERIOR
    # (se compara con la ronda del reloj, que es la misma para todas las RSUs)
    if datos_alerta["ronda_aprendida"] >= ronda_global():
        return False # mira que no lo haya aprendido en esta misma ronda
    return True


def alertas_para_enviar():
    """Lista de mis alertas activas, en el formato que viaja por la red.
    Hay que llamarla con el candado cogido."""
    lista = []
    for alert_id in alertas:
        datos_alerta = alertas[alert_id]
        if es_enviable(datos_alerta):
            lista.append({"alerta": datos_alerta["alerta"], "creada": datos_alerta["creada"]})
    return lista


def entregar_a_mis_coches(alerta):
    """En el V2X real se publicaría por MQTT en v2x/rsu-N/alerts.
    Aquí los coches están simulados: solo se escribe en el log."""
    for coche in mis_coches:
        escribir("   -> " + coche + " recibe " + alerta["alert_id"]
                 + " (" + alerta["rule"] + " en " + alerta["location"] + ")")


def guardar_alerta(alerta, creada, de_quien):
    """L4: guarda una alerta que me ha llegado.
    Si es nueva, se la entrego a mis coches y aviso al monitor.
    Si ya la conocía, no hago nada (es un mensaje redundante)."""
    alert_id = alerta["alert_id"]
    es_nueva = False
    edad = 0
    ronda_en_que_la_aprendi = 0

    with candado:
        if alert_id not in alertas:
            # Es nueva: la guardo y apunto en qué ronda (la del reloj) la aprendí
            ronda_en_que_la_aprendi = ronda_global()
            alertas[alert_id] = {"alerta": alerta, "creada": creada, "ronda_aprendida": ronda_en_que_la_aprendi}
            es_nueva = True
            edad = calcular_edad(alertas[alert_id])

    # Lo que va por la red se hace fuera del candado,
    # para no bloquear al otro hilo mientras espero
    if es_nueva:
        escribir("Nueva alerta " + alert_id + " (me la dio " + de_quien + ", edad " + str(edad) + ")")
        entregar_a_mis_coches(alerta)
        avisar_monitor({
            "tipo": "informada",
            "alert_id": alert_id,
            "de": de_quien,
            "ronda": ronda_en_que_la_aprendi,
        })


# =====================================================================
# 5. UNA RONDA DEL ALGORITMO (L1, L2 y L3)
# =====================================================================

def hacer_una_ronda():
    global ronda_actual, mensajes_enviados, llamadas_fallidas

    # Empieza la ronda: apunto qué ronda es (según el reloj) y hago la "foto"
    # de lo que puedo enviar en esta ronda
    with candado:
        ronda_actual = ronda_global()
        para_enviar = alertas_para_enviar()

    # L1: elijo una compañera al azar
    companera = generador.choice(otras_rsus)
    url = "http://127.0.0.1:" + str(PUERTO_BASE + companera) + "/gossip"

    # L2 (push): le envío mis alertas activas.
    # La respuesta trae lo que ella me manda (L3, pull).
    peticion = {"de": MI_NOMBRE, "alertas": para_enviar}
    respuesta = enviar_post(url, peticion)

    if respuesta is None:
        # No contestó: la llamada se pierde y sigo (no se reintenta en esta ronda)
        with candado:
            llamadas_fallidas = llamadas_fallidas + 1
        escribir("La llamada a rsu-" + str(companera) + " ha fallado")
    else:
        # Cuento los mensajes de mi push (cada alerta enviada es un mensaje)
        if len(para_enviar) > 0:
            with candado:
                mensajes_enviados = mensajes_enviados + len(para_enviar)
            avisar_monitor({"tipo": "envio", "como": "push", "cantidad": len(para_enviar)})

        # L3 (pull): guardo lo que me ha devuelto la compañera
        for item in respuesta["alertas"]:
            guardar_alerta(item["alerta"], item["creada"], "rsu-" + str(companera))


# =====================================================================
# 6. SERVIDOR HTTP (lo que pasa cuando otra RSU o un coche me llama)
# =====================================================================

class ManejadorHTTP(BaseHTTPRequestHandler):

    # ---------- utilidades ----------

    def leer_json(self):
        """Lee el cuerpo de la petición y lo convierte en diccionario."""
        longitud = int(self.headers["Content-Length"])
        cuerpo = self.rfile.read(longitud)
        return json.loads(cuerpo.decode("utf-8"))

    def responder_json(self, datos, codigo=200):
        """Contesta con 'datos' en JSON."""
        cuerpo = json.dumps(datos).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, formato, *argumentos):
        """Por defecto se imprime cada petición; lo desactivo para que el log se lea bien."""
        pass

    # ---------- rutas ----------

    def do_POST(self):
        if self.path == "/gossip":
            self.atender_gossip()
        elif self.path == "/evento":
            self.atender_evento()
        else:
            self.responder_json({"error": "ruta desconocida"}, 404)

    def do_GET(self):
        if self.path == "/estado":
            self.atender_estado()
        else:
            self.responder_json({"error": "ruta desconocida"}, 404)

    # ---------- POST /gossip: otra RSU me ha llamado ----------

    def atender_gossip(self):
        global mensajes_enviados

        peticion = self.leer_json()
        quien_llama = peticion["de"]

        # L3 (pull): preparo MIS alertas activas para devolvérselas
        with candado:
            para_devolver = alertas_para_enviar()
            mensajes_enviados = mensajes_enviados + len(para_devolver)

        # Contesto cuanto antes, para que la otra RSU no espere
        self.responder_json({"de": MI_NOMBRE, "alertas": para_devolver})

        if len(para_devolver) > 0:
            avisar_monitor({"tipo": "envio", "como": "pull", "cantidad": len(para_devolver)})

        # L2 (push): guardo las alertas que me ha traído
        for item in peticion["alertas"]:
            guardar_alerta(item["alerta"], item["creada"], quien_llama)

    # ---------- POST /evento: un coche me avisa de algo ----------

    def atender_evento(self):
        evento = self.leer_json()

        # Solo se difunden por gossip los peligros en la carretera
        if evento["event_type"] != "peligro_carretera":
            self.responder_json({"ok": False, "motivo": "solo se difunden los peligro_carretera"}, 400)
            return

        # Creo la alerta con el mismo formato que las del sistema V2X
        alerta = {
            "alert_id": "hazard-" + evento["event_id"],
            "event_id": evento["event_id"],
            "origin": MI_NOMBRE,
            "rule": "peligro_carretera",
            "location": evento["location"],
            "event_time": evento["event_time"],
        }

        escribir("El coche " + evento["source_id"] + " avisa de un peligro en " + evento["location"])
        self.responder_json({"ok": True, "alert_id": alerta["alert_id"]})

        # La alerta entra en el gossip ahora mismo (edad 0)
        guardar_alerta(alerta, time.time(), evento["source_id"])

    # ---------- GET /estado: para mirar la RSU desde el navegador ----------

    def atender_estado(self):
        with candado:
            lista = []
            for alert_id in alertas:
                lista.append({
                    "alert_id": alert_id,
                    "edad": calcular_edad(alertas[alert_id]),
                    "ronda_aprendida": alertas[alert_id]["ronda_aprendida"],
                })
            estado = {
                "rsu": MI_NOMBRE,
                "ronda": ronda_actual,
                "t_max": T_MAX,
                "alertas": lista,
                "mensajes_enviados": mensajes_enviados,
                "llamadas_fallidas": llamadas_fallidas,
            }
        self.responder_json(estado)


# =====================================================================
# 7. PROGRAMA PRINCIPAL
# =====================================================================

def main():
    # El servidor HTTP va en un hilo aparte, para poder atender llamadas
    # mientras el hilo principal hace las rondas
    # Como todas las RSUs hacen su ronda a la vez, pueden llegar varias llamadas en el
    # mismo instante. Por defecto el servidor solo deja 5 en espera y rechaza el resto:
    # subimos ese límite para que no se pierda ninguna.
    ThreadingHTTPServer.request_queue_size = 100
    servidor = ThreadingHTTPServer(("127.0.0.1", MI_PUERTO), ManejadorHTTP)
    hilo_servidor = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo_servidor.start()

    escribir("Arrancada en el puerto " + str(MI_PUERTO)
             + " | T_MAX = " + str(T_MAX)
             + " | coches: " + ", ".join(mis_coches))

    # Bucle de rondas: espero hasta que empiece la siguiente ronda del reloj
    # (el siguiente segundo exacto) y hago la ronda, para siempre.
    # Así TODAS las RSUs hacen su ronda a la vez, aunque arrancaran en momentos distintos.
    while True:
        # time.time() % PERIODO = cuánto ha pasado desde que empezó la ronda actual.
        # Ejemplo: si han pasado 0,30 s, espero 0,70 s hasta la siguiente.
        # Los 0,01 s de más son para despertar ya dentro de la ronda nueva, no justo en el borde.
        espera = PERIODO - (time.time() % PERIODO) + 0.01
        time.sleep(espera)
        hacer_una_ronda()


if __name__ == "__main__":
    main()
