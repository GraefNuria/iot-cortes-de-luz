"""
Simulador de casas del barrio.

Cada casa es un cliente MQTT igual al que correria dentro de un ESP8266:
  - Al conectarse deja registrado un "Last Will": si se desconecta sin avisar,
    el broker publica por ella 'sin_luz'.
  - Publica 'con_luz' al conectarse y cada INTERVALO segundos.

Control (desde el dashboard de Node-RED o con mosquitto_pub), topic simulador/control:
  {"accion": "cortar",  "manzana": "B"}      corta todas las casas de la manzana B
  {"accion": "cortar",  "casa": "casa07"}    corta una casa
  {"accion": "volver",  "manzana": "B"}      vuelve la luz
  {"accion": "volver",  "todas": true}
"""
import json
import os
import threading
import time

import paho.mqtt.client as mqtt

HOST = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
CANTIDAD = int(os.getenv("CANTIDAD_CASAS", "20"))
KEEPALIVE = int(os.getenv("KEEPALIVE", "5"))      # con 5s el broker detecta el corte en ~7s
INTERVALO = int(os.getenv("INTERVALO", "5"))
CASAS_POR_MANZANA = 5


class Casa:
    def __init__(self, n):
        self.id = f"casa{n:02d}"
        self.manzana = chr(65 + (n - 1) // CASAS_POR_MANZANA)
        self.topic = f"barrio/{self.id}/estado"
        self.client = None
        self.con_luz = False
        self.lock = threading.Lock()  # evita que un latido se cruce con un corte

    def _nuevo_cliente(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim-{self.id}")
        # Last Will: si el cliente muere sin avisar, el broker publica esto.
        c.will_set(self.topic, "sin_luz", qos=1, retain=True)
        return c

    def volver_la_luz(self):
        with self.lock:
            if self.con_luz:
                return
            self.client = self._nuevo_cliente()
            self.client.connect(HOST, PORT, keepalive=KEEPALIVE)
            self.client.loop_start()
            self.client.publish(self.topic, "con_luz", qos=1, retain=True)
            self.con_luz = True

    def cortar_la_luz(self):
        """Corte abrupto: se cierra el socket sin enviar DISCONNECT (como un ESP sin corriente)."""
        with self.lock:
            if not self.con_luz:
                return
            self.con_luz = False
            sock = self.client.socket()
            self.client.loop_stop()
            if sock is not None:
                sock.close()

    def latido(self):
        with self.lock:
            if self.con_luz:
                self.client.publish(self.topic, "con_luz", qos=0, retain=True)


casas = {f"casa{n:02d}": Casa(n) for n in range(1, CANTIDAD + 1)}


def seleccionar(cmd):
    if cmd.get("todas"):
        return list(casas.values())
    if "casa" in cmd:
        return [casas[cmd["casa"]]] if cmd["casa"] in casas else []
    if "manzana" in cmd:
        return [c for c in casas.values() if c.manzana == str(cmd["manzana"]).upper()]
    return []


def on_message(client, userdata, msg):
    try:
        cmd = json.loads(msg.payload.decode())
    except ValueError:
        return
    objetivo = seleccionar(cmd)
    accion = cmd.get("accion")
    print(f"[control] {accion} -> {[c.id for c in objetivo]}", flush=True)
    # en paralelo: detener el hilo de cada cliente tarda ~0.1 s y asi no se acumula
    accion_casa = {"cortar": Casa.cortar_la_luz, "volver": Casa.volver_la_luz}.get(accion)
    if accion_casa is None:
        return
    hilos = [threading.Thread(target=accion_casa, args=(c,)) for c in objetivo]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()


def conectar_control():
    ctl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-control")
    ctl.on_message = on_message
    ctl.on_connect = lambda c, u, f, rc, p=None: c.subscribe("simulador/control", qos=1)
    while True:
        try:
            ctl.connect(HOST, PORT, keepalive=30)
            break
        except OSError:
            print("esperando al broker MQTT...", flush=True)
            time.sleep(2)
    ctl.loop_start()
    return ctl


def main():
    conectar_control()
    for c in casas.values():
        c.volver_la_luz()
    print(f"{len(casas)} casas con luz. Escuchando simulador/control", flush=True)
    while True:
        time.sleep(INTERVALO)
        for c in casas.values():
            c.latido()


if __name__ == "__main__":
    main()
