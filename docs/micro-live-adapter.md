# Adaptador micro-capital spot (P10.6) — paper/live

Ejecutor **spot-only** para la ficha `tsmom-micro-100-2026-12-23.md` ($100,
máx $10/activo, mínimo orden $5, stop −8%/objetivo +16%). No usa perps ni
shorts. Archivo: `micro_trader.py`; smoke test: `scripts/smoke_micro_sandbox.py`.

## Comandos

```bash
cd cliptap-scanner

# Señal actual con datos diarios cerrados (sin claves ni órdenes)
python micro_trader.py signal

# Ciclo paper local P10.6 (sin claves, datos públicos; escribe estado y journal)
python micro_trader.py paper
python micro_trader.py paper --dry-run

# Ciclo en sandbox (CCXT_SANDBOX=true) sin operar
python micro_trader.py cycle --dry-run

# Ciclo en sandbox (ejecuta solo contra testnet con credenciales sandbox)
python micro_trader.py cycle

# Chequeo read-only de cuenta/credenciales live trade-only (no envía órdenes)
python micro_trader.py live-check

# Ciclo live: REQUIERE .env.micro_live con claves live trade-only y --arm-live.
# No usar sin confirmación explícita del usuario y live-check OK.
python micro_trader.py cycle --arm-live

# Smoke test de ciclo de vida de orden en testnet (crea limit, verifica, cancela)
python scripts/smoke_micro_sandbox.py
```

## Perfil live separado (`.env.micro_live`)

Para no tocar el MCP/sandbox (`mcp/ccxt/.env`), el adaptador live usa un archivo
propio **ignorado por git**:

```bash
cp .env.micro_live.example .env.micro_live
# Editar .env.micro_live y cargar:
#   MICRO_LIVE_API_KEY=...
#   MICRO_LIVE_API_SECRET=...
#   MICRO_LIVE_EXCHANGE=binance
```

Crear la API key en Binance con permisos **trade-only**:

- [x] Enable Reading
- [x] Enable Spot & Margin Trading
- [ ] **NO** habilitar Withdrawals (retiros)
- Opcional recomendado: restringir por IP (whitelist).

Nunca commitear `.env.micro_live` ni pegar las claves en el chat. El template
`.env.micro_live.example` no contiene secretos.

Fallback: si `.env.micro_live` no existe, el adaptador también lee el `.env` de
la raíz del workspace (`binance_api_key` + `binance_api_secret` o
`binance_secret_key`, insensible a mayúsculas). `.env.micro_live` tiene
prioridad. Estado 2026-12-30: credenciales live leídas OK desde root `.env`
(`binance_api_key` + `binance_secret_key`); `live-check` ya ve
`enableSpotAndMarginTrading=true` y retiros off; **único bloqueo USDT libre=$0
(fondear ≥$100 USDT en Spot)**.

`python micro_trader.py live-check` es **read-only** (no crea órdenes) y valida:

- conexión al exchange live y clock drift ≤ 5000 ms;
- USDT libre ≥ **$100**;
- saldos base BTC/ETH/SOL/BNB en cero (cuenta limpia; si hay dust, la
  reconciliación posterior aborta el ciclo);
- sin órdenes abiertas;
- restricciones de la API legibles: **Withdrawals deshabilitado** y Spot Trading
  habilitado;
- guarda el resultado en `state/micro_live_preflight.json`.

## Paper local P10.6 (paper-equivalente)

`python micro_trader.py paper` corre un ciclo paper local sin claves ni cuentas
de exchange (solo datos públicos de mercado):

- Misma señal P10.6 (barras diarias cerradas, sin lookahead) y mismas reglas:
  capital $100, tope $10/activo, orden mínima $5, stop −8% / objetivo +16%.
- Ejecución paper con fee 0.10% + slippage 0.05% (vía `PaperVenue` de
  `trader.py`), `HALT` bloquea compras nuevas y permite ventas.
- Estado: `state/micro_paper.json`; journal de operaciones cerradas:
  `state/trades_micro_paper.csv`; log de acciones: `state/micro_paper_log.jsonl`.
- `--dry-run` calcula órdenes y equity sin escribir estado, journal ni log.
- Registro inicial 2026-12-30: libro plano **$100.00**, sin posiciones ni
  operaciones (señal P10.6 en 0). Antes de cualquier orden live, la operación
  paper equivalente debe ejecutarse y quedar en este journal.

## Seguridad

- **Modo por defecto sandbox**: sin `--arm-live` usa las credenciales testnet de
  `mcp/ccxt/.env` con `CCXT_SANDBOX=true` (Binance Spot testnet
  `testnet.binance.vision`); no toca dinero real.
- **Live separado**: `--arm-live` selecciona el perfil `.env.micro_live`. Si el
  archivo no existe o faltan claves, aborta; no usa las claves sandbox.
- **HALT**: `state/HALT` o `TRADING_HALTED=true` bloquea nuevas compras
  (`MicroVenue.create_market_order/create_limit_order`); las ventas siguen
  permitidas.
- **Reconciliación previa**: antes de operar compara las posiciones locales
  (`state/micro_live.json`) con los saldos base reales del exchange para
  BTC/ETH/SOL/BNB; cualquier diferencia aborta el ciclo (no adivina).
- **Idempotencia**: cada orden lleva `newClientOrderId` `micro-...` guardado en
  el estado y log antes de enviarla; ante timeout/error se consulta por
  `origClientOrderId` antes de reintentar. Órdenes abiertas del símbolo bloquean
  nuevas órdenes en ese símbolo.
- **Límites**: tope $10 por activo, mínimo real del mercado ($5 spot), máximo
  `MAX_ORDER_VALUE_USD` del `.env` (50) y tope duro micro de $10 por compra.
- **Clock drift**: se valida contra `fetch_time()` (máx 5000 ms por `.env`).
- **Log/estado**: `state/micro_live.json` y `state/micro_live_log.jsonl`.

## Smoke test sandbox — resultado 2026-12-23

`scripts/smoke_micro_sandbox.py` (solo sandbox; rechaza correr en live):

- mode=SANDBOX, exchange=binance, clock_offset_ms=-180.
- BTCUSDT limit buy ~$5.83 (`qty 0.00013` a 44,819.83), `clientOrderId`
  `micro-smoke-1798056066`, order_id `7618747`.
- Aparece en `fetch_open_orders` ✓, se encuentra por `origClientOrderId` ✓,
  `cancel_order` devuelve `canceled` ✓, no queda abierta ✓, USDT testnet
  intacto ($10,000 → $10,000). Resultado guardado en
  `state/micro_sandbox_smoke.json`.

También se probó `micro_trader.py signal`: señal actual **plana** (pesos 0 en
BTC/ETH/SOL/BNB; targets $0). `cycle --dry-run` en sandbox se negó a operar
correctamente porque la cuenta testnet tiene saldos BTC/ETH/SOL/BNB preexistentes
distintos de cero frente al estado local vacío (reconciliación funcionando).

## Antes de la primera orden real

- [ ] Cuenta live de Binance con ≥$100 USDT y **sin** saldos BTC/ETH/SOL/BNB.
- [ ] `.env.micro_live` creado desde `.env.micro_live.example` con API key
      trade-only (reading + spot trading, withdrawals deshabilitado).
- [ ] `python micro_trader.py live-check` en verde (`state/micro_live_preflight.json`).
- [ ] Señal P10.6 activa y **operación paper equivalente registrada** en
      `state/trades_micro_paper.csv` con `python micro_trader.py paper`
      (regla dura; libro inicial 2026-12-30 plano $100, señal 0).
- [ ] Confirmación explícita del usuario para la orden concreta (`--arm-live`).
