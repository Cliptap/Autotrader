# Ficha de robustez — Macro risk-on + vol de cartera (P10.16, 2026-12-30)

Escrita antes de correr. Diagnóstico del candidato P10.15 `t-a5029a4a`
(familia `macro_regime_crypto_1d`). No es búsqueda nueva ni trial: la
configuración queda congelada; no se prueban ventanas macro, ETFs, targets de
vol, bandas ni stops.

## Hipótesis a verificar

P10.15 dio +55.92%, Sharpe 1.21, DD 6.84%, fees $149.71, DSR 0.999, pero es un
follow-up post-hoc de P10.14 y opera solo 606/2281 días. Antes de paper hay que
ver si el resultado sobrevive a costos ×2/×3 y no se concentra en un solo
subperíodo.

## Datos y configuración congelada

- Crypto: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20.
- Macro: SPY y UUP 1d locales; SMA200; último cierre con fecha ≤ D.
- Estrategia: `MacroRegimePortfolioStrategy` con `MacroRegimeParams()`:
  SPY>SMA200 y UUP<SMA200 → basket de los 4 con vol target de cartera 10%,
  covarianza 30d, max_weight 0.5, max_total 1.0; fee 0.10% + slippage 0.05%;
  umbral 2%; next-open.
- Validación obligatoria: reproducir exactamente las métricas base de
  `t-a5029a4a` (ret +55.92%, Sharpe 1.21, DD 6.84%, 231 trades, fees $149.71;
  tolerancia 1e-9).

## Pruebas fijas

1. **Estrés de costos**: fee y slippage ×2 y ×3, sin cambiar nada más.
2. **Tres subperíodos** (tramos de la curva del backtest completo, con el bar
   previo como base del retorno; regla congelada):
   - A: 2020-09-22 → 2022-09-21
   - B: 2022-09-22 → 2024-09-21
   - C: 2024-09-22 → 2026-12-20

## Veredicto (antes de correr)

Apto para evaluar paper solo si cumple **todo**:

- **Costos ×2**: retorno > 0, Sharpe ≥ 0.8, max DD < 15%.
- **Costos ×3**: retorno > 0, Sharpe ≥ 0.5, max DD < 15%.
- **Subperíodos**: en los 3 bloques retorno > 0 y max DD < 15%; y Sharpe ≥ 0.5
  en al menos 2 de 3 bloques.

Si falla cualquiera → **no apto para paper**; no se ajustan parámetros para
"arreglarlo". Si pasa → habilitado para diseñar forward paper (nunca live
directo). No se registra trial nuevo: es diagnóstico de `t-a5029a4a`.

## Límites

- Bloques son tramos de la curva completa, no OOS independiente.
- Estrés de costos lineal; sin impacto ni liquidez.
- El sesgo de selección por venir de P10.14 no lo corrige la robustez; queda
  documentado.
