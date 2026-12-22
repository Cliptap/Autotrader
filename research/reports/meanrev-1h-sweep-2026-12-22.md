# Parameter sweep — meanrev

- Strategy: `meanrev`
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT
- Interval: `1h`
- Bars: 26040 (2024-01-01 → 2026-12-20)
- Configurations: 9
- PBO (CSCV): 0.000 · 70 combinaciones · 8 bloques · 9 trials
- DSR trial accounting: N=40 (registry 31 + sweep 9) · varianza Sharpe/período 0.00149512
- Best by Sharpe: `mr_entry_z=2.5 mr_stop=0.03`

## Resultados

| Configuración | Retorno total | CAGR | Vol anual | Sharpe | Max DD | Trades | DSR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mr_entry_z=1.5 mr_stop=0.015 | -91.81% | -56.90% | 29.58% | -2.70 | 92.53% | 5192 | 0.000 |
| mr_entry_z=1.5 mr_stop=0.02 | -89.80% | -53.60% | 31.47% | -2.28 | 91.29% | 4492 | 0.000 |
| mr_entry_z=1.5 mr_stop=0.03 | -86.59% | -49.13% | 33.09% | -1.88 | 88.64% | 3808 | 0.000 |
| mr_entry_z=2 mr_stop=0.015 | -85.32% | -47.56% | 24.35% | -2.53 | 86.08% | 3711 | 0.000 |
| mr_entry_z=2 mr_stop=0.02 | -84.42% | -46.50% | 26.65% | -2.21 | 86.39% | 3305 | 0.000 |
| mr_entry_z=2 mr_stop=0.03 | -79.56% | -41.38% | 29.07% | -1.69 | 82.43% | 2877 | 0.000 |
| mr_entry_z=2.5 mr_stop=0.015 | -71.39% | -34.36% | 17.96% | -2.25 | 72.93% | 2294 | 0.000 |
| mr_entry_z=2.5 mr_stop=0.02 | -65.76% | -30.27% | 19.69% | -1.73 | 67.92% | 2120 | 0.000 |
| mr_entry_z=2.5 mr_stop=0.03 | -56.24% | -24.27% | 22.92% | -1.10 | 60.81% | 1928 | 0.000 |
