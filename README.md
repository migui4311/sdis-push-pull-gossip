


# Push–Pull Gossip: difusión de un aviso sin coordinador central

Trabajo 12 · Simulación de algoritmos distribuidos · Sistemas Distribuidos 2026-27

Grupo 10: Miguel Otero Costoya y Antonio Alejandro Nóbrega Artiles

**Pregunta:** ¿cómo afectan el tamaño de la red y la topología a la propagación de un aviso con push-pull gossip?

## Requisitos

- Python 3.10 o superior
- matplotlib: `python -m pip install matplotlib`

## Reproducir todo con un solo comando

Desde la carpeta del proyecto:

```
python reproducir.py
```

Ejecuta, en orden, `scripts/ejemplo.py`, `scripts/run_experimentos.py` y `scripts/tabla_grafica.py`.
Tarda unos segundos. Las semillas son fijas, así que siempre salen los mismos números.

## Estructura

```
reference/push_pull_gossip.py   implementación de referencia (sin modificar)

scripts/ejemplo.py              ejemplo correcto y validación

scripts/run_experimentos.py     3 escenarios × 30 semillas -> results/*.csv

scripts/tabla_grafica.py        tabla y gráfica a partir de los CSV

reproducir.py                   ejecuta los tres scripts

results/                        resultados.csv, curvas.csv, tabla_resultados.md

figures/                        grafica_comparacion.png
```

## Implementación de referencia

- `reference/push_pull_gossip.py`, del repositorio https://github.com/tamnd/algorithm
  (licencia MIT), commit `0e2d301`
- Es la implementación enlazada en el enunciado: https://algorithm.tamnd.com/push-pull-gossip/
- **No se ha modificado.** Nuestros scripts solo usan `spread()` (la simulación) y `cycle()` (el anillo).
- Supuestos del modelo (modelo de llamadas aleatorias, Karp et al., 2000): rondas síncronas;
  en cada ronda cada nodo llama a un compañero al azar (en el anillo, a uno de sus dos vecinos);
  lo que un nodo aprende en una ronda no lo reenvía hasta la siguiente; las llamadas no cuentan
  como mensaje; no hay pérdidas ni fallos.

## Ejemplo correcto (`scripts/ejemplo.py`)

- **n = 1024, semilla 7:** informados 1, 3, 10, 34, 94, 256, 585, 928, 1020, 1024 → 9 rondas y
  5857 mensajes, igual que la ejecución publicada por la referencia (validación).
- **n = 8, semilla 40:** 1 → 3 → 6 → 8 informados, 3 rondas y 16 mensajes (el ejemplo de la pizarra).
- **n = 1024, semilla 30, solo push:** 18 rondas, para comparar con push-pull.

## Experimentos

| Ajuste | Valor |
|---|---|
| Escenarios | Base: 30 nodos, grafo completo · Escenario 1: 60 nodos, grafo completo · Escenario 2: 30 nodos, anillo |
| Modo | push-pull |
| Nodo fuente | 0 |
| Semillas | 1 a 30 (30 ejecuciones por escenario) |
| Límite | 20 rondas |
| Umbral | 90 % de cobertura (27 de 30 nodos, 54 de 60) |

**Cómo se cuentan el tiempo y los mensajes**

- **Tiempo:** rondas simuladas, no tiempo real.
- **Mensajes:** transmisiones del aviso (RUMOR) por push y por pull, enviadas hasta la ronda en que
  se alcanza el 90 %. Las llamadas no cuentan. Enviados = entregados, porque no hay pérdidas.
- `spread()` solo devuelve el total de mensajes. Para contar los mensajes hasta el 90 %, se repite
  cada ejecución con la misma semilla y `max_rounds` igual a esa ronda: las rondas anteriores son idénticas.

**Comprobación de corrección**

- Se registra la cobertura en cada ronda (`results/curvas.csv`) y si cada ejecución llega al 90 %
  antes del límite (`results/resultados.csv`, columna `llega_90`).
- Se comprueba que la cobertura nunca baja (columna `nunca_baja`).

## Resultados

| Escenario | Llegan al 90 % | Rondas hasta el 90 % (media) | Mensajes hasta el 90 % (media) | Mensajes por nodo | Semillas que no llegan |
|---|---|---|---|---|---|
| Base: 30 nodos, grafo completo | 30/30 | 4.27 | 77.3 | 2.58 | ninguna |
| Escenario 1: 60 nodos, grafo completo | 30/30 | 5.0 | 157.7 | 2.63 | ninguna |
| Escenario 2: 30 nodos, anillo | 28/30 | 17.21 | 461.8 | 15.39 | 5, 7 |

![Gráfica de comparación](figures/grafica_comparacion.png)

Líneas continuas: media de las 30 ejecuciones. Líneas discontinuas: predicción teórica
(μ' = μ² · e^(−(1−μ)) en grafo completo; 1,5 nodos nuevos por ronda en anillo).

**Conclusión:** en una red bien conectada el tamaño apenas influye (duplicar n añade 0,73 rondas
y el coste por nodo no cambia), mientras que la topología lo domina todo (en anillo, 4 veces más
rondas, 6 veces más mensajes y 2 de las 30 ejecuciones no alcanzan el 90 % en 20 rondas).

## Propuesta V2X: prototipo local (`v2x_local/`)

Prototipo de la propuesta del informe: las RSUs se pasan las alertas de peligro entre ellas con
push-pull gossip, sin pasar por la nube. Todo es local (sin AWS ni Docker) y solo usa la librería
estándar de Python.

```
v2x_local/config.py    puertos, periodo de ronda y regla de edad (común a los tres)
v2x_local/rsu.py       una RSU: servidor HTTP propio y una ronda push-pull por segundo
v2x_local/monitor.py   observador externo: las RSUs le avisan, pero el algoritmo no lo usa
v2x_local/demo.py      arranca monitor + 10 RSUs, inyecta un peligro en rsu-1 y mide
```

Para ejecutarlo, desde la carpeta del proyecto:

```
python v2x_local/demo.py        # 5 repeticiones
python v2x_local/demo.py 1      # una sola, para enseñarlo
```

- Cada RSU escucha en `127.0.0.1:8081`, `8082`, ... y el monitor en `127.0.0.1:9000`.
- Una ronda: la RSU elige otra al azar (grafo completo) y le hace un `POST /gossip` con sus
  alertas activas (push); la respuesta trae las alertas activas de la otra (pull).
- Las alertas tienen el formato del sistema V2X (`alert_id`, `event_id`, `origin`, `rule`,
  `location`, `event_time`) y se entregan a 3 coches simulados por RSU (se ve en `v2x_local/logs/`).
- Regla de parada: regla de edad con `T_MAX = ceil(log3 n + log2 ln n) + 2` (6 rondas con 10 RSUs).
  La edad se calcula con la hora de creación de la alerta (reloj común, como el GPS de las RSUs).
- Rondas coordinadas por el reloj: todas las RSUs hacen su ronda al empezar cada segundo y el
  número de ronda sale del reloj (`ronda_global()`), como las rondas síncronas del modelo.
  Diferencia con el modelo: una llamada puede fallar si la otra RSU no contesta en 0,5 s.
- Resultados: `results/v2x_local_resumen.csv` (una fila por repetición) y
  `results/v2x_local_detalle.csv` (en qué ronda se enteró cada RSU y quién se lo dijo).
  `demo.py` los compara con la implementación de referencia para el mismo número de nodos.
