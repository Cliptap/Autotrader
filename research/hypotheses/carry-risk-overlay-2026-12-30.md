# Ficha de hipótesis — Overlay de riesgo a nivel cartera sobre carry 11 (2026-12-30)

Escrita antes de correr. Línea 3 de investigación paralela.

## Idea y racional

El carry rebalanceado de 11 perpetuos `t-72368609` (P8.7) es candidato:
+40.67%, Sharpe 3.32, DD 6.41%, 0 margin calls, gross 80% (7.27% por símbolo).
Su debilidad es la cola negativa (skew −14.4, kurtosis 522) y el DD 6.41% en
eventos de estrés de funding/basis. Un control de riesgo **a nivel cartera**
podría recortar la exposición cuando el equity cae o cuando la volatilidad
realizada sube, y volver a 80% cuando mejora, reduciendo el DD sin sacrificar
demasiado retorno. Es distinto de un stop por activo (P10.7): actúa sobre el
gross total del carry, no sobre una posición individual.

## Datos y base

- Spot 1d + perp UM 1d + funding 8h Binance Vision, 11 símbolos de P8.7:
  BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, ADAUSDT, BCHUSDT, DOGEUSDT, DOTUSDT,
  LINKUSDT, LTCUSDT, XRPUSDT.
- Rango 2020-09-22 → 2026-11-30 (2256 días comunes).
- Baseline `t-72368609`: gross total 80% (80%/11 por símbolo), rebalanceo diario
  al cierre con banda 5%, fees/slippage de P8.7, margen inicial 20% /
  mantenimiento 10%, sin overlay. Métricas: ret +40.67%, Sharpe 3.32, DD 6.41%,
  0 margin calls, 0 liquidación, funding positivo 73.0%.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Baseline | `t-72368609` recalculado en el mismo script (validación exacta) |
| Variante 1 | `dd_4_2`: si drawdown desde el máximo histórico del equity ≥ **4%**, pasar el gross objetivo de 80% a **40%** (factor 0.5); volver a 80% cuando el drawdown ≤ **2%** |
| Variante 2 | `vol_3_25`: si volatilidad realizada anualizada de los últimos **20 días** de equity ≥ **3.0%**, pasar el gross objetivo a **40%**; volver a 80% cuando la vol ≤ **2.5%** |
| Ejecución del overlay | decisión al cierre del día con la información disponible; rebalanceo al mismo cierre con la misma convención del modelo base (fees/slippage de P8.7); sin lookahead |
| Rebalanceo entre switches | el base: diario al cierre, objetivo `gross_objetivo/11` por símbolo, banda 5% relativa |
| Early exit | si se activa el overlay, el target cambia a 40%/11 y se rebalancea con la banda normal |
| Familia | `funding_carry_crypto_1d` (misma familia; DSR se informa como diagnóstico, no gate, coherente con P8.7) |
| Trials | 2 variantes; no se ajustan umbrales, ventana ni factor después de ver resultados |

## Veredicto (antes de correr)

Candidata (para comparar contra `t-72368609`) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- ≥ 55% de los días con dato de funding tienen flujo positivo.
- Sin liquidación y **0 días de margin call**.
- **Mejora al baseline `t-72368609`** en al menos uno: Sharpe neto > **3.3224** o
  max DD < **6.4076%** (mismos números exactos del trial).

Si falla cualquiera → `reject`. Si pasa, queda candidata para una ficha
operativa/paper; no se cambia el forward `carry-11` en curso sin evaluarlo. No
se prueban después umbrales 3%/5%, factores 0.25/0.75, ventanas 10/30 días ni
combinaciones drawdown+vol; cualquier otra variante es ficha nueva.

## Límites

- El modelo base marca y rebalancea al cierre; el overlay hereda esa convención
  (ejecución idealizada al cierre, sin deslizamiento adicional por estrés).
- `risk_overlay` sólo se aplica con `rebalance=True`; el modelo base de carry 11
  ya rebalancea diario.
- La volatilidad realizada usa retornos diarios de equity; con ventana de 20
  días tarda en reaccionar a shocks súbitos.
- Margen cruzado, sin Portfolio Margin, sin interés del colateral, sin impacto
  de mercado; funding sobre cierre perp previo.
- La cola negativa de funding/basis puede ocurrir en un solo día antes de que el
  overlay reaccione; no es una garantía contra gaps.
