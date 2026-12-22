# Ficha de hipótesis — TSMOM + overlay de cartera + filtro de funding (2026-12-22)

Escrita antes de correr el backtest.

## Idea y racional

Dos mejoras pre-registradas pasaron sus gates por separado sobre TSMOM
4-activos:

- **Overlay de volatilidad de cartera** (`t-2852d252`): Sharpe 1.12, DD 4.76%,
  reparte riesgo por `señal/vol` y escala a 10% de volatilidad de cartera.
- **Filtro de funding extremo** (`t-95ec081c`): Sharpe 1.12, DD 5.46%, reduce a
  la mitad el peso de un activo cuando su funding medio de 24 h > 0.0003.

Atacan mecanismos distintos (riesgo de cartera correlacionada vs multitud
apalancada). Hipótesis: combinarlos mejora el perfil riesgo-retorno respecto de
cada uno por separado.

## Datos y costos

Mismos que ambos tests: klines spot 1d BTC, ETH, SOL, BNB; rango 2020-09-22 →
2026-12-20 (2280 retornos); funding perpetuo 2020-08 → 2026-11-30; fee 0.10% +
slippage 0.05% por lado; sin costo de funding; capital $10,000; rebalanceo 2%.

## Regla fija (composición, sin optimizar)

1. Señal primaria Donchian 20/40/80 por activo (igual que TSMOM).
2. Overlay de cartera igual al test `t-2852d252`:
   - `raw_i = (señal_i / vol_i) / Σ_j(señal_j / vol_j)` entre activos activos;
   - `vol_cartera` con covarianza de 30 días anualizada;
   - `exposure = min(0.10 / vol_cartera, 1.0)`;
   - peso por activo `min(raw_i * exposure, 0.5)`, total ≤ 1.0.
3. Filtro de funding encima: para cada símbolo, si la media de funding de los
   eventos en `(D-24h, D]` es `> 0.0003`, multiplicar su peso del overlay por
   `0.5` (sin renormalizar después); si falta dato, no cambia.
4. Sin funding extremo el resultado es idéntico al overlay (`t-2852d252`).

## Veredicto (antes de correr)

Solo se acepta si supera a **ambos** componentes por separado:

- Sharpe neto > **1.12** (mejor single: overlay/funding).
- Max drawdown < **4.76%** (mejor single: overlay).
- DSR de familia ≥ 0.95, con varianza TSMOM 1d `4.35354e-05` y N = 12 base + 4
  variantes (F&G, overlay, funding, combinada) = **16**.
- Se reporta también DSR global del registro.

Si falla cualquiera → `reject` registrado como trial, sin tocar `trader.py`.
No se optimizan caps, ventana, umbral de funding ni multiplicador.

## Límites

- Mismos límites que los tests individuales: 4 activos, funding hasta
  2026-11-30, sin funding como costo, covarianza muestral de 30d ruidosa.
- La combinación agrega complejidad; solo se justifica si domina a los singles
  en Sharpe y drawdown.
