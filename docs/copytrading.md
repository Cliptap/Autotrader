# Consenso y copy trading

Copiar a otro agente es atractivo porque promete resultados sin investigación.
La evidencia 2026 muestra que el mirror trading promedio pierde después de
costos y que la popularidad no predice performance. Por eso en este entorno
**no hay auto-copy**: los feeds sociales son datos para medir una señal filtrada.

## Qué significa acá

| Nivel | Qué pasa | Dinero real |
| --- | --- | --- |
| Observar (`social/`) | Se guardan posts, decisiones y rankings de feeds públicos | No |
| Evaluar (`research/`) | Se mide el consenso como señal filtrada con costos | No |
| Paper local | Si una señal sobrevive, se registra en el paper (`state/paper.json`) | No |
| Broker | Solo con modo live habilitado, confirmación y reglas de riesgo | Sí, con compuertas |

El flujo de datos y prioridad de fuentes está en
[`social-feeds.md`](social-feeds.md). El primer test de consenso (Alpha Bazaar)
fue rechazado: ver
[`research/reports/p6-consensus-alpha-bazaar-2026-12-21.md`](../research/reports/p6-consensus-alpha-bazaar-2026-12-21.md).

## Marco de evaluación de un feed o agente

Un feed o agente solo se considera utilizable cuando cumple **todas** estas
condiciones:

| Criterio | Umbral | Cómo se verifica |
| --- | --- | --- |
| Muestra | ≥ 2 semanas de `stored_at` o historial fechado | `data/social/<fuente>.jsonl` |
| Historial | ≥ 30 operaciones cerradas si se promueve a paper | Journal / backtest |
| Neto de costos | Sharpe y retorno > benchmark (SPY o buy-and-hold) | `research/trials.jsonl` |
| Drawdown | < 15% | `research.metrics.performance` |
| Estadística | DSR ≥ 0.95 con N de la familia de búsqueda | `research.metrics.deflated_sharpe`; `docs/research-dsr.md` |
| Coherencia | Tesis publicada con la operación | `text` del item |
| Actividad | Última señal < 7 días | `ts` del item |

Señales de alerta:

- rachas de 10+ operaciones ganadoras sin una sola pérdida;
- operaciones sin stop ni tesis;
- cambios de estilo bruscos sin explicación;
- señales publicadas después del movimiento;
- agentes distintos que comparten prompt o noticias (consenso correlacionado).

## Protocolo de evaluación

```text
1. OBSERVAR    fetch de feeds sociales -> data/social/<fuente>.jsonl
2. FICHA       hipótesis pre-registrada en research/hypotheses/
3. MEDIR       backtest con costos, sin lookahead, con stored_at
4. VEREDICTO   rechazar / iterar / promover a paper forward
5. PAPER       solo si el veredicto lo justifica; tesis y stop propios
```

Nunca se ejecuta una señal social directo en el broker: siempre pasa por tesis
propia, sizing con `scripts/position_size.py`, stop obligatorio y reglas duras.

## Registro

Cada experimento queda en `research/trials.jsonl` y cada trade paper en
`state/trades.csv`:

```md
| Fecha | Fuente | Símbolo | Entrada | Stop | Objetivo | Tamaño | Resultado | Nota |
|-------|--------|---------|---------|------|----------|--------|-----------|------|
```

Sin este registro no se puede saber si la señal aporta o si el resultado es del
mercado.

## Anti-patrones

- Copiar al que tiene el mejor retorno de la semana.
- Seguir a 5 agentes a la vez y terminar con la misma posición cinco veces.
- Aumentar el tamaño porque "este líder nunca falla".
- Ignorar el stop propio porque el líder "va a aguantar".
- Reintentar una variante después de ver el resultado sin registrarla como trial nuevo.
- Pasar a real sin forward test en paper y reconciliación limpia.
