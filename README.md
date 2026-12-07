# Mapa colaborativo de cortes de luz

Trabajo final de IoT (INCADE, Taller IoT A, 2026).

Sistema que detecta cortes de luz en un barrio, los muestra en un mapa en tiempo real, guarda cuándo empezó y cuánto duró cada corte y avisa por Telegram. Todo corre en una notebook con un solo comando; los dispositivos son simulados.

## El problema

En verano los cortes de luz son frecuentes y nadie tiene un registro confiable de cuándo empezaron, cuánto duraron ni qué cuadras afectaron.

- **Quién lo tiene:** vecinos y comercios (una carnicería que pierde mercadería) y personas con equipos médicos en casa.
- **Por qué importa:** sin datos, reclamar a la distribuidora es difícil, y cada vecino se entera solo de su propio corte.
- **Por qué IoT:** un dispositivo enchufado en cada casa avisa solo cuando se queda sin energía. Juntando los avisos de muchas casas se arma el mapa del barrio y un historial con fecha y duración de cada corte, sin que nadie reporte nada a mano.

## Cómo funciona

La clave es el **Last Will de MQTT**. Cada dispositivo, al conectarse al broker, le deja un mensaje de "me quedé sin luz". Si el dispositivo desaparece sin despedirse, el broker publica ese mensaje en su nombre. No hace falta ningún sensor: la ausencia de señal es el dato.

```mermaid
flowchart LR
    C["Casas (20)<br/>Python o ESP8266"] -- "MQTT barrio/casaNN/estado" --> M[Mosquitto]
    M -- suscripción --> N[Node-RED]
    N -- "registrar_estado()" --> P[(PostgreSQL)]
    N -- "HTTP webhook" --> K[Make]
    K --> T[Telegram]
    P --> G[Grafana: mapa e historial]
    D[Dashboard de Node-RED<br/>botones de la demo] -- simulador/control --> C
```

1. Cada casa publica `con_luz` al conectarse y cada 5 segundos (topic `barrio/<casa>/estado`, con retain).
2. Si se corta la luz, el broker publica `sin_luz` por ella (Last Will).
3. Node-RED llama a la función SQL `registrar_estado()`, que abre o cierra el corte y calcula la duración. Devuelve si hubo un cambio real, así no se alerta dos veces por el mismo corte.
4. Si hubo cambio, Node-RED muestra una alerta en el dashboard y llama por HTTP al webhook de Make, que manda el mensaje a Telegram.
5. Grafana lee PostgreSQL y muestra el mapa, el historial y las métricas.

## Cumplimiento de los criterios

| Criterio | Cómo se cumple |
| --- | --- |
| Problema a resolver | Cortes de luz sin registro (ver arriba) |
| Herramienta de automatización | Node-RED (lógica y dashboard) y Make (alerta a Telegram) |
| Dispositivos y datos | Simulados con un script de Python; el mismo protocolo sirve para un ESP8266 real |
| Base de datos | PostgreSQL (`postgres/init.sql`) |
| Protocolo | MQTT (casas, broker, Node-RED) y HTTP (webhook a Make) |
| Visualización | Grafana (mapa, historial, métricas) y dashboard de Node-RED |

## Cómo correrlo

Requisitos: Docker Desktop.

```bash
docker compose up -d --build
```

| Servicio | URL |
| --- | --- |
| Dashboard de Node-RED (botones de la demo) | http://localhost:1880/ui |
| Editor de Node-RED | http://localhost:1880 |
| Grafana (mapa e historial, entra sin usuario) | http://localhost:3001 |
| PostgreSQL | `localhost:5432`, usuario/clave/base `cortes` |
| MQTT | `localhost:1883` |

## Alerta por Make y Telegram (opcional)

Node-RED envía un POST HTTP en JSON a la URL definida en la variable `MAKE_WEBHOOK_URL` (archivo `.env`, ver `.env.example`). En Make, el escenario se compone de un módulo **Webhooks > Custom webhook** seguido de **Telegram Bot > Send a Text Message or a Reply**, con el campo `texto` del webhook como mensaje.

Campos del JSON: `evento` (`corte` o `restablecido`), `casa`, `nombre`, `manzana`, `duracion_min`, `texto` y `fecha`. Si la variable está vacía, el sistema funciona igual y la alerta se muestra en el dashboard de Node-RED.

## Demostración

1. El mapa de Grafana muestra las 20 casas con luz.
2. Desde el dashboard de Node-RED se corta la luz de una manzana: las casas pasan a rojo, aparece la alerta en pantalla y llega el mensaje por Telegram.
3. Al volver la luz, las casas vuelven a verde y el corte queda registrado en la base con su duración.
4. El historial y los acumulados se consultan en Grafana o directamente en PostgreSQL (`SELECT * FROM cortes ORDER BY inicio DESC;`).

## Estructura

```
docker-compose.yml        Mosquitto, PostgreSQL, Node-RED, Grafana y simulador
mosquitto/                configuración del broker
postgres/init.sql         tablas casas y cortes, 20 casas de ejemplo, función registrar_estado()
nodered/                  Dockerfile (nodos de Postgres y dashboard) y flows.json
simulador/simulador.py    20 casas virtuales que publican por MQTT con Last Will
grafana/                  datasource y dashboard cargados automáticamente
```

## Base de datos

- `casas`: id (coincide con el topic MQTT), nombre, manzana, lat, lon, estado_actual, ultimo_reporte.
- `cortes`: id, casa_id, inicio, fin (vacío mientras dura), duracion_min.
- Un índice único impide tener dos cortes abiertos para la misma casa.

## Hardware real (opcional)

El simulador hace lo mismo que haría un ESP8266: conectarse con un Last Will en `barrio/<casa>/estado`, publicar `con_luz` y repetirlo cada 5 segundos. Con un ESP real enchufado a una zapatilla, apagarla produce un corte físico; el broker lo detecta en unos 7 segundos por el keepalive de 5 s.

## Autoría

Nuria Graef y Santiago Moglia. Taller IoT A, INCADE.
