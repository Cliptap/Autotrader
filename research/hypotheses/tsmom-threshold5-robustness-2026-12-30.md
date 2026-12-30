# Ficha de robustez — `threshold_5` en TSMOM combinado (2026-12-30)

Escrita antes de correr. Diagnóstico de robustez del candidato P10.9
`t-72092593` (`threshold_5`: TSMOM combinado con umbral de rebalanceo diario 5%
en vez de 2%). No es una nueva búsqueda de parámetros: la configuración queda
congelada; no se prueban otros umbrales, frecuencias ni subconjuntos.

## Hipótesis a verificar

P10.9 mostró que `threshold_5` mejora el baseline en costos normales
(+42.05% vs +40.50%, Sharpe 1.28 vs 1.24, DD 3.41% vs 3.82%, fees $912.70 vs
$1,008.79). La duda es si esa mejora sobrevive cuando los costos se duplican o
triplican (donde el baseline es frágil: Sharpe 0.82/x2 y 0.40/x3) y si no se
concentra en un solo régimen. Si `threshold_5` es realmente más robusto, debería
mantener la ventaja sobre el baseline bajo costos ×2/×3 y no deteriorarse en
ningún subperíodo.

## Datos y configuración congelada

- Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; funding 8h Binance;
  2020-09-22 → 2026-12-20.
- Estrategia: TSMOM combinado (Donchian 20/40/80, overlay vol target 10%,
  covarianza 30d, max_weight 0.5, max_total 1.0, funding >0.0003 → ×0.5).
- Baseline: umbral diario 2% (`t-3eac3b52`: +40.50%, Sharpe 1.24, DD 3.82%,
  825 trades, fees $1,008.79).
- Candidato: umbral diario 5% (`t-72092593`: +42.05%, Sharpe 1.28, DD 3.41%,
  592 trades, fees $912.70).
- Costos base: fee 0.10% + slippage 0.05% por lado; next-open; sin stops.
- Validación obligatoria: el script debe reproducir exactamente las métricas
  base de ambos trials (tolerancia 1e-9).

## Pruebas fijas

1. **Estrés de costos**: multiplicar fee y slippage por **2** y por **3**
   (fee/slippage 0.20%/0.10% y 0.30%/0.15%), sin cambiar nada más. Se corre
   baseline y candidato bajo cada nivel.
2. **Tres subperíodos cronológicos** (métricas del tramo sobre la curva de
   equity del backtest completo, con el bar previo como base del retorno;
   regla congelada, sin refit):
   - Bloque A: 2020-09-22 → 2022-09-21
   - Bloque B: 2022-09-22 → 2024-09-21
   - Bloque C: 2024-09-22 → 2026-12-20
   Para cada bloque se calculan retorno, Sharpe y max DD de baseline y
   candidato, y los trades del tramo.

## Veredicto (antes de correr)

`threshold_5` queda **apto para evaluar paper** solo si cumple **todo**:

- **Costos ×2**: retorno del candidato > 0, Sharpe del candidato ≥ Sharpe del
  baseline ×2 y max DD del candidato ≤ max DD del baseline ×2.
- **Costos ×3**: retorno del candidato > 0, Sharpe del candidato ≥ Sharpe del
  baseline ×3 y max DD del candidato ≤ max DD del baseline ×3.
- **Subperíodos**: en los 3 bloques el candidato tiene retorno > 0 y max DD
  < 15%; y en al menos **2 de 3** bloques su Sharpe es ≥ el del baseline.

Si falla cualquiera → **no apto para paper**: se reporta la falla y no se
promueve `threshold_5`; no se ajustan parámetros para "arreglarlo". Si pasa
todo → queda habilitado para diseñar una variante paper (sin tocar el piloto
micro P10.6 ni ejecutar real). No se registra trial nuevo: no es una búsqueda
nueva, es diagnóstico del candidato `t-72092593`.

## Límites

- Los bloques son tramos de la curva del backtest completo, no un forward OOS
  independiente; los parámetros se fijaron mirando 2020-2026.
- Estrés de costos lineal (fee y slippage ×2/×3); no modela impacto de mercado
  ni cambios de liquidez.
- Datos de funding hasta 2026-11-30; el filtro no aplica después.
- El candidato comparte señal y familia con el baseline; el DSR ya está
  registrado en P10.9 y no se recalcula por estas pruebas.
