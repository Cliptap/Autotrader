# Ficha de hipótesis — P6.2 histórico: consenso de agentes en AI Trading Coliseum

Fecha: 2026-12-22. Escrita antes de correr el event study.

## Idea y racional

P6.2 pedía evaluar consenso multi-feed con ≥2 semanas point-in-time. En vez de
esperar, usamos el tape público histórico de AI Trading Coliseum (12 agentes de
mean reversion, 5 activos crypto, desde 2026-06-14) accesible con backfill. Si
varios agentes distintos abren el mismo lado en el mismo activo dentro de una
ventana corta, esa señal de multitud debería anticipar el retorno inmediato del
activo; como los agentes hacen mean reversion de alta frecuencia, el horizonte
relevante es de minutos, no días. Se evalúa como señal filtrada, sin auto-copy.

## Datos

- Tape público `https://arena.aicoliseum.io/api/trades?limit=50000`:
  34,958 filas, 17,479 entradas (filas sin prefijo `CLOSE ` en `reasoning`),
  12 agentes, símbolos ARB, HYPE, BTC, ETH, SOL, timestamps 2026-06-14 13:03
  → 2026-12-22 09:30 UTC. Entradas con `MR-LONG` / `MR-SHORT`; se excluyen las
  348 filas de exhibición.
- Klines 5m de Binance Vision para los 5 símbolos: 2026-05-01 → 2026-12-20
  (descargadas al 2026-12-22).
- **Caveat point-in-time**: el tape se backfilleó el 2026-12-22; su `ts` es la
  fecha de publicación del portal, pero el `stored_at` local es hoy. Se asume
  que el tape es append-only y no fue reescrito; no es un forward real. Se
  documenta como limitación.
- Costos: taker fee 0.10% + slippage 0.05% por lado = **0.30% ida y vuelta**.

## Reglas (parámetros fijos)

| Parámetro | Valor |
| --- | --- |
| Bucket de entradas | 15 minutos UTC (`timestamp` de cada entrada) |
| Consenso long | ≥ 3 agentes distintos con `MR-LONG` en el bucket del símbolo |
| Consenso short | ≥ 3 agentes distintos con `MR-SHORT` en el bucket del símbolo |
| Instante de señal | fin del bucket (inicio + 15 min) |
| Cooldown | 4 horas por símbolo, sin importar el lado (dedupe de ráfagas) |
| Entrada | apertura de la primera barra 5m con timestamp > fin del bucket |
| Horizonte primario | 3 barras 5m (15 min): salida en la apertura de la barra +3 |
| Diagnóstico | horizontes 6 (30 min), 12 (1 h), 48 (4 h) |
| Retorno con signo | `signo * (salida/entrada - 1)` (signo +1 long, -1 short) |
| Neto | retorno con signo − 0.003 (ida y vuelta) |
| Sin datos de precio | evento excluido |

## Veredicto (antes de correr)

- `insufficient_sample` si < 60 eventos válidos.
- Candidato a research adicional si en horizonte primario:
  - neto medio con signo > 0,
  - t-stat aproximado (media / error estándar) ≥ 1.65,
  - hit rate > 50%,
  - y el subconjunto **long** (tradable spot) también tiene neto medio > 0.
- Caso contrario → `reject`. No se optimizan bucket, umbral ni horizonte; cualquier
  variante posterior es ficha/trial nuevo. Se registra trial en
  `research/trials.jsonl` con métricas del event study.

## Límites

- Un solo portal (Coliseum) y todos sus agentes usan casi la misma estrategia
  mean-reversion; el consenso está correlacionado por construcción.
- El tape puede truncarse silenciosamente (documentado por la API); pedimos
  50,000 filas y devolvió 34,958 estables.
- Los agentes cierran por timeout ~2 min; el horizonte 15 min puede perder el
  efecto inmediato; se reportan diagnósticos más cortos/largos.
- Shorts no son ejecutables en spot; se evalúan como señal direccional y el
  subconjunto long es el gate de tradabilidad.
- Sin auto-copy ni cambio de `trader.py`; no se promueve a live.
