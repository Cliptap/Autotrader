# Deribit público: opciones, IV, DVOL, funding y basis

`deribit.py` lee datos públicos de la API v2 de Deribit para research de
derivados (por ejemplo, un frente de **volatility risk premium**). Es solo
lectura: no usa claves, no consulta cuentas y no coloca órdenes.

## Camino rápido

```bash
cd cliptap-scanner

python deribit.py options --currency BTC
python deribit.py chain --currency BTC --expiry 2027-01-29
python deribit.py dvol --currency BTC --days 30
python deribit.py funding --currency BTC --days 7
python deribit.py basis --currency BTC
python deribit.py vrp --currency BTC --days 30
```

Todos los comandos aceptan `--json` para uso programático; `dvol` acepta
`--series` para incluir la serie de puntos.

## Qué devuelve cada comando

| Comando | Datos | Campos principales |
| --- | --- | --- |
| `options` | Term structure de IV por vencimiento | `expiry`, `dte_days`, `underlying_price`, `atm_strike`, `atm_iv`, `call_25d_iv`, `put_25d_iv`, `skew_25d`, `open_interest_usd`, `volume_usd` |
| `chain` | Cadena de un vencimiento (`YYYY-MM-DD` UTC) | `strike`, `option_type`, `mark_iv`, `bid_iv`, `ask_iv`, `mark_price`, `open_interest`, `volume_usd` |
| `dvol` | Índice DVOL (IV a 30d) | `latest`, `average`, `min`, `max`, `change_pct` |
| `funding` | Funding del perpetuo | `funding_8h` (fracción), `annualized_pct`, histórico `average_annualized_pct`, `positive_share` |
| `basis` | Basis de futuros con vencimiento vs índice | `dte_days`, `mark_price`, `basis_pct`, `annualized_pct` |
| `vrp` | Proxy DVOL vs volatilidad realizada | `dvol_latest`, `realized_vol`, `vrp_points`, `vrp_ratio` |

## Definiciones y fórmulas

- **ATM IV**: promedio de `mark_iv` de call y put en el strike más cercano al
  `underlying_price` del vencimiento. `mark_iv` viene anualizada en porcentaje.
- **IV 25-delta**: se elige la opción cuyo delta Black-76 aproximado está más
  cerca de +0.25 (call) o −0.25 (put), usando `mark_iv`, strike y tiempo al
  vencimiento. Deribit usa contratos inversos; el delta es solo un criterio de
  comparación entre vencimientos, no un delta de cobertura exacto.
- **Skew 25d**: `put_25d_iv - call_25d_iv`. Positivo indica puts relativamente
  más caras que calls.
- **OI nocional**: `open_interest * underlying_price * contract_size`. Es una
  aproximación para comparar vencimientos; `open_interest` crudo también viaja
  en `chain --json`.
- **Funding**: `funding_8h` de Deribit es una fracción por 8 horas. Anualizado
  simple = `funding_8h * 3 * 365 * 100`. El histórico de
  `get_funding_rate_history` trae muestras horarias de `interest_8h`; el
  promedio anualizado es una aproximación de la tasa media del período y
  `positive_share` mide qué fracción de muestras fue positiva.
- **Basis**: `(mark_futuro / index_price - 1) * 100`. Anualizado simple =
  `basis_pct * 365 / dte_days`. No incluye interés del colateral ni
  capitalización compuesta.
- **RV realizada**: desvío estándar muestral de log-retornos diarios de
  `BTC-PERPETUAL` (chart data), anualizado por `sqrt(365) * 100`.
- **VRP proxy**: `dvol_latest - rv`. DVOL es un índice de IV forward a 30 días y
  la RV es trailing; el número sirve para explorar régimen, no es PnL de una
  estrategia short-vol.

## Endpoints públicos usados

| Endpoint | Uso |
| --- | --- |
| `/public/get_instruments?kind=option&expired=false` | strikes, expiries, tipo, contract size |
| `/public/get_book_summary_by_currency?kind=option` | `mark_iv`, `underlying_price`, OI, volumen |
| `/public/get_volatility_index_data` | DVOL (resolución `1D`, `60`, etc.) |
| `/public/ticker?instrument_name=BTC-PERPETUAL` | funding_8h, mark, index, OI |
| `/public/get_funding_rate_history` | histórico horario de funding implícito |
| `/public/get_index_price` | índice spot para basis |
| `/public/get_instruments?kind=future` + `/public/get_book_summary_by_currency?kind=future` | futuros con vencimiento y marks |
| `/public/get_tradingview_chart_data` | cierres diarios para RV |

## Límites

- La API pública no exige clave pero tiene rate limits; el módulo corta con un
  error claro si Deribit responde HTTP 400/429 o error JSON.
- **No hay cadena histórica completa de opciones** en los endpoints públicos
  gratuitos: `options`/`chain` son una foto del mercado actual y `dvol` sí
  tiene histórico. Para un backtest de VRP con superficie completa hay que
  guardar snapshots propios (JSON del CLI) o conseguir otra fuente; no alcanza
  con consultar el estado actual.
- DVOL es un índice de volatilidad implícita a 30 días, no el precio de una
  opción concreta; el basis y el funding son específicos de Deribit y no se
  generalizan a otros venues.
- `vrp` no modela costos, slippage, margen ni riesgo de cola. Cualquier tesis
  debe pasar por ficha pre-registrada y el harness (`research/`) antes de paper.

## Research realizado (P10.3, 2026-12-23)

- `scripts/fetch_deribit_dvol.py` baja DVOL diario completo (BTC/ETH,
  2021-03-24→) en chunks a `data/history/deribit/dvol_<CUR>.csv`.
- `research/vrp.py` + `scripts/research_vrp.py`: proxy sintético de short
  variance 30d (`K=DVOL`, `(K²−RV²)/(2K)` puntos de vol, costo 2 pts/ciclo,
  ventanas no-solapadas, cartera 50/50 BTC+ETH).
- Resultado `t-209867e3` **rechazado** ([`research/hypotheses/deribit-vrp-2026-12-23.md`](../research/hypotheses/deribit-vrp-2026-12-23.md),
  [`research/reports/deribit-vrp-2026-12-23.md`](../research/reports/deribit-vrp-2026-12-23.md)):
  cartera mean neto +2.54 pts, hit 65.2%, Sharpe 0.42, DSR 0.820; BTC 0.96 vs
  ETH 0.03. No se colectan snapshots de opciones ni se diseña paper.

## Flujo para research

1. Leer `.opencode/rules/trading-rules.md` y `PLAN.md`.
2. Consultar `deribit.py options` y `vrp` para el régimen actual; guardar el
   snapshot JSON si la idea necesita reproducibilidad.
3. Escribir la ficha en `research/hypotheses/` con tesis, evidencia contraria y
   qué invalidaría la idea.
4. Evaluar en research/paper; nunca ejecutar órdenes desde este módulo.
