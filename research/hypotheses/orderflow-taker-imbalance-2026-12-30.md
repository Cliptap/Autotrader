# Ficha de hipótesis — Taker buy imbalance en crypto spot 1d (P10.12, 2026-12-30)

Escrita antes de correr. Nueva línea de investigación mientras no hay capital
live y la captura de order book (P10.4) todavía no tiene semanas suficientes.

## Idea y racional

Las velas de Binance incluyen `taker_buy_base`: volumen ejecutado por órdenes
agresoras de compra. El desequilibrio de flujo agresor se puede aproximar por:

    imbalance_t = (2 * taker_buy_base_t - volume_t) / volume_t   ∈ [-1, 1]

Valores positivos indican que los compradores agresores dominaron la vela;
negativos, que dominaron los vendedores. La literatura de order flow encuentra
que el desequilibrio de órdenes tiene poder predictivo de corto plazo; a
frecuencia diaria, una racha de compras agresoras puede reflejar demanda
informada y continuar al día siguiente. Hipótesis: un promedio móvil de 5 días
de `imbalance > 0` en BTC/ETH/SOL/BNB spot anticipa retornos positivos y puede
ser una señal long-only independiente del TSMOM de precios.

## Datos y base

- Binance Vision spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; 2020-09-22 →
  2026-12-20 (mismo rango que TSMOM combinado).
- Campos usados: `timestamp`, `open`, `high`, `low`, `close`, `volume`,
  `taker_buy_base`; los 4 símbolos tienen estos campos sin faltantes en el CSV.
- Benchmark: BTC buy-and-hold con los mismos costos/ejecución.
- No se usa funding como filtro en esta ficha (se aísla la señal de flujo).

## Regla fija

| Elemento | Valor |
| --- | --- |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d |
| Señal | `imb_t = (2*taker_buy_base_t - volume_t)/volume_t`; `S_t = media de los últimos 5 días de imb` (incluye el día t) |
| Entrada | si `S_t > 0`, long con peso `min(0.10 / vol_anual_30d, 0.50)`; si `S_t <= 0`, peso 0 |
| Volatilidad | desvío estándar muestral de retornos diarios de los últimos 30 días, anualizado ×√365 |
| Ejecución | pesos al cierre D, ejecución a la apertura de D+1 (motor v2), umbral de rebalanceo 2% |
| Costos | fee 0.10% + slippage 0.05% por lado; long-only spot; sin stops |
| Límites | max_weight 0.5 por activo; max_total_weight 1.0; sin short ni leverage |
| Familia | `orderflow_crypto_1d` (nueva; N=1 para el DSR) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1; PSR contra 0).
- **Supera al benchmark BTC buy-and-hold** en Sharpe (mismos costos/rango).

Si falla cualquiera → `reject`: no se adoptan señales de order flow basadas en
`taker_buy_base` con reglas alternativas ni se prueban ventanas 3/10/20,
umbrales, short ni combinaciones con TSMOM después de ver el resultado;
cualquier otra variante es ficha nueva.

## Límites

- El agregado diario de `taker_buy_base` es una aproximación gruesa del order
  flow; no distingue agresión iniciada por compradores institucionales ni el
  libro límite (eso requiere P10.4 con semanas de datos).
- `taker_buy_base` viene clasificado por Binance (taker side); posibles cambios
  de clasificación o errores de datos no se corrigen.
- Los datos de funding no se usan aquí; el costo de mantener spot es el fee de
  rebalanceo, no hay costo de funding.
- No se modela impacto de mercado ni liquidez; llenado al open±slippage.
- Si la señal correlaciona mucho con TSMOM, no se presenta como diversificador
  sin verificarlo; la correlación queda como diagnóstico, no como gate.
