# TSMOM + overlay de cartera + filtro de funding — 2026-12-22

Ficha pre-registrada: [`tsmom-combined-2026-12-22.md`](../hypotheses/tsmom-combined-2026-12-22.md)

## Configuración

- Universo/range: BTC, ETH, SOL, BNB 1d spot, 2020-09-22 → 2026-12-20.
- Señal: Donchian 20/40/80.
- Overlay de cartera: `raw = (señal/vol) / Σ(señal/vol)`, covarianza 30d, vol target
  de cartera 10%, cap 0.5 por activo y total ≤1.0.
- Filtro funding: si la media de funding de `(D-24h, D]` > 0.0003, el peso del
  símbolo se multiplica por 0.5 (sin renormalizar).
- Costos: fee 0.10% + slippage 0.05% por lado; sin costo de funding; rebalanceo 2%.
- Trial `t-3eac3b52` (`promote_paper`).

## Resultados

| Estrategia | Retorno total | CAGR | Vol anual | Sharpe | Max DD | DSR familia |
| --- | --- | --- | --- | --- | --- | --- |
| TSMOM base | +51.26% | +6.85% | 6.62% | 1.03 | 7.73% | — |
| + filtro funding | +50.13% | +6.72% | 5.94% | 1.12 | 5.46% | 0.994 (N=15) |
| + overlay cartera | +39.64% | +5.49% | 4.89% | 1.12 | 4.76% | 0.991 (N=13/14) |
| **overlay + funding** | **+40.50%** | **+5.59%** | **4.46%** | **1.24** | **3.82%** | **0.996 (N=16)** |

- 825 fills; DSR global del registro 0.341 (N=30 antes de registrar).
- Régimen bear: retorno medio diario +0.0018% · hit 4.4%.
- Régimen bull: retorno medio diario +0.0207% · hit 11.6%.
- Benchmark BTC buy-and-hold en la misma ventana: +340.41% y max DD 76.63%;
  la estrategia tiene Sharpe +0.54 mayor pero retorno absoluto muy inferior por
  estar mayormente en cash/vol target 10%.

## Veredicto: **PASA (`promote_paper`)**

Supera a ambos componentes por separado en los dos criterios exigidos: Sharpe
1.24 > 1.12 y max DD 3.82% < 4.76%, con DSR familia 0.996 ≥ 0.95. Se incorpora
al pipeline paper forward junto con overlay y funding, en libro separado
(`state/paper_combined.json`), sin tocar el baseline P4.3.

## Límites

- Mismos límites que los tests individuales (4 activos, funding hasta 2026-11-30,
  covarianza muestral 30d, sin costo de funding).
- La combinación agrega complejidad; solo se justifica si el forward paper
  confirma la mejora. No se optimizó ningún parámetro después de ver el test.
