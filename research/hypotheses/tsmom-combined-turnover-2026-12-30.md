# Ficha de hipótesis — Menos turnover en TSMOM combinado (2026-12-30)

Escrita antes de correr. Línea 2 de investigación paralela.

## Idea y racional

La robustez P10.5 mostró que el TSMOM combinado es frágil a costos: Sharpe
1.24 base → 0.82 con costos ×2 → 0.40 con costos ×3. El baseline hace 825 trades
y paga $1,008.79 de fees (2020-09-22 → 2026-12-20) con umbral de rebalanceo 2%
y decisiones diarias. La hipótesis es que una banda de rebalanceo más amplia
(5% del equity) y/o decidir solo a fin de mes reduce turnover y fees lo
suficiente para mejorar el retorno neto y el Sharpe sin empeorar el drawdown.
La señal TSMOM, el overlay y el filtro de funding no cambian.

## Datos y base

- Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; funding 8h Binance;
  2020-09-22 → 2026-12-20.
- Estrategia base: TSMOM combinado `t-3eac3b52`: Donchian 20/40/80, overlay de
  cartera vol target 10% (covarianza 30d, max_weight 0.5, max_total 1.0),
  filtro funding >0.0003 → ×0.5; fee 0.10% + slippage 0.05%; umbral 2%;
  ejecución a apertura siguiente.
- Baseline: ret +40.50%, Sharpe 1.24, DD 3.82%, 825 trades, fees $1,008.79.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Baseline | decisiones diarias, umbral 2% (`t-3eac3b52`) |
| Variante 1 primaria | `threshold_5`: decisiones diarias, umbral **5%** del equity |
| Variante 2 | `monthly_2`: decisión solo al cierre del último bar UTC de cada mes, ejecución apertura siguiente, umbral 2% |
| Variante 3 | `monthly_5`: decisión mensual + umbral 5% |
| Sin cambios | señal, overlay, funding, costos, rango, next-open, sin stops |
| Familia | `tsmom_crypto_1d` (30 trials previos; se descuentan las 3 configuraciones juntas: **N = 33** para todas) |
| Semanal | No se evalúa (el motor solo soporta `bar` y `month`; una frecuencia semanal sería ficha nueva) |

## Veredicto (antes de correr)

Cada variante es candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 con N = 33 y varianza de la familia `tsmom_crypto_1d`.
- **Domina al baseline**: retorno total ≥ +40.50%, Sharpe ≥ 1.24 y max DD
  ≤ 3.82%.
- **Menos fricción**: trades < 825 y fees totales < $1,008.79.

Si ninguna variante cumple todo → `reject`: no se adopta banda amplia ni
rebalanceo mensual en paper/live. No se prueban después 3%, 7%, semanal,
trimestral ni combinaciones con stops; cualquier otra variante es ficha nueva.

## Límites

- Rebalanceo mensual concentra el riesgo y puede perder salidas de tendencia
  dentro del mes; el overlay solo se recalcula a fin de mes.
- El filtro de funding se evalúa a fin de mes con la información disponible;
  el funding se sigue cargando diariamente sobre las posiciones abiertas.
- Los datos de funding terminan 2026-11-30; después no aplica el filtro.
- Sin costos de impacto ni cambios de liquidez; llenado al open±slippage.
