# Reversión a la media intradía (1h/5m) — 2026-12-22

Ficha pre-registrada: [`meanrev-intraday-2026-12-22.md`](../hypotheses/meanrev-intraday-2026-12-22.md)

## Configuración primaria

- Indicador: z-score del close contra media/desvío poblacional de 48 barras.
- Entrada: z ≤ −2.0 (señal al cierre; fill en apertura siguiente).
- Salida: z ≥ 0, stop 2%, target 4% (R:R configurado 2:1) o 48 barras.
- Peso: 25% por símbolo activo (máx. 4 activos, 100% invertido).
- Costos taker: fee 0.10% + slippage 0.05% por lado = 0.30% ida y vuelta.
- Sin funding. Capital $10,000. Rebalanceo engine 2%.
- 1h: BTC/ETH/SOL/BNB, 2024-01-01 → 2026-12-20 (26,040 barras).
- 5m: BTC/ETH/SOL/ARB, 2026-05-01 → 2026-12-21 (67,680 barras).
- Maker optimista (solo diagnóstico): fee 0.02% + slippage 0.02% por lado
  (0.08% round-trip), sin modelo de fills/cola.

## Resultados

| Prueba | Retorno | Sharpe | Max DD | Fills | Round-trips | Win rate | Profit factor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **1h taker (primaria)** | **−84.42%** | **−2.21** | **86.39%** | 3305 | 1651 | 49.97% | **0.741** |
| 1h maker optimista (diag.) | −61.38% | −1.07 | 68.45% | 3305 | 1651 | 51.79% | 0.857 |
| 5m taker (secundaria) | −90.71% | −11.06 | 90.80% | 6176 | 3088 | 44.43% | 0.424 |
| Mejor de grilla 1h (z=2.5, stop 3%) | −56.24% | −1.10 | 60.81% | 1928 | 964 | 57.05% | 0.800 |

Grilla 1h pre-registrada (9 configs: `entry_z ∈ {1.5,2,2.5}` × `stop ∈
{1.5%,2%,3%}` con `target=2×stop`): **todas negativas**, retornos entre −91.81%
y −56.24%, Sharpe entre −2.70 y −1.10. PBO CSCV 0.000 con las 9 configuraciones;
DSR 0 en todas. Reporte: [`meanrev-1h-sweep-2026-12-22.md`](meanrev-1h-sweep-2026-12-22.md).
Trials registrados: grilla 1h (9, incluye primaria `t-6de7ac99`), 5m
`t-92aa7284`, maker diagnóstico `t-7416d48a`; todos `reject`.

## Veredicto: **RECHAZADO**

No cumple ninguno de los gates pre-registrados: Sharpe −2.21 (requisito ≥1.0),
DD 86.39% (requisito <15%), win rate 49.97% (requisito >50%), profit factor
0.741 (requisito >1.2) y DSR 0. El maker optimista sigue perdiendo (−61.38%,
PF 0.857): el problema no es solo la fee taker, la señal de reversión no tiene
edge bruto suficiente en 1h/5m sobre estos activos y el stop corta las caídas
que siguen. No se promueve ni se toca `trader.py`.

## Hallazgos

- El patrón “muchas victorias pequeñas” quedó refutado en esta forma: la grilla
  más agresiva en win rate (57%) igual tiene profit factor 0.80; los ganadores
  son demasiado chicos frente a los perdedores + costos.
- A 5m el turnover y el ruido empeoran todo (Sharpe −11.06, PF 0.42).
- La próxima avenida del portafolio es carry/funding delta-neutral y mantener
  los frentes trend que ya pasaron research; no insistir con mean reversion
  long-only sin una fuente de edge adicional (order book, pares, maker real).
