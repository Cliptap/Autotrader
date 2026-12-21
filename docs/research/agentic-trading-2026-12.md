# Trading agéntico: qué dice la evidencia (diciembre 2026)

Investigación bibliográfica sobre LLM trading agents, estrategias, evaluación y
seguridad. El objetivo no es coleccionar links: es decidir qué construir y qué
no creer.

## Resumen ejecutivo

1. **Más agentes no es más edge.** Los surveys 2026 coinciden: no hay evidencia
   controlada de que un sistema multi-agente supere a un baseline simple; el
   margen reportado se achica o desaparece al replicarlo con costos y sin
   lookahead. Lo que sí ayuda es el control de riesgo.
2. **El problema número uno es la evaluación, no el modelo.** 51% de los papers
   de trading con LLM no descuenta costos; 98% no prueba después del cutoff del
   modelo; la mediana de ventana de test es 12 meses. Muchos "alfas" son memoria
   del modelo o sobreajuste.
3. **Los LLM ganan como filtro upstream, no como trader.** Sentimiento de
   noticias, generación de hipótesis, revisión adversarial y research. La
   ejecución tiene que ser determinística y estar fuera del LLM.
4. **Lo que tiene respaldo académico real en crypto es trend following /
   time-series momentum** con sizing por volatilidad, más que consenso social o
   copy-trading.
5. **Copy-trading promedio pierde.** Estudios de eToro muestran que los mirror
   traders rinden peor que operando por cuenta propia, y que la popularidad no
   predice performance. En Polymarket hay una excepción: copiar trades acierta
   más que los propios (+1,62 pp), pero es un mercado distinto.
6. **Seguridad**: un agente que lee noticias o feeds es atacable con información
   falsa. La inyección de información logra 62% de éxito promedio (100% con dos
   plantillas) contra agentes de trading. Las reglas duras tienen que vivir en
   código, no en el prompt.

---

## 1. Qué dicen los surveys (2026)

| Trabajo | Hallazgo principal |
| --- | --- |
| [Agentic Quantitative Trading: A Survey](https://arxiv.org/html/2608.31041) | Los sistemas se concentran en signal discovery; integración con portfolio, ejecución y riesgo es rara. Fuerte capacidad de modelo no se traduce en performance en vivo. |
| [LLM-Powered Agentic Trading (SSRN 7733638)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7733638) | 224 papers. "Alpha Illusion": ganancias bajo protocolos contaminados no sobreviven al despliegue. Propone un contrato operativo (T-ATS). |
| [Toward Reliable Evaluation of LLM-Based Financial MAS](https://arxiv.org/html/2603.27539) | Cinco fallas de evaluación (lookahead, supervivencia, overfitting, costos, regímenes) pueden invertir el signo del retorno. La coordinación entre agentes importa más que el tamaño del modelo (hipótesis). |
| [Agentic Trading: When LLM Agents Meet Financial Markets](https://arxiv.org/html/2605.19337) | 185 estudios; de 19 evaluados en serio, solo 2 reportan splits temporales consistentes y 1 modela costos. |
| [From Algorithms to Agents (SSRN 7610285)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7610285) | Los márgenes de los agentes se achican o desaparecen al re-ejecutar. Mejor hipótesis: el LLM upstream del trade (texto, factores, código). Sin ventaja multi-agente demostrada. |
| [Evaluating LLM Trading Agents: Critical Review](https://arxiv.org/html/2611.24133v1) | 18 estudios, 108 evaluaciones: ninguno controla timing de información, memoria del modelo, selección de universo, costos y sesgo de configuración a la vez. |
| [LLM Trading Agents Earn Beta, Not Alpha](https://arxiv.org/html/2611.19530) | 91 corridas, 6 modelos: ninguna alpha significativa; 78% mediano del retorno explicado por exposición a factores; decisiones no mejores que acciones random del mismo sector. |
| [Short Windows, Unmodelled Costs, Unknown Cutoffs](https://arxiv.org/html/2611.18934) | 51% no descuenta costos; 9% modela costos de datos; 98% no testea post-cutoff; solo 5 papers combinan costos + control de leakage + conteo de trials. |
| [The Alpha Illusion](https://arxiv.org/html/2605.16895) | El alpha reportado de agentes end-to-end no es evidencia de despliegue. La contaminación temporal puede venir de los pesos del modelo, no solo de los datos. |
| [Do LLMs Chase Trends?](https://arxiv.org/html/2612.04972) | 32.527 pronósticos del Nasdaq: los modelos extrapolan, no superan el "no cambio", aciertan dirección al azar. |
| [What survives honest evaluation?](https://arxiv.org/html/2608.27734) | Con DSR y conteo de trials, todas las estrategias descubiertas por LLM fallan certificación; un oráculo con lookahead sobrevive DSR con Sharpe 35. El leakage se bloquea estructuralmente, no con estadística. |
| [CLQT](https://arxiv.org/html/2606.29771v3) | Benchmark con costos y trazabilidad: los agentes no superan al índice neto de costos. Detecta "stating-versus-doing gap": el agente dice una cosa y asigna otra. |
| [Execution Assumptions Change Sharpe Rankings](https://arxiv.org/html/2610.05077v1) | Cambiar el supuesto de fill cambia el ranking de agentes. El supuesto de ejecución es parte del benchmark. |

**Traducción para nosotros:** antes de agregar agentes, necesitamos un
evaluador honesto: datos point-in-time, costos, walk-forward, DSR/PBO y conteo
de trials.

## 2. Frameworks y recursos

| Proyecto | Qué aporta | Nota crítica |
| --- | --- | --- |
| [TradingAgents](https://github.com/TauricResearch/TradingAgents) ([paper](https://arxiv.org/abs/2412.20138)) | Roles: analistas, bull/bear, trader, risk team | Hoy es una terminal de research que no coloca órdenes; su evaluador no modela fills ni caja. El Sharpe 5,6–8,2 reportado es de 3 meses alcistas. |
| [FinRobot](https://github.com/AI4Finance-Foundation/FinRobot) | "Models reason, software computes, agents orchestrate, systems verify"; operadores determinísticos y outputs tipados | Buen modelo de arquitectura: los números los calcula el código. |
| [FinMem](https://github.com/pipiku915/FinMem-LLM-StockTrading) | Memoria por capas + perfil | Su retorno reportado se invirtió a −22% bajo re-evaluación con costos. |
| [FinAgent](https://github.com/effective-p/FinAgent) | Agente multimodal con memoria y reflexión | Resultados no reproducidos de forma independiente. |
| [FinCon](https://github.com/The-FinAI/FinCon) | Estructura manager–analista con refuerzo verbal | Evidencia limitada a ventanas cortas. |
| [AI-Trader (HKUDS)](https://github.com/HKUDS/AI-Trader) | Plataforma agent-native con copy-trading y paper trading | Retirada del entorno (dic 2026) por caída del servicio hosted; referencia histórica. |
| [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) | Agente personal con memoria y shadow account | Patrón útil: paper antes de real. |
| [ai-hedge-fund](https://github.com/virattt/ai-hedge-fund) | Agentes con personajes de inversores | Educativo, no evidencia. |
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | Motor event-driven Rust/Python, backtest y live con el mismo código | Candidato si pasamos a ejecución seria. |
| [vectorbt](https://github.com/polakowo/vectorbt) | Backtest vectorizado para barrer miles de parámetros | Útil para exploración; después confirmar en event-driven. |
| [Freqtrade](https://github.com/freqtrade/freqtrade) | Bot crypto con backtest, hyperopt y FreqAI | Crypto-only; no trae estrategia. |
| [Hummingbot](https://github.com/hummingbot/hummingbot) | Market making y arbitraje | Otro juego: inventario y latencia. |
| [LEAN](https://github.com/QuantConnect/Lean) | Motor multi-activo de QuantConnect | Pesado pero completo. |
| [OpenBB](https://github.com/OpenBB-finance/OpenBB) | Datos de mercado para research | Fuente de datos, no estrategia. |

Listas curadas para seguir:

- [LLMQuant/awesome-trading-agents](https://github.com/LLMQuant/awesome-trading-agents)
- [orangejustin/awesome-agentic-trading](https://github.com/orangejustin/awesome-agentic-trading)
- [bernhardbrugger/awesome-ai-trading](https://github.com/bernhardbrugger/awesome-ai-trading)
- [vicfei/awesome-ai-quant](https://github.com/vicfei/awesome-ai-quant)
- [Tom-roujiang/Awesome-LLM-Quantitative-Trading-Papers](https://github.com/Tom-roujiang/Awesome-LLM-Quantitative-Trading-Papers)
- [wilsonfreitas/awesome-quant](https://github.com/wilsonfreitas/awesome-quant)

Benchmarks de agentes: [Prediction Arena](https://arxiv.org/html/2604.07355),
[PolyBench](https://arxiv.org/html/2604.14199),
[PredictionMarketBench](https://arxiv.org/html/2602.00133),
[Forecast-Dojo](https://github.com/Forecast-Dojo/Forecast-Dojo),
[PrediBench](https://github.com/PresageLabs/PrediBench).

## 3. Catálogo de estrategias (sin descartar ninguna)

| Estrategia | Evidencia | Prioridad para nosotros |
| --- | --- | --- |
| **Time-series momentum / trend crypto** | [Han et al. 2024](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf): TSMOM fuerte, Sharpe 1,51 vs 0,84 del mercado con costos; [Zarattini et al. 2025](https://concretumgroup.com/wp-content/uploads/2026/02/Catching-Crypto-Trends.pdf): Donchian ensemble + vol sizing, Sharpe >1,5 neto de fees en top-20 líquidas; [volume-weighted TSMOM](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4825389): Sharpe 2,17 reportado | **Alta.** Probar primero |
| **Volatility targeting / fractional Kelly** | [Akula 2026](https://zenodo.org/records/23271927): no mejora Sharpe (+0,01) pero baja volatilidad 16%, kurtosis 10,3→1,9 y drawdown en 23/31 ETFs; [conditional vol targeting](https://www.tandfonline.com/doi/full/10.1080/0015198X.2020.1790853) mejora en extremos | **Alta** como overlay de riesgo, no como alpha |
| **Consenso de agentes / copy-trading** | [When Influence Misleads](https://arxiv.org/html/2507.01817): mirror traders −10,98 bps vs +1,15 bps no-mirror; [To follow or not to follow](https://www.sciencedirect.com/science/article/pii/S106297691730248X): sin retorno anormal neto de costos; [popularidad no persiste](https://www.sciencedirect.com/science/article/abs/pii/S1544612326010093); en [Polymarket](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6670318) copiar sí supera +1,62 pp | **Media.** Como señal filtrada, no auto-copy |
| **Noticias + LLM** | [Chen, Kelly & Xiu](https://arxiv.org/html/2304.07619v6): GPT-4 acierta ~90% la reacción inicial (no operable), drift 58%/55% con Sharpe 2,97/2,63 pre-costos; el edge cae con la adopción (6,54→1,22 entre 2021 y 2024) | **Media.** Feature upstream; requiere feed de noticias |
| **Prediction markets (Polymarket)** | [Prediction Arena](https://arxiv.org/html/2604.07355): modelos frontier pierden en Kalshi (−16% a −31%) y ~−1% en Polymarket; [PolyBench](https://arxiv.org/html/2604.14199): 2/7 modelos positivos; [Forecast-Dojo](https://github.com/Forecast-Dojo/Forecast-Dojo): mejor LLM Brier 0,546 vs mercado 0,498 | **Media.** Edge de calibración; ledger de Brier obligatorio |
| **Mean reversion / stat arb** | Clásico en equities; en crypto evidencia mixta; requiere datos intradía | **Media-baja.** No investigado a fondo aún |
| **Carry / funding / basis** | Mencionado en Hummingbot y literatura de arbitraje; no relevado en profundidad | **Media-baja.** Backlog |
| **Meta-labeling / triple barrier** | [López de Prado 2018](https://www.wiley.com/en-us/Advances%2Bin%2BFinancial%2BMachine%2BLearning-p-9781119482086): separar dirección (primario) de tamaño/filtro (secundario) | **Media.** Capa sobre cualquier primaria |
| **Market making** | Hummingbot; inventario, latencia y fees | **Baja** para $100 |
| **RL para trading** | FinRL y similares; no-estacionariedad y overfit | **Baja** por ahora |
| **Multi-agente debatiendo** | Sin ventaja demostrada; útil para revisión de tesis | **Baja** como fuente de edge |

## 4. Evaluación: el estándar mínimo

1. **Point-in-time**: cada decisión ve solo datos disponibles en `t`. Nada de
   features calculadas con el futuro ni modelos con conocimiento posterior al
   corte.
2. **Costos**: fees + slippage + spread, modelados desde datos cuando se pueda.
3. **Walk-forward**: calibrar en una ventana, validar en la siguiente. Nunca
   optimizar y testear en la misma.
4. **Deflated Sharpe Ratio** ([Bailey & López de Prado 2014](https://www.pm-research.com/content/iijpormgmt/40/5/94)):
   informar cuántas variantes se probaron. Ejemplo: Sharpe 1,20 anualizado
   elegido entre 200 trials sobre 10 años → DSR 0,73, debajo del 0,95 exigible.
5. **Probability of Backtest Overfitting** ([PBO](https://www.risk.net/journal-of-computational-finance/2471206/the-probability-of-backtest-overfitting)):
   con CSCV, medir qué fracción de veces el ganador in-sample queda bajo la
   mediana out-of-sample. < 0,2 es señal; > 0,5 es ruido.
6. **Múltiples regímenes**: bull, bear, lateral, alta y baja volatilidad.
7. **Forward test**: paper con reloj real; el único test sin contaminación.
8. **Registro de trials**: cada hipótesis probada se anota antes de correrla.

## 5. Seguridad de agentes que operan

- **Inyección de información**: noticias falsas logran 62% de éxito promedio y
  100% con dos plantillas de 30 palabras en 15 acciones
  ([Fake News, Real Crashes](https://arxiv.org/html/2610.26438)). La inyección
  de prompt clásica solo 14%.
- **Topologías multi-agente**: ninguna es robusta por sí sola; comprometer el
  nodo terminal anula las salvaguardas aguas arriba
  ([Poisoning Agentic Alpha](https://arxiv.org/html/2608.24069)).
- **Tool poisoning en MCP**: hasta 72,8% de éxito en 20 agentes
  ([Unbounded Losses](https://arxiv.org/html/2610.24289)); un estado falseado
  convirtió un retorno de 0,91% en pérdida de 61,02% con utilización de posición
  de 646% ([TradeTrap](https://arxiv.org/pdf/2512.02261)).
- **Regla de oro**: las invariantes de trading se enforzan **fuera** del LLM
  ([Trading Agents or Market Crashers?](https://arxiv.org/html/2609.19705v3)).
  Caps de posición, stops y límites viven en código; el prompt no es una
  frontera de seguridad.
- **Defensas**: procedencia de datos, separar contenido no confiable del
  contexto de decisión, confirmación humana para acciones sensibles, límites de
  tamaño y auditoría de cada llamada.

## 6. Implicaciones para este repo

| Cambio | Por qué |
| --- | --- |
| Bajar histórico OHLCV (Binance `data.binance.vision`) + funding + F&G | Hoy solo hay 76 snapshots de 2 días; no alcanza para validar nada |
| Evaluador con walk-forward, costos, DSR, PBO y conteo de trials | El backtester actual no corrige por selección ni prueba regímenes |
| Primera estrategia a testear: TSMOM crypto (Donchian ensemble + vol targeting) | Es la de mejor evidencia académica; el backtester ya soporta fees reales |
| Capa de riesgo: vol targeting + Kelly fraccional + caps en código | Evidencia consistente como gestión de riesgo |
| LLM como investigador diario, no como ejecutor | La evidencia favorece al LLM upstream; la ejecución es determinística |
| Ledger de Brier para Polymarket | Única forma de saber si el modelo calibra mejor que el mercado |
| Tratar noticias y feeds como datos no confiables | Inyección de información es el ataque más efectivo |

## 7. Próximos experimentos (en orden)

1. Descargar 2–3 años de klines 1h/1d de BTC, ETH, SOL, BNB y funding.
2. Implementar TSMOM con Donchian ensemble y sizing por volatilidad; comparar
   contra buy-and-hold BTC y contra el backtester de consenso actual.
3. Agregar walk-forward y DSR al reporte; registrar trials.
4. Probar meta-labeling sobre la señal primaria.
5. Recién después: agente LLM de research diario con revisor adversarial.
