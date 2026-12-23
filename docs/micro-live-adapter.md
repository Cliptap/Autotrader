# Adaptador micro-capital spot (P10.6) — paper/live

Ejecutor **spot-only** para la ficha `tsmom-micro-100-2026-12-23.md` ($100,
máx $10/activo, mínimo orden $5, stop −8%/objetivo +16%). No usa perps ni
shorts. Archivo: `micro_trader.py`; smoke test: `scripts/smoke_micro_sandbox.py`.

## Comandos

```bash
cd cliptap-scanner

# Señal actual con datos diarios cerrados (sin claves ni órdenes)
python micro_trader.py signal

# Ciclo en sandbox (CCXT_SANDBOX=true) sin operar
python micro_trader.py cycle --dry-run

# Ciclo en sandbox (ejecuta solo contra testnet con credenciales sandbox)
python micro_trader.py cycle

# Ciclo live: REQUIERE CCXT_SANDBOX=false, ALLOW_LIVE=true, DRY_RUN=false
# y el flag explícito --arm-live. No usar sin confirmación explícita del usuario.
python micro_trader.py cycle --arm-live

# Smoke test de ciclo de vida de orden en testnet (crea limit, verifica, cancela)
python scripts/smoke_micro_sandbox.py
```

## Seguridad

- **Modo por defecto sandbox**: `CCXT_SANDBOX=true` redirige a Binance Spot
  testnet (`testnet.binance.vision`); no toca dinero real.
- **Live bloqueado por defecto**: sin `CCXT_SANDBOX=false` + `ALLOW_LIVE=true` +
  `DRY_RUN=false` + `--arm-live` el adaptador ni siquiera arma el exchange live.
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

- [ ] Cuenta live de Binance con ~$100 USDT y **sin** saldos BTC/ETH/SOL/BNB
      (o inicializar `state/micro_live.json` reconciliado con ellos).
- [ ] Credenciales live trade-only (sin retiro) y `--arm-live` explícito.
- [ ] Señal P10.6 activa y **operación paper equivalente registrada** en el
      journal (regla dura).
- [ ] Confirmación explícita del usuario para la orden concreta.
- [ ] Smoke test sandbox re-ejecutado con el saldo/estado de la cuenta live listo.
