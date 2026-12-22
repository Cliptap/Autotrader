# Ficha de hipótesis — Overlay de volatilidad de cartera sobre TSMOM (2026-12-22)

Escrita antes de correr el backtest.

## Idea y racional

El TSMOM 4-activos asigna a cada activo su propio vol target 0.10; con 3-4
activos correlacionados al mismo tiempo la volatilidad y el drawdown de la
cartera no están controlados a nivel de cartera. Hipótesis: mantener la misma
señal Donchian y el mismo universo, pero repartir por `señal / vol` y escalar la
exposición total para que la volatilidad estimada de la cartera apunte a 10%,
mejora Sharpe y/o drawdown sin depender de otra primaria. Evidencia: vol
targeting y diversificación por riesgo reducen colas sin exigir alpha nuevo.

## Datos

- Klines spot 1d BTC, ETH, SOL, BNB (Binance Vision, manifest sha256).
- Rango efectivo: 2020-09-22 → 2026-12-20 (2281 barras comunes).
- Costos: fee 0.10% + slippage 0.05% por lado; spot, sin funding.
- Rebalanceo engine: umbral 2% del equity, fill en apertura siguiente.

## Reglas (parámetros fijos)

| Parámetro | Valor fijo |
| --- | --- |
| Señal | Donchian ensemble 20/40/80 por activo (misma que TSMOM) |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT |
| Volatilidad por activo | stdev anualizada de retornos diarios, ventana 30 |
| Peso bruto | `señal / vol` normalizado a suma 1 entre activos activos |
| Vol objetivo de cartera | 0.10 anualizada, con covarianza de 30 días |
| Exposición total | `min(0.10 / vol_cartera, 1.0)` |
| Cap por activo | 0.5; cap total 1.0 |
| Sin señales activas | 100% cash |
| Capital | $10,000 |

## Baseline

TSMOM 4-activos (vol target 0.10 por activo) mismo rango y costos:
retorno +51.26%, Sharpe **1.03**, max DD **7.73%**, vol 6.62%.

## Veredicto (antes de correr)

Candidato a paper forward solo si se cumplen **todas**:

- Sharpe anual neto > 1.03 (mejora sobre baseline en el mismo rango).
- Max drawdown ≤ 7.73% (no empeora respecto del baseline).
- DSR de familia ≥ 0.95 (varianza TSMOM 1d, N = 12 previos + este trial);
  se reporta también el DSR global.

Si falla cualquiera → `reject` registrado como trial. No se optimizan caps ni
ventana después de ver el resultado; variar parámetros exige ficha nueva.

## Límites conocidos

- La covarianza muestral de 30 días es ruidosa; en cambios bruscos de régimen
  puede subestimar la vol de cartera y sobreasignar.
- El overlay cambia el nivel de exposición respecto del baseline (target de
  cartera 10% vs targets por activo 10%); la comparación es de Sharpe/DD, no de
  retorno bruto.
- Universo de 4 activos correlacionados: la diversificación es limitada.
- Sin funding ni impacto de mercado; la rotación puede cambiar costos reales.
