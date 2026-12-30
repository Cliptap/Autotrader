# Ficha de hipótesis — Cartera de estrategias supervivientes (P10.22, 2026-12-30)

Escrita antes de correr. No es una señal nueva: es una prueba de construcción de
cartera con las tres estrategias que ya pasaron gates de research y están (o
estuvieron) en paper: TSMOM combinado, carry 11 y macro P10.15.

## Idea y racional

Los sleeves tienen fuentes de retorno distintas (tendencia spot, funding carry
delta-neutral y régimen macro risk-on) y drawdowns moderados. Combinarlos en
partes iguales con rebalanceo mensual puede reducir el DD y suavizar la curva
respecto de cada sleeve individual, aunque el Sharpe sea menor que el del mejor
sleeve solo. Es una oportunidad de cartera para paper/capital futuro, no para el
piloto micro de $100.

## Sleeves y reglas congeladas

| Sleeve | Estrategia | Trial base | Regla (congelada) |
| --- | --- | --- | --- |
| TSMOM | TSMOM combinado 4 crypto spot 1d | `t-3eac3b52` | Donchian 20/40/80 + overlay vol target 10% + filtro funding >0.0003 ×0.5; fee 0.10%+slip 0.05% |
| Carry | Carry rebalanceado 11 perpetuos | `t-72368609` | Gross 80%/11, rebalanceo diario banda 5%, margen 20%/10%, fees/slippage P8.7 |
| Macro | Macro risk-on + vol de cartera | `t-a5029a4a` | SPY>SMA200 y UUP<SMA200 → 4 crypto con vol target cartera 10%; si no cash; mensual; fee 0.10%+slip 0.05% |

- Ventana común: intersección de fechas diarias de los tres sleeves
  (~2020-09-23 → 2026-11-30; carry termina 2026-11-30).
- Cartera: **1/3 de capital en cada sleeve**, rebalanceo a partes iguales al
  cierre del último día común de cada mes (ejecutado antes del retorno del
  siguiente día). Sin costos de rebalanceo entre sleeves (los costos internos de
  cada estrategia ya están incluidos); se reporta diagnóstico con 5 bps por
  unidad de turnover entre sleeves.
- Cada sleeve se valida reproduciendo su trial base sobre su ventana completa
  antes de truncar a la ventana común.
- Familia: `portfolio_sleeves_1d` (nueva; N=1).

## Veredicto (antes de correr)

Candidata a paper de cartera solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ **1.0**.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1).

Se reportan comparación contra cada sleeve, matriz de correlación diaria y
métricas con costo de rebalanceo 5 bps como diagnóstico. Si falla cualquiera →
`reject`: no se prueban pesos inverse-vol, risk parity, leverage, otras ventanas
ni incluir estrategias rechazadas; cualquier variante es ficha nueva.

## Límites

- Los retornos de cada sleeve se calculan con su propio modelo (carry usa
  margen/spot-perp, TSMOM/macro spot); sumarlos asume que el capital puede
  asignarse fraccionalmente entre libros sin fricción entre ellos.
- No se modela correlación cambiante ni impacto; rebalanceo mensual simple.
- Carry 11 requiere capital operativo mucho mayor que $100; esta cartera es
  para paper/capital futuro, no para el piloto micro.
- In-sample 2020–2026; no es OOS ni forward.
