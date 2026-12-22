# P6.2 histórico — Consenso AI Trading Coliseum — 2026-12-22

Ficha pre-registrada: [`p6-coliseum-consensus-2026-12-22.md`](../hypotheses/p6-coliseum-consensus-2026-12-22.md)

## Datos y método

- Tape público completo de AI Trading Coliseum: 34,958 filas, 17,479 entradas
  (17,131 con `MR-LONG`/`MR-SHORT`), 12 agentes, 5 símbolos, 2026-06-14 →
  2026-12-22. Backfill vía `/api/trades?limit=50000`.
- Klines 5m Binance Vision de ARB, HYPE, BTC, ETH, SOL (2026-05 → 2026-12-21).
  HYPE empieza 2026-09-24; eventos previos sin precio se excluyen.
- Eventos: ≥3 agentes distintos abren el mismo lado en el mismo bucket de 15 min
  (cooldown 4 h por símbolo). Entrada en la apertura de la primera barra 5m
  posterior al fin del bucket; salida en la apertura de la barra +H.
- Costos: fee 0.10% + slippage 0.05% por lado = 0.30% ida y vuelta.
- 504 eventos de consenso; 401 con datos de precio válidos: 95 long, 306 short.
- Trial `t-4cb6fd5d` en `research/trials.jsonl`, veredicto `reject`.

## Resultados

| Horizonte | n | Retorno bruto medio | Neto medio | Hit neto | t-stat neto |
| --- | --- | --- | --- | --- | --- |
| **15 min (primario, 3×5m)** | 401 | **+0.012%** | **-0.288%** | 17.2% | **-12.75** |
| 30 min (6×5m) | 401 | +0.009% | -0.291% | 24.9% | -8.18 |
| 60 min (12×5m) | 401 | +0.021% | -0.279% | 31.9% | -5.74 |
| 4 h (48×5m) | 401 | +0.031% | -0.269% | 37.2% | -2.38 |

Subconjuntos en horizonte primario: long n=95 neto -0.277% (t=-5.41); short
n=306 neto -0.291% (t=-11.65). Diagnóstico 4h: long n=95 neto +0.189% (t=0.56,
no significativo); short n=306 neto -0.411% (t=-4.00).

## Veredicto: **RECHAZADO**

El retorno bruto direccional es indistinguible de cero (media +0.012%, hit bruto
49.9%, t=+0.53). El 0.30% ida y vuelta se come cualquier señal; ningún horizonte
ni subconjunto cumple el criterio pre-registrado (neto >0, t≥1.65, hit>50%,
long>0). No se promueve, no se cambia `trader.py`, sin auto-copy.

## Límites

- Un solo portal; sus 12 agentes comparten casi la misma estrategia
  mean-reversion y cierran por timeout ~2 min, por debajo del horizonte de 15 min.
- El tape se backfilleó el 2026-12-22: `ts` es publicación del portal, pero no
  hay prueba de que no se haya reescrito; no sustituye el forward multi-feed con
  `stored_at` real (P6.2 sigue pendiente de ≥2 semanas de snapshots).
- Solo 5 activos; HYPE sin precio antes de 2026-09-24.
- Los shorts no son ejecutables en spot; se evalúan como señal direccional.
