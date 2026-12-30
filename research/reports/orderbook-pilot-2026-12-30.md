# Piloto de order book — análisis descriptivo (P10.4, 2026-12-30)

Datos: `C:\Users\andre\Documents\VSC Projects\AI-trading\cliptap-scanner\data\orderbook`. Solo factibilidad; **sin estrategia ni trial**.

## Resumen por símbolo

| Símbolo | Archivos | Snapshots | Spread med / p95 (bps) | Depth med (USD) | Imbalance medio | Crossed | Gap med / p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT | 3 | 9729 | 0.02 / 0.02 | 477975 | -0.0238 | 0 | 5047.3 / 5100.3 |
| ETHUSDT | 3 | 9729 | 0.06 / 0.07 | 392126 | -0.0085 | 0 | 5049.7 / 5095.3 |
| SOLUSDT | 3 | 9719 | 1.68 / 1.69 | 3759103 | 0.0370 | 0 | 5055.3 / 5108.3 |
| BNBUSDT | 3 | 9673 | 0.22 / 0.22 | 88058 | -0.0341 | 0 | 5066.3 / 5245.1 |

## IC exploratorio (Spearman, imbalance vs retorno futuro del mid)

| Símbolo | Horizonte | N | IC imbalance | IC top-imbalance | |ret| medio (bps) | Días |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT | 5s | 9724 | 0.235 | 0.237 | 1.156 | 3 |
| BTCUSDT | 30s | 9707 | 0.083 | 0.086 | 3.327 | 3 |
| BTCUSDT | 60s | 9689 | 0.064 | 0.065 | 4.741 | 3 |
| BTCUSDT | 300s | 9536 | 0.031 | 0.035 | 10.692 | 3 |
| ETHUSDT | 5s | 9724 | 0.216 | 0.218 | 1.268 | 3 |
| ETHUSDT | 30s | 9707 | 0.093 | 0.086 | 3.626 | 3 |
| ETHUSDT | 60s | 9689 | 0.075 | 0.069 | 5.194 | 3 |
| ETHUSDT | 300s | 9534 | 0.042 | 0.028 | 11.976 | 3 |
| SOLUSDT | 5s | 9715 | 0.131 | 0.298 | 1.238 | 3 |
| SOLUSDT | 30s | 9698 | 0.104 | 0.135 | 3.715 | 3 |
| SOLUSDT | 60s | 9679 | 0.105 | 0.094 | 5.311 | 3 |
| SOLUSDT | 300s | 9528 | 0.067 | 0.048 | 11.562 | 3 |
| BNBUSDT | 5s | 9669 | 0.256 | 0.309 | 0.864 | 3 |
| BNBUSDT | 30s | 9649 | 0.131 | 0.149 | 2.665 | 3 |
| BNBUSDT | 60s | 9632 | 0.111 | 0.112 | 3.861 | 3 |
| BNBUSDT | 300s | 9232 | 0.035 | 0.030 | 8.561 | 3 |

## Lectura

- La captura actual tiene solo los días 23, 24 y 30-dic (con gap); sirve para
  validar el pipeline y la calidad, **no** para concluir una estrategia.
- El IC es exploratorio, por día y agregado; no corrige múltiples horizontes
  ni costos. Cualquier señal requiere 4–6 semanas de captura y ficha pre-registrada.
- Próximo paso: mantener `orderbook` corriendo y repetir este análisis cuando
  haya suficientes días; evaluar spread efectivo/costos maker-taker antes de ficha.
