"""
monitor.py - Observador externo del prototipo.

NO forma parte del algoritmo. Las RSUs le avisan de lo que pasa, pero nunca
le preguntan nada ni deciden según lo que diga. Si el monitor no está, el
gossip funciona igual. Es como la lista 'history' de la simulación: una vista
desde fuera que el algoritmo no usa.

Avisos que recibe (POST /aviso):

    {"tipo": "informada", "rsu": "rsu-4", "alert_id": "hazard-...", "de": "rsu-7", "t": 1734.52, ...}
    {"tipo": "envio",     "rsu": "rsu-4", "como": "push", "cantidad": 1, "t": 1735.01}

Para leer todo lo que ha recibido: GET /avisos

Uso (normalmente lo lanza demo.py):

    python monitor.py <total_rsus>
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from config import PUERTO_MONITOR


# =====================================================================
# 1. CONFIGURACIÓN (la común está en config.py)
# =====================================================================

if len(sys.argv) != 2:
    print("Uso: python monitor.py <total_rsus>")
    sys.exit(1)

total_rsus = int(sys.argv[1])


# =====================================================================
# 2. LO QUE VA APUNTANDO EL MONITOR
# =====================================================================

avisos = []             # todos los avisos recibidos, tal cual llegan
instante_inicial = {}   # alert_id -> momento en que la primera RSU la conoció
ronda_inicial = {}      # alert_id -> ronda (del reloj) en que la primera RSU la conoció
informadas = {}         # alert_id -> lista de RSUs que ya la conocen
mensajes_totales = 0    # suma de todas las alertas transmitidas

# Varias RSUs pueden avisar a la vez: el candado evita que se mezclen
candado = threading.Lock()


def escribir(texto):
    print("[monitor] " + texto, flush=True)


def procesar_aviso(aviso):
    """Guarda un aviso y, si es de una RSU recién informada, lo muestra."""
    global mensajes_totales

    with candado:
        avisos.append(aviso)

        if aviso["tipo"] == "envio":
            mensajes_totales = mensajes_totales + aviso["cantidad"]

        if aviso["tipo"] == "informada":
            alert_id = aviso["alert_id"]

            # La primera RSU que conoce la alerta marca el instante cero y la ronda cero
            if alert_id not in instante_inicial:
                instante_inicial[alert_id] = aviso["t"]
                ronda_inicial[alert_id] = aviso["ronda"]
                informadas[alert_id] = []

            informadas[alert_id].append(aviso["rsu"])

            # En qué ronda se ha enterado: su ronda del reloj menos la ronda cero.
            # Como todas las RSUs usan la misma ronda (la del reloj), sale un número entero.
            ronda = aviso["ronda"] - ronda_inicial[alert_id]
            segundos = aviso["t"] - instante_inicial[alert_id]
            cuantas = len(informadas[alert_id])

            # rjust rellena con espacios por la izquierda para que se alineen las columnas
            texto = ("ronda " + str(ronda).rjust(2)
                     + " (" + str(round(segundos, 1)).rjust(4) + " s)"
                     + " | " + aviso["rsu"].rjust(6) + " informada por " + aviso["de"].rjust(6)
                     + " | " + str(cuantas) + "/" + str(total_rsus) + " RSUs"
                     + " | mensajes hasta ahora: " + str(mensajes_totales))
            escribir(texto)

            if cuantas == total_rsus:
                escribir("TODAS las RSUs conocen " + alert_id + " (ronda " + str(ronda) + ")")


# =====================================================================
# 3. SERVIDOR HTTP
# =====================================================================

class ManejadorHTTP(BaseHTTPRequestHandler):

    def responder_json(self, datos, codigo=200):
        cuerpo = json.dumps(datos).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, formato, *argumentos):
        pass   # no imprimir cada petición

    def do_POST(self):
        if self.path == "/aviso":
            # Leo el cuerpo de la petición y lo convierto en diccionario
            longitud = int(self.headers["Content-Length"])
            cuerpo = self.rfile.read(longitud)
            aviso = json.loads(cuerpo.decode("utf-8"))
            procesar_aviso(aviso)
            self.responder_json({"ok": True})
        else:
            self.responder_json({"error": "ruta desconocida"}, 404)

    def do_GET(self):
        if self.path == "/avisos":
            # Hago una copia de la lista con el candado cogido,
            # para que no cambie mientras la envío
            with candado:
                copia = list(avisos)
            self.responder_json(copia)
        else:
            self.responder_json({"error": "ruta desconocida"}, 404)


def main():
    # Las 10 RSUs hacen su ronda a la vez y avisan al monitor casi en el mismo instante.
    # Por defecto el servidor solo deja 5 conexiones en espera y rechaza el resto:
    # subimos ese límite para que no se pierda ningún aviso.
    ThreadingHTTPServer.request_queue_size = 100
    servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO_MONITOR), ManejadorHTTP)
    escribir("Escuchando en el puerto " + str(PUERTO_MONITOR) + " (" + str(total_rsus) + " RSUs)")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
