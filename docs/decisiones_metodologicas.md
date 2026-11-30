# Decisiones metodológicas (para el documento y para el repositorio)

| Tema | Decisión | Dónde se ve |
|---|---|---|
| Periodo | Fecha de referencia = fecha de firma; si falta, fecha de inicio. Se conservan 2024-01-01 a 2025-12-31. | `preparar()` |
| Duplicados | Se conserva el primer registro de cada ID de contrato dentro del periodo. | flujo de datos |
| Entidad | Una entidad = un `Codigo Entidad`; la etiqueta es el nombre más frecuente. | `preparar()` |
| Modalidad directa | Solo el texto exacto «Contratación directa». «Contratación Directa (con ofertas)» (0,47 %) no se agrupa; el efecto de agruparla se mide en la evaluación. | `s1_agrupacion_modalidades.csv` |
| Señal 1 | Entidades con ≥ 30 contratos; alerta si % directa ≥ percentil 90 (interpolación lineal) entre las elegibles. Se marcan solo los contratos directos de esas entidades. | `calc_s1()` |
| Señal 2 | Año de fin > año de referencia, excluyendo fechas sospechosas (plazo < 0 o > 3650 días; los plazos vacíos no son sospechosos). | `calcular()` |
| Señal 3 | Traslape **estricto** (inicio < fin máximo previo, o fin > inicio del siguiente) entre contratos del mismo documento de proveedor; exige fecha de inicio y fin reales, sin fechas sospechosas y con proveedor identificado (ni documento ni nombre en la lista de marcadores). No excluye cancelados. | `simultaneos()` |
| Proveedor no identificado | «Sin descripción», «No definido», «No aplica», «N/A», vacío, «nan». | `TOKENS_SIN_PROVEEDOR` |
| Modelo | Isolation Forest; variables: ln(1+valor), plazo (firma como inicio si falta, sin imputar), número de contratos del contratista, % de directa de la entidad. Se excluyen del modelo y del ranking los contratos de valor cero; los de plazo no válido o proveedor no identificado no se evalúan. | `calcular()` |
| Puntaje | S = 2·I1 + 0,5·I2 + 1,5·I3 + 2·A. Los pesos son una decisión de priorización, no un resultado estadístico; su sensibilidad se evalúa. | `pesos_sensibilidad.csv` |
| Desempate | Mayor puntaje; luego mayor score continuo del modelo; luego ID ascendente. | `calcular()` |
| Territorio | Todos los registros traen «Distrito Capital de Bogotá». Las entidades con «Cundinamarca» o «Valle» en el nombre se tratan como candidatas a externas y se evalúan con y sin ellas; la lista requiere verificación manual. | `territorial_escenarios.csv` |
| Historia de versiones | Una versión previa del script de tablero (`preparar_tablero.py`) usaba traslape inclusivo (≤) y la fecha de firma como inicio, y daba 43.453 contratos simultáneos. La definición vigente es la del cuaderno (42.204). | — |
