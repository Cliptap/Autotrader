# Ficha de hipótesis — Carry de funding rebalanceado con 11 perpetuos (P8.7, 2026-12-23)

Escrita antes de correr. Sucede a `t-15378682` (P8.4: carry rebalanceado con 4
símbolos, **candidato**; +20.87%, Sharpe 0.94, DD 13.01%, 0 margin calls), que
está en paper forward (P8.5). P8.4 dejó identificada una debilidad: la cola
negativa (skew −37.6, kurtosis 1657) concentrada en un día −7.66% y en 4
símbolos. Esta ficha mantiene **todo igual** (misma regla de entrada, márgenes,
costos, rebalanceo diario y banda) y **cambia solo el universo**: 4 → 11
perpetuos líquidos, manteniendo el mismo gross total (80% del equity) repartido
en partes iguales.

## Idea y racional

El carry cobra funding con spot long + perp short. Con 4 símbolos, un evento de
funding/basis adverso en uno pesa 20% del gross; con 11 símbolos pesa ~7.3% y
los eventos idiosincráticos se diversifican. Hipótesis: **la misma estrategia
con más símbolos y el mismo gross total baja el drawdown y la cola negativa sin
sacrificar el Sharpe** (la fuente de retorno es el funding promedio, no el
acierto de un símbolo).

## Datos

- Spot 1d Binance Vision: BTC, ETH, SOL, BNB, ADA, BCH, DOGE, DOT, LINK, LTC, XRP (USDT).
- Perp UM 1d Binance Vision (`data/history/klines/futures/`): mismos 11 símbolos.
- Funding UM 8h (`data/history/funding/`): mismos 11 símbolos.
- Rango: 2020-09-22 → 2026-11-30; **2256 días comunes** en los 11 símbolos
  (idéntico al `t-15378682`) y 2256/2256 días con dato de funding.
- ARB (2023) y HYPE (2024) quedan fuera por historia corta; AVAX (2020-09-01)
  entra porque está disponible desde antes del inicio.

## Regla fija (idéntica a `t-15378682` salvo universo y reparto del gross)

| Parámetro | Valor |
| --- | --- |
| Universo | **11 perpetuos**: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, ADAUSDT, BCHUSDT, DOGEUSDT, DOTUSDT, LINKUSDT, LTCUSDT, XRPUSDT |
| Entrada | apertura del primer día común: spot long + perp short, misma cantidad base |
| Tamaño | **80% del equity inicial de gross total**, repartido en partes iguales: **80%/11 ≈ 7.2727% del equity por símbolo** |
| Spot fill | open × (1 + 0.02% slippage), fee 0.10% |
| Perp fill | open × (1 − 0.02% slippage), fee 0.05% |
| Funding | short recibe `rate × qty × cierre_perp_previo`; negativo paga |
| Cuenta | margen cruzado: equity = cash + valor spot + PnL no realizado perp short |
| Margen inicial | 20% del notional perp (chequeo al entrar) |
| Margen mantenimiento | 10% del notional perp; si cierre del día deja equity < mantenimiento → liquidación de ambas patas con fee 0.5% perp |
| Rebalanceo | diario al cierre, objetivo **80%/11 del equity actual por símbolo**, simétrico (sube y baja), banda 5% relativa |
| Costos de rebalanceo | mismos fees/slippage sobre el notional transado (spot y perp) |
| Salida | cierre del último día: vender spot y recomprar perp con slippage+fee |
| Sensibilidad | variante `intrabar`: peor caso high/low (perp high + spot low) para detectar liquidación intrabar; no es gate |

Orden por día: funding → marca al cierre → rebalanceo a objetivo → chequeo de
margen/liquidación.

## Veredicto (antes de correr)

Candidato (ampliación para P8.5) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- ≥ 55% de los días con dato de funding tienen flujo positivo.
- Sin evento de liquidación y 0 días de margin call.
- **Mejora al candidato vigente `t-15378682`** (Sharpe 0.94, DD 13.01%) en al
  menos uno de los dos: **Sharpe neto > 0.94** o **max DD < 13.01%**.

Si falla cualquiera → `reject`. Si pasa, la ampliación queda candidata para
reemplazar/complementar el paper P8.5 (decisión operativa posterior, no se
cambia el forward en curso sin evaluarlo). No se optimizan allocation, banda,
márgenes, fees ni universo después de ver el resultado.

## Límites

- Marcas diarias al cierre; la sensibilidad intrabar usa high/low como peor caso.
- Margen cruzado con spot como colateral; sin Portfolio Margin ni interés del
  colateral; sin transferencias de margen.
- Funding sobre cierre perp previo (aproximación); sin basis de futuros
  trimestrales.
- 11 símbolos líquidos de Binance UM; sin impacto ni límites de tamaño.
- Es la misma familia de carry que `t-15378682`; el trial suma a la familia del
  DSR. No se cambia la regla, solo el ancho del universo con el mismo gross.
