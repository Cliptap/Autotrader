# Ficha de hipótesis — TSMOM long/short sobre ETFs líquidos (P9.3-b, 2026-12-22)

Escrita antes de correr. Sucede a `t-9fb4746a` (TSMOM long-only sobre los mismos
ETFs) rechazada por churn: 5658 trades, neto −88.41% vs gross +17.78%. Dos
correcciones pre-registradas **juntas**: (1) leg corto — en equities el short
leg es parte del edge de momentum (a diferencia de crypto, donde el short pierde
y se descartó); (2) lookbacks más largos — 3/6/12 meses, para reducir el
whipsaw del horizonte 20d que generó el churn.

## Idea y racional

El momentum de series de tiempo clásico (MOP) es long/short con horizontes de
meses. La versión crypto era long-only y de horizonte corto porque el short de
momentum en crypto pierde dinero y las tendencias crypto son más cortas. En
equities el edge es de más largo plazo y simétrico: comprar lo que sube, vender
(short) lo que cae, con un canal Donchian de 3/6/12 meses. Hipótesis: con el leg
corto y lookbacks largos, el churn cae lo suficiente para que la señal gross
sobreviva los costos y el neto cumpla los gates.

## Datos

- Yahoo Finance diario ajustado de 8 ETFs líquidos (SPY, QQQ, IWM, EFA, EEM,
  GLD, TLT, DBC), 2008-01-02 → 2026-12-21, `data/history/klines/stocks/`.

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Estrategia | TSMOM Donchian **long/short**, ensemble lookbacks **63/126/252** (3/6/12 meses) |
| Señal por lookback | +1 si `close > high(L barras previas)`; −1 si `close < low(L)`; 0 en el canal |
| Señal ensemble | `suma_votos / 3` (rango −1..+1) |
| Peso | `señal × min(vol_target / vol_30d, max_weight)`; puede ser negativo (short) |
| Vol targeting | objetivo 10% anual, ventana 30d, `periods_per_year` 365 |
| Límites de peso | |peso| ≤ 50% por activo, ∑|peso| ≤ 100% |
| Costos | fee 0.10% + slippage 0.05% por lado (compra y venta; short sin costo de borrow) |
| Rebalanceo | banda muerta 2% del equity |
| Universo | SPY, QQQ, IWM, EFA, EEM, GLD, TLT, DBC |
| Benchmark | buy-and-hold SPY |

## Veredicto (antes de correr)

Candidato a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (deflated contra la familia de trials).
- Churn controlado: trades totales < 3000 (umbral pre-registrado; el long-only
  dio 5658). Reportar exceso vs benchmark, no es gate.

Si falla cualquiera → `reject`. No se optimizan lookbacks, vol target, banda ni
universo después de ver el resultado. Variantes (vol target más alto, rebalanceo
semanal, CSMOM, acciones individuales) son fichas nuevas.

## Límites

- Short sin costo de borrow ni requisitos de margen: el motor asume que se puede
  abrir short libremente (aproximación; en ETFs reales hay borrow/rebate).
- Universo de 8 ETFs correlacionados; la diversificación la aportan GLD/TLT/DBC.
- Yahoo diario ajustado; sin intradía, sin impacto de tamaño.
- La comparación con `t-9fb4746a` cambia dos cosas a la vez (short + lookbacks);
  el desglose de cuál corrige qué es ficha posterior si esto pasa.
