# Reporte del pipeline — SECOP II, Bogotá D.C., 2024-2025

## 0. Entorno y versión del archivo

- Archivo: `SECOP_II_limpio.csv` (814805455 bytes), modificado 2026-09-19T17:22:05
- SHA-256: `e2e86189f730e0aea9c05ad8e6e0f9e67f35d08f386dd9bed329324e0b615dce`
- Python 3.13.9, pandas 2.3.3, numpy 2.3.5, scipy 1.18.1, scikit-learn 1.7.2
- Parámetros: {"periodo": [2024, 2025], "min_contratos": 30, "percentil": 0.9, "pesos": {"s1": 2.0, "s2": 0.5, "s3": 1.5, "a": 2.0}, "contaminacion": 0.05, "n_arboles": 200, "semilla": 42, "plazo_max_dias": 3650, "s3_estricto": true, "s3_requiere_inicio": true, "s3_excluir_cancelados": false, "excluir_valor_cero": true, "top_k": 100, "regla_externas": "cundinamarca|valle", "externas_archivo": "C:\\Users\\Usuario\\jupyter salidas\\externas_verificadas.csv"}

## 1. Flujo de datos y calidad

**Flujo 863.243 → base de análisis**

| paso | registros |
|---|---|
| Registros del histórico (archivo de entrada) | 863243 |
| Sin fecha de firma ni de inicio (no se puede ubicar en el tiempo) | -62159 |
| Fuera del periodo 2024-2025 | -565522 |
| ID de contrato repetido dentro del periodo (se conserva el primero) | 0 |
| Contratos del periodo (base de análisis) | 235562 |

Contratos del periodo sin fecha de firma: 1 (se usa la fecha de inicio como sustituto).
**Detalle de los contratos sin fecha de firma**

| ID Contrato | Nombre Entidad | Fecha de Inicio del Contrato | anio |
|---|---|---|---|
| CO1.PCCNTR.705977 | INSTITUTO DE DESARROLLO URBANO | 2024-01-10 00:00:00 | 2024.00 |

**Calidad: cada problema y unión sin doble conteo**

| problema | contratos | pct_del_total |
|---|---|---|
| sin_fecha_firma | 1 | 0.00 |
| sin_fecha_inicio | 673 | 0.29 |
| sin_fecha_fin | 0 | 0.00 |
| proveedor_no_identificado | 485 | 0.21 |
| valor_cero | 862 | 0.37 |
| valor_ausente | 0 | 0.00 |
| fin_anterior_al_inicio | 20 | 0.01 |
| plazo_mayor_3650_dias | 13 | 0.01 |
| UNIÓN (contratos con al menos un problema, sin doble conteo) | 1939 | 0.82 |

**Intersecciones entre problemas de calidad (diagonal = total de cada problema)**

| index | sin_fecha_firma | sin_fecha_inicio | sin_fecha_fin | proveedor_no_identificado | valor_cero | valor_ausente | fin_anterior_al_inicio | plazo_mayor_3650_dias |
|---|---|---|---|---|---|---|---|---|
| sin_fecha_firma | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1 |
| sin_fecha_inicio | 0 | 673 | 0 | 7 | 95 | 0 | 0 | 0 |
| sin_fecha_fin | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| proveedor_no_identificado | 0 | 7 | 0 | 485 | 12 | 0 | 0 | 0 |
| valor_cero | 1 | 95 | 0 | 12 | 862 | 0 | 0 | 2 |
| valor_ausente | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fin_anterior_al_inicio | 0 | 0 | 0 | 0 | 0 | 0 | 20 | 0 |
| plazo_mayor_3650_dias | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 13 |

**Patrones de problemas simultáneos (1 = presente)**

| patron sin_fecha_firma|sin_fecha_inicio|proveedor_no_identificado|valor_cero|fin_anterior_al_inicio|plazo_mayor_3650_dias | contratos |
|---|---|
| 000100 | 755 |
| 010000 | 573 |
| 001000 | 468 |
| 010100 | 93 |
| 000010 | 20 |
| 000001 | 11 |
| 001100 | 10 |
| 011000 | 5 |
| 011100 | 2 |
| 100101 | 1 |
| 000101 | 1 |


## 2. Valor y plazo: distribución

**Cuartiles, IQR y percentiles**

| variable | anio | n | media | p25 | p50 | p75 | IQR | p90 | p99 | max |
|---|---|---|---|---|---|---|---|---|---|---|
| valor (COP), todos | Total | 235562 | 145370764 | 16800000 | 29751000 | 50611898 | 33811898 | 89468651 | 1646665394 | 972027205599 |
| valor (COP), todos | 2024 | 119370 | 116617804 | 13440000 | 23859000 | 39375000 | 25935000 | 64547000 | 1190070370 | 972027205599 |
| valor (COP), todos | 2025 | 116192 | 174910155 | 22544000 | 37766667 | 62961930 | 40417930 | 103100700 | 2129101500 | 504891526130 |
| valor (COP), solo > 0 | Total | 234700 | 145904678 | 16910000 | 29796000 | 50715000 | 33805000 | 89835000 | 1659097079 | 972027205599 |
| valor (COP), solo > 0 | 2024 | 118994 | 116986296 | 13500000 | 23962790 | 39476766 | 25976766 | 64714067 | 1194766201 | 972027205599 |
| valor (COP), solo > 0 | 2025 | 115706 | 175644830 | 22706460 | 37844100 | 63000000 | 40293540 | 103300000 | 2140167011 | 504891526130 |
| plazo (días), válidos | Total | 235497 | 224 | 121 | 204 | 308 | 187 | 364 | 579 | 3380 |
| plazo (días), válidos | 2024 | 119355 | 185 | 103 | 151 | 262 | 159 | 347 | 533 | 3380 |
| plazo (días), válidos | 2025 | 116142 | 265 | 180 | 272 | 333 | 153 | 395 | 637 | 3221 |

**Valor por contrato por sector (solo valor > 0; los 12 sectores con más contratos). Ver CSV completo**

| Sector | count | 50% | IQR | 90% | valor_total |
|---|---|---|---|---|---|
| Salud y Protección Social | 77225 | 22960414 | 30044032 | 72478032 | 6321553721183 |
| Servicio Público | 41506 | 27000000 | 27406864 | 71083334 | 3961104342161 |
| Inclusión Social y Reconciliación | 26612 | 36496334 | 24414497 | 71066667 | 3777668179634 |
| Transporte | 15188 | 43164000 | 68092182 | 163738033 | 4797230597041 |
| Cultura | 14294 | 33820500 | 35743249 | 87240000 | 1494660792675 |
| No aplica/No pertenece | 14064 | 34089934 | 41320333 | 102763860 | 4442069761188 |
| Ambiente y Desarrollo Sostenible | 10513 | 27985000 | 33160807 | 81000000 | 1172746011258 |
| Educación Nacional | 9738 | 52626000 | 55021000 | 129736250 | 4069273930434 |
| Vivienda, Ciudad y Territorio | 7477 | 39000000 | 47754282 | 115500000 | 2024773691739 |
| Hacienda y Crédito Público | 3643 | 36270000 | 41117024 | 109162000 | 578761580080 |
| Industria | 3384 | 32177990 | 31333400 | 89692960 | 353152962240 |
| Planeación | 3324 | 32383110 | 42987495 | 95967900 | 273422116574 |

Histogramas guardados en `evaluacion/histogramas_valor_plazo.png`.

## 3. Categorías de modalidad y efecto de agrupar

**Todas las categorías de SECOP II (conteos y totales)**

| categoria_SECOP | contratos | pct | valor_total |
|---|---|---|---|
| Contratación directa | 160864 | 68.29 | 12104900297705.58 |
| Contratación régimen especial | 65024 | 27.60 | 3658772393506.73 |
| Mínima cuantía | 2616 | 1.11 | 95117111465.97 |
| Contratación régimen especial (con ofertas) | 2234 | 0.95 | 4928380511759.29 |
| Selección abreviada subasta inversa | 1215 | 0.52 | 1476647382795.28 |
| Contratación Directa (con ofertas) | 1118 | 0.47 | 3010415840882.66 |
| Selección Abreviada de Menor Cuantía | 864 | 0.37 | 465600403366.48 |
| Concurso de méritos abierto | 654 | 0.28 | 1111356475475.77 |
| Licitación pública | 572 | 0.24 | 2555527689144.42 |
| Licitación pública Obra Publica | 382 | 0.16 | 4798501584184.41 |
| Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes | 17 | 0.01 | 35002519254.00 |
| Enajenación de bienes con subasta | 1 | 0.00 | 45470487.00 |
| Concurso de méritos con precalificación | 1 | 0.00 | 3560326208.00 |

Suma de contratos: 235562 (debe ser 235562). Categorías con menos de 0,5 %: 8, que suman 1.53 %.
**Efecto de agrupar la contratación directa «con ofertas» sobre la señal 1**

| variante | entidades_marcadas | umbral | contratos_marcados | jaccard_vs_base_entidades |
|---|---|---|---|---|
| Solo «Contratación directa» (base) | 13 | 0.978 | 23980 | 1.000 |
| Agrupando «Contratación Directa (con ofertas)» | 13 | 0.980 | 24010 | 1.000 |


## Cálculo base

Contratos: 235562 | entidades: 150 | valor total: 34,243,828,006,236 COP | S1: 23980 | S2: 104763 | S3: 42194 | anomalías: 11709

## Verificación frente al cuaderno original

**Cifras del cuaderno (23.980 / 104.763 / 42.204) frente a esta corrida**

| señal | esperado_cuaderno | obtenido | diferencia | coincide |
|---|---|---|---|---|
| s1 | 23980 | 23980 | 0 | SÍ |
| s2 | 104763 | 104763 | 0 | SÍ |
| s3 | 42204 | 42194 | -10 | NO |


## 4. Señal 1: sensibilidad del umbral

Método del percentil: pandas `quantile` con interpolación lineal sobre las entidades con al menos 30 contratos (121 de 150). Umbral base = 97.78 %. Se marcan las entidades con porcentaje ≥ umbral (los empates con el umbral se incluyen: 1 entidad(es) exactamente en el umbral).
**Mínimo de contratos × percentil (la base es 30 y 0,90)**

| min_contratos | percentil | entidades_elegibles | umbral_pct | entidades_marcadas | contratos_marcados | jaccard_contratos_vs_base |
|---|---|---|---|---|---|---|
| 20 | 0.850 | 123 | 97.243 | 19 | 43019 | 0.557 |
| 20 | 0.900 | 123 | 97.747 | 13 | 23980 | 1.000 |
| 20 | 0.950 | 123 | 98.705 | 7 | 5877 | 0.245 |
| 30 | 0.850 | 121 | 97.318 | 19 | 43019 | 0.557 |
| 30 | 0.900 | 121 | 97.778 | 13 | 23980 | 1.000 |
| 30 | 0.950 | 121 | 98.709 | 7 | 5877 | 0.245 |
| 50 | 0.850 | 111 | 97.347 | 17 | 40146 | 0.596 |
| 50 | 0.900 | 111 | 97.778 | 12 | 23937 | 0.998 |
| 50 | 0.950 | 111 | 98.688 | 6 | 5834 | 0.243 |

Variante por grupos comparables: percentil 90 calculado DENTRO de cada sector (sectores con menos de 5 entidades elegibles no generan alerta): 14 entidades marcadas, 32136 contratos, Jaccard de contratos frente a la base = 0.263.
**Entidades marcadas por la señal 1, con número exacto de contratos directos**

| entidad | contratos | directos | pct_directa | pct_directa_valor |
|---|---|---|---|---|
| .SECRETARÍA DISTRITAL DE SALUD. | 95 | 95 | 100.00 | 100.00 |
| DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA DE INTEGRACION REGIONAL | 43 | 43 | 100.00 | 100.00 |
| DEPARTAMENTO DE CUNDINAMARCA - SECRETARÍA DE COMPETITIVIDAD Y DESARROLLO ECONÓMICO | 149 | 149 | 100.00 | 100.00 |
| SECRETARÍA DE VIVIENDA | 257 | 255 | 99.22 | 98.78 |
| DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA JURIDICA | 86 | 85 | 98.84 | 99.72 |
| IDACO | 2375 | 2345 | 98.74 | 98.00 |
| SECRETARIA GENERAL Y DE CERCANIA AL CIUDADANO | 2943 | 2905 | 98.71 | 94.39 |
| SECRETARÍA DE PROSPECTIVA E INTEGRACIÓN TERRITORIAL | 225 | 222 | 98.67 | 98.59 |
| AGENCIA DE COMERCIALIZACIÓN Y DE COMPETITIVIDAD PARA EL DESARROLLO REGIONAL - ACODER | 987 | 973 | 98.58 | 82.01 |
| DEPARTAMENTO DE CUNDINAMARCA- SECRETARIA DE SALUD | 2753 | 2709 | 98.40 | 97.89 |
| IDRD - ENTIDAD OFICIAL. | 7966 | 7829 | 98.28 | 40.19 |
| INSTITUTO DISTRITAL PARA LA PROTECCIÓN DE LA NIÑEZ Y LA JUVENTUD - IDIPRON* | 5962 | 5842 | 97.99 | 67.03 |
| SECRETARÍA DE MOVILIDAD CONTEMPORANEA | 540 | 528 | 97.78 | 90.39 |

Suma de directos de las entidades marcadas = 23980; contratos totales de esas entidades = 24381. La señal 1 marca SOLO los contratos directos de esas entidades (23980), no todos sus contratos.

## 5. Señal 2: prevalencia por mes, tipo de contrato y sector

**Prevalencia de la señal 2 por mes de firma (efecto mecánico: lo firmado a fin de año cruza la vigencia)**

| mes_firma | contratos | activan_s2 | prevalencia |
|---|---|---|---|
| 1 | 32093 | 10105 | 31.5 |
| 2 | 40353 | 14092 | 34.9 |
| 3 | 25981 | 6742 | 25.9 |
| 4 | 20227 | 7265 | 35.9 |
| 5 | 15343 | 6086 | 39.7 |
| 6 | 9003 | 2415 | 26.8 |
| 7 | 10714 | 4044 | 37.7 |
| 8 | 16164 | 7121 | 44.1 |
| 9 | 16154 | 9794 | 60.6 |
| 10 | 21240 | 13497 | 63.5 |
| 11 | 14621 | 11265 | 77.0 |
| 12 | 13636 | 12337 | 90.5 |

**Prevalencia de la señal 2 por tipo de contrato (los 10 con más contratos)**

| tipo de contrato | contratos | activan_s2 | prevalencia |
|---|---|---|---|
| Prestación de servicios | 218489 | 94107 | 43.1 |
| Otro | 8102 | 4753 | 58.7 |
| Compraventa | 2163 | 719 | 33.2 |
| Suministros | 1867 | 1169 | 62.6 |
| Decreto 092 de 2017 | 1302 | 868 | 66.7 |
| Obra | 973 | 884 | 90.9 |
| Arrendamiento de inmuebles | 750 | 548 | 73.1 |
| Comodato | 737 | 702 | 95.3 |
| Interventoría | 438 | 425 | 97.0 |
| Seguros | 331 | 299 | 90.3 |

**Prevalencia de la señal 2 por sector (los 10 con más contratos)**

| sector | contratos | activan_s2 | prevalencia |
|---|---|---|---|
| Salud y Protección Social | 77278 | 34966 | 45.2 |
| Servicio Público | 41948 | 17578 | 41.9 |
| Inclusión Social y Reconciliación | 26623 | 15942 | 59.9 |
| Transporte | 15241 | 10522 | 69.0 |
| Cultura | 14317 | 8153 | 56.9 |
| No aplica/No pertenece | 14107 | 3419 | 24.2 |
| Ambiente y Desarrollo Sostenible | 10528 | 3370 | 32.0 |
| Educación Nacional | 9801 | 4479 | 45.7 |
| Vivienda, Ciudad y Territorio | 7506 | 2469 | 32.9 |
| Hacienda y Crédito Público | 3649 | 657 | 18.0 |

**Prevalencia de la señal 2 por modalidad (los 10 con más contratos)**

| modalidad | contratos | activan_s2 | prevalencia |
|---|---|---|---|
| Contratación directa | 160847 | 67362 | 41.9 |
| Contratación régimen especial | 65009 | 30960 | 47.6 |
| Mínima cuantía | 2615 | 1280 | 48.9 |
| Contratación régimen especial (con ofertas) | 2234 | 1419 | 63.5 |
| Selección abreviada subasta inversa | 1215 | 823 | 67.7 |
| Contratación Directa (con ofertas) | 1118 | 634 | 56.7 |
| Selección Abreviada de Menor Cuantía | 864 | 721 | 83.4 |
| Concurso de méritos abierto | 654 | 622 | 95.1 |
| Licitación pública | 572 | 549 | 96.0 |
| Licitación pública Obra Publica | 382 | 376 | 98.4 |


## 6. Señal 3: definición, variantes y normalización

**Señal 3 según las decisiones de definición (la de la base está en la configuración)**

| traslape | exige_fecha_inicio | excluye_cancelados | incluye_contratos_fuera_del_periodo | evaluables | contratos_en_alerta | pct_sobre_evaluables | pct_sobre_total |
|---|---|---|---|---|---|---|---|
| estricto (<) | sí | no | no | 234378 | 42194 | 18.00 | 17.91 |
| estricto (<) | sí | no | sí | 234378 | 44857 | 19.14 | 19.04 |
| estricto (<) | sí | sí | no | 234378 | 42194 | 18.00 | 17.91 |
| estricto (<) | sí | sí | sí | 234378 | 44857 | 19.14 | 19.04 |
| estricto (<) | no, usa firma | no | no | 235044 | 42708 | 18.17 | 18.13 |
| estricto (<) | no, usa firma | no | sí | 235044 | 45379 | 19.31 | 19.26 |
| estricto (<) | no, usa firma | sí | no | 235044 | 42708 | 18.17 | 18.13 |
| estricto (<) | no, usa firma | sí | sí | 235044 | 45379 | 19.31 | 19.26 |
| inclusivo (<=) | sí | no | no | 234378 | 42943 | 18.32 | 18.23 |
| inclusivo (<=) | sí | no | sí | 234378 | 47343 | 20.20 | 20.10 |
| inclusivo (<=) | sí | sí | no | 234378 | 42943 | 18.32 | 18.23 |
| inclusivo (<=) | sí | sí | sí | 234378 | 47343 | 20.20 | 20.10 |
| inclusivo (<=) | no, usa firma | no | no | 235044 | 43469 | 18.49 | 18.45 |
| inclusivo (<=) | no, usa firma | no | sí | 235044 | 47873 | 20.37 | 20.32 |
| inclusivo (<=) | no, usa firma | sí | no | 235044 | 43469 | 18.49 | 18.45 |
| inclusivo (<=) | no, usa firma | sí | sí | 235044 | 47873 | 20.37 | 20.32 |

Variante base: traslape estricto, exige fecha de inicio. Evaluables: 234378; en alerta: 42194 (18.00 % de los evaluables; 17.91 % del total); contratistas distintos: 11572.
**Contratos en alerta por tipo de contratista**

| persona | contratos | pct |
|---|---|---|
| Persona jurídica (NIT) | 13562 | 32.14 |
| Persona natural (CC, CE, otros) | 28632 | 67.86 |

Contratos interadministrativos (por la justificación/tipo): 4839 = 11.47 % de los 42194 contratos en alerta.
**Mayores montos entre contratos simultáneos (id anonimizado; verificar identificación, monto y duplicidades en el registro original)**

| id_anonimo | persona | contratos | entidades | valor_total | valor_max | posibles_duplicados |
|---|---|---|---|---|---|---|
| 83186d50 | Persona natural (CC, CE, otros) | 68 | 4 | 141068976685 | 22766127979 | 0 |
| 5f2eef66 | Persona natural (CC, CE, otros) | 12 | 1 | 18651143415 | 11085805386 | 1 |
| 53ec4c05 | Persona natural (CC, CE, otros) | 34 | 5 | 16772732294 | 6083362457 | 0 |
| 0c6ece24 | Persona natural (CC, CE, otros) | 12 | 10 | 15500719599 | 6258760000 | 0 |
| 351395c6 | Persona natural (CC, CE, otros) | 2 | 1 | 12444330617 | 6988798260 | 0 |
| c5b572c2 | Persona natural (CC, CE, otros) | 12 | 7 | 10243823935 | 3403572982 | 0 |
| b6589fc6 | Persona natural (CC, CE, otros) | 11 | 4 | 4060779106 | 2323240000 | 0 |
| f2ef86cd | Persona natural (CC, CE, otros) | 2 | 2 | 3890590193 | 2500000000 | 0 |
| c4cf7737 | Persona natural (CC, CE, otros) | 5 | 3 | 3254858531 | 1571130000 | 0 |
| f09921fe | Persona natural (CC, CE, otros) | 4 | 3 | 1518555362 | 897006510 | 0 |
| b0fcf168 | Persona jurídica (NIT) | 107 | 45 | 1241086837420 | 504891526130 | 0 |
| 00611bd3 | Persona jurídica (NIT) | 3 | 3 | 973327190626 | 972027205599 | 0 |
| 94574d98 | Persona jurídica (NIT) | 129 | 42 | 718333002803 | 234291550443 | 0 |
| 1720f627 | Persona jurídica (NIT) | 19 | 12 | 403523101351 | 264041297819 | 0 |
| 6eb73835 | Persona jurídica (NIT) | 35 | 7 | 364503611563 | 112160879185 | 0 |
| b940c5df | Persona jurídica (NIT) | 19 | 16 | 338239826009 | 337512000000 | 0 |
| 1296da0d | Persona jurídica (NIT) | 38 | 10 | 330363047579 | 120723161087 | 0 |
| b73cbd65 | Persona jurídica (NIT) | 31 | 16 | 322269527648 | 81006038422 | 0 |
| 01d72a03 | Persona jurídica (NIT) | 76 | 19 | 314370135713 | 30036997773 | 1 |
| 1a0ea058 | Persona jurídica (NIT) | 43 | 11 | 307168098448 | 91252861726 | 0 |

Correlación de Spearman entre el conteo absoluto de contratistas con simultáneos y su proporción sobre los contratistas evaluables de cada entidad (entidades con ≥ 30 contratos): -0.089.
**Top 10 por conteo absoluto de contratistas con simultáneos, con su posición al normalizar**

| entidad | contratistas_eval | contratistas_s3 | pct_contratistas_s3 | rank_absoluto | rank_normalizado |
|---|---|---|---|---|---|
| SUBRED INTEGRADA DE SERVICIOS DE SALUD SUR OCCIDENTE ESE. | 8840 | 1773.0 | 20.1 | 1.0 | 82.0 |
| SUBRED INTEGRADA DE SERVICIOS DE SALUD SUR E.S.E.** | 7272 | 1498.0 | 20.6 | 2.0 | 77.0 |
| SUBRED INTEGRADA DE SERVICIOS DE SALUD NORTE E.S.E. (OFICIAL) | 8825 | 1482.0 | 16.8 | 3.0 | 94.0 |
| (Secretaría Distrital de Integración Social) | 11889 | 1311.0 | 11.0 | 4.0 | 111.0 |
| SUBRED INTEGRADA DE SERVICIO DE SALUD CENTRO ORIENTE E.S.E 1 | 6774 | 1303.0 | 19.2 | 5.0 | 86.0 |
| IDRD - ENTIDAD OFICIAL. | 4736 | 690.0 | 14.6 | 6.0 | 103.0 |
| SECRETARIA DE EDUCACION DEL DISTRITO | 3690 | 595.0 | 16.1 | 7.0 | 97.0 |
| SECRETARÍA DISTRITAL DE MOVILIDAD | 3936 | 560.0 | 14.2 | 8.0 | 104.0 |
| FONDO FINANCIERO DISTRITAL DE SALUD. | 2645 | 533.0 | 20.2 | 9.0 | 80.0 |
| INSTITUTO DISTRITAL PARA LA PROTECCIÓN DE LA NIÑEZ Y LA JUVENTUD - IDIPRON* | 2433 | 427.0 | 17.6 | 10.0 | 88.0 |

**Top 10 por proporción (normalizado por el número de contratistas evaluables)**

| entidad | contratistas_eval | contratistas_s3 | pct_contratistas_s3 | rank_absoluto | rank_normalizado |
|---|---|---|---|---|---|
| CONTRALORIA DE CUNDINAMARCA | 30 | 24.0 | 80.0 | 99.0 | 1.0 |
| COLEGIO FRANCISCO DE PAULA SANTANDER IED | 31 | 19.0 | 61.3 | 102.0 | 2.0 |
| OPERADORA DISTRITAL DE TRANSPORTE S.A.S. | 103 | 59.0 | 57.3 | 82.0 | 3.0 |
| INPEC-CARCEL Y PENITENCIARIA DE MEDIA SEGURIDAD DE BOGOTA | 27 | 15.0 | 55.6 | 106.0 | 4.0 |
| COLEGIO GABRIEL BETANCOURT MEJIA I.E.D | 29 | 15.0 | 51.7 | 106.0 | 5.0 |
| COLEGIO DE CULTURA POPULAR IED | 32 | 15.0 | 46.9 | 106.0 | 6.0 |
| Colegio María Josefa Canelones I.E.D. | 20 | 9.0 | 45.0 | 110.0 | 7.0 |
| COLEGIO JOSE MANUEL RESTREPO IED | 27 | 12.0 | 44.4 | 109.0 | 8.0 |
| AGENCIA REGIONAL DE MOVILIDAD | 51 | 22.0 | 43.1 | 101.0 | 9.0 |
| DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA DE CIENCIA,TECNOLOGÍA E INNOVACIÓN | 88 | 36.0 | 40.9 | 91.0 | 10.0 |


## 7. Tablas 6 y 7 reconstruidas desde las mismas tres columnas binarias

**Tabla 6 (denominador = 235562 contratos del periodo)**

| señal | contratos_en_alerta | no_evaluables | pct_del_total |
|---|---|---|---|
| 1. Contratación directa (directos de entidades en alerta) | 23980 | 0 | 10.18 |
| 2. Supera la anualidad | 104763 | 33 | 44.47 |
| 3. Contratos simultáneos | 42194 | 1184 | 17.91 |

**Tabla 7**

| senales_activadas | contratos | pct_del_total |
|---|---|---|
| 0 | 97723 | 41.49 |
| 1 | 106631 | 45.27 |
| 2 | 29318 | 12.45 |
| 3 | 1890 | 0.80 |

**Verificación:** activaciones por señal = 170937; activaciones implícitas en la distribución (Σ k·n_k) = 170937; coinciden: SÍ. Contratos con 2 o más señales: 31208 (13.25 %).
Nota sobre «no evaluables»: señal 2 = fechas ausentes o incoherentes; señal 3 = proveedor no identificado, fechas incoherentes o sin fecha de inicio; señal 1 evalúa todas las entidades, pero solo se marcan las que tienen ≥ 30 contratos.

## 8. Contingencia señales × anomalía

**Contingencia exacta (porcentaje por fila sobre los contratos evaluables por el modelo)**

| n_senales | No anómalo | Anómalo | No evaluable | Total | pct_anomalo_sobre_evaluables |
|---|---|---|---|---|---|
| 0 | 96172 | 1416 | 135 | 97723 | 1.45 |
| 1 | 101527 | 4201 | 903 | 106631 | 3.97 |
| 2 | 23461 | 5515 | 342 | 29318 | 19.03 |
| 3 | 1295 | 577 | 18 | 1890 | 30.82 |
| Total | 222455 | 11709 | 1398 | 235562 | 5.00 |

Anomalías marcadas: 11709 (= 5 % de los 234164 evaluables, por construcción). Contratos no evaluables por el modelo: 1398 (valor cero, plazo no válido o proveedor sin identificar).

## 9. Sensibilidad del puntaje a los pesos

**Estabilidad del top 100 y del top 1000 (desempate: score continuo del modelo cuando el escenario incluye anomalía; ID en los demás casos) y correlación de rangos**

| escenario | top100_comunes_con_base | top1000_comunes_con_base | spearman_con_base | empatados_en_el_corte_del_top100 |
|---|---|---|---|---|
| Base (2,0 / 0,5 / 1,5 / 2,0) | 100 | 1000 | 1.000 | 1 |
| Pesos iguales (1/1/1/1) | 100 | 589 | 0.960 | 1 |
| Solo reglas, pesos base (sin anomalía) | 4 | 202 | 0.918 | 1872 |
| Solo reglas, pesos iguales | 4 | 202 | 0.885 | 1872 |
| Anomalía con doble peso (4,0) | 100 | 1000 | 1.000 | 1 |
| Anualidad con peso 1,0 | 100 | 1000 | 1.000 | 1 |
| Anualidad con peso 0 (se excluye) | 76 | 997 | 0.849 | 1 |
| Simultáneos con peso 0,5 | 100 | 995 | 0.985 | 1 |
| Contratación directa con peso 1,0 | 100 | 940 | 0.992 | 1 |

Con puntaje discreto hay muchos empates; el desempate reproducible es: mayor puntaje total, luego mayor score continuo de anomalía, luego ID de contrato ascendente.

## 10. Modelo de anomalías: robustez y alternativas

**Comparación frente al modelo base: correlación de rangos, coincidencia del 5 % más atípico y % de atípicos por número de señales**

| variante | spearman_con_base | jaccard_top5pct | pct_anomalo_0_señales | pct_1 | pct_2 | pct_3 |
|---|---|---|---|---|---|---|
| Base: IF, 4 variables, 200 árboles, max_samples=256, semilla 42 | 1.000 | 1.000 | 1.451 | 3.973 | 19.030 | 30.823 |
| Semilla 1 | 0.988 | 0.891 | 1.365 | 4.025 | 19.216 | 29.487 |
| Semilla 2 | 0.990 | 0.912 | 1.485 | 3.865 | 19.337 | 30.449 |
| Semilla 3 | 0.987 | 0.881 | 1.728 | 3.825 | 18.791 | 28.472 |
| Semilla 4 | 0.991 | 0.903 | 1.504 | 3.967 | 19.005 | 28.793 |
| Semilla 5 | 0.990 | 0.898 | 1.632 | 4.028 | 18.332 | 29.060 |
| Semilla 6 | 0.987 | 0.891 | 1.725 | 3.928 | 18.370 | 29.327 |
| Semilla 7 | 0.986 | 0.867 | 1.620 | 3.866 | 18.912 | 29.915 |
| Semilla 8 | 0.987 | 0.893 | 1.631 | 3.938 | 18.646 | 29.327 |
| Semilla 9 | 0.988 | 0.913 | 1.407 | 3.972 | 19.257 | 29.701 |
| Semilla 10 | 0.979 | 0.861 | 1.912 | 3.827 | 18.115 | 29.220 |
| max_samples=128 | 0.991 | 0.856 | 1.816 | 3.606 | 19.157 | 30.556 |
| max_samples=1024 | 0.985 | 0.722 | 2.313 | 4.010 | 16.376 | 24.893 |
| max_samples=4096 | 0.975 | 0.645 | 2.630 | 4.130 | 14.871 | 24.840 |
| IF solo con valor (log) y plazo | 0.672 | 0.426 | 2.280 | 4.511 | 14.736 | 23.718 |
| IF SIN variables asociadas a las señales (log_valor, log_dias_adicionados, es_pyme, pago_adelantado, liquidacion) | 0.556 | 0.311 | 1.654 | 3.908 | 18.971 | 24.840 |
| Regla robusta: máximo |z robusto| (mediana/MAD) de valor (log) y plazo | 0.684 | 0.410 | 3.005 | 3.897 | 14.371 | 26.229 |
| LOF (35 vecinos, variables escaladas con mediana/IQR) | 0.092 | 0.020 | 4.867 | 5.019 | 5.484 | 3.365 |

Estabilidad ante la semilla (10 semillas): Spearman medio 0.9873 (mín. 0.9786); Jaccard medio del 5 % más atípico 0.891 (mín. 0.861).
**Contaminación 1 %, 5 % y 10 % (el score continuo es el mismo; solo cambia el corte). % de atípicos por número de señales**

| contaminacion | contratos_marcados | pct_0 | pct_1 | pct_2 | pct_3 |
|---|---|---|---|---|---|
| 1 % | 2342 | 0.10 | 0.66 | 4.75 | 9.19 |
| 5 % | 11709 | 1.45 | 3.97 | 19.03 | 30.82 |
| 10 % | 23417 | 5.44 | 8.72 | 28.24 | 37.77 |


## 11. Aporte del modelo frente a las reglas solas

**Coincidencia top-k entre ranking de reglas solas, de anomalía sola y combinado**

| k | reglas_y_combinado | anomalia_y_combinado | reglas_y_anomalia | anadidos_por_el_modelo_al_combinado | empatados_en_el_corte_de_las_reglas |
|---|---|---|---|---|---|
| 100 | 4 | 2 | 0 | 96 | 1872 |
| 1000 | 202 | 95 | 23 | 798 | 1872 |

**Composición del top 100 combinado**

| n_senales | es_anomalia | contratos |
|---|---|---|
| 3 | 1 | 100 |

**Entidades que concentran el top 100**

| Nombre Entidad | contratos_en_top100 |
|---|---|
| SECRETARIA GENERAL Y DE CERCANIA AL CIUDADANO | 66 |
| DEPARTAMENTO DE CUNDINAMARCA- SECRETARIA DE SALUD | 12 |
| SECRETARÍA DE VIVIENDA | 7 |
| AGENCIA DE COMERCIALIZACIÓN Y DE COMPETITIVIDAD PARA EL DESARROLLO REGIONAL - ACODER | 6 |
| SECRETARÍA DE MOVILIDAD CONTEMPORANEA | 5 |
| IDRD - ENTIDAD OFICIAL. | 2 |
| IDACO | 1 |
| SECRETARÍA DE PROSPECTIVA E INTEGRACIÓN TERRITORIAL | 1 |

**Sectores que concentran el top 100**

| Sector | contratos_en_top100 |
|---|---|
| No aplica/No pertenece | 67 |
| Salud y Protección Social | 12 |
| Vivienda, Ciudad y Territorio | 7 |
| agricultura | 6 |
| Transporte | 5 |
| Cultura | 2 |
| Planeación | 1 |

Contratos distintos con puntaje máximo (3 señales + anomalía) entre los rankeables: 577.

## 12. Delimitación territorial: con y sin las entidades externas

**Criterio de externas usado en este escenario: lista verificada (C:\Users\Usuario\jupyter salidas\externas_verificadas.csv): 30 entidades confirmadas como externas.** Las filas siguientes describen ese grupo.
Entidades externas según la lista verificada: 30 entidades, 18753 contratos (7.96 %). **Esta regla es solo un filtro de texto; el CSV `entidades_externas_candidatas.csv` debe verificarse entidad por entidad contra un registro oficial (columna `verificacion_manual`).**
**Tasas con denominadores explícitos (escenario con todas las entidades)**

| grupo | contratos | con_2_o_mas | pct_con_2_o_mas |
|---|---|---|---|
| Resto | 216809 | 26706 | 12.32 |
| Entidades candidatas a externas | 18753 | 4502 | 24.01 |

Control: 31208 = total de contratos con 2 o más señales (31208).
**Escenarios territoriales (umbrales, señales, modelo y ranking recalculados en cada uno)**

| escenario | contratos | entidades | umbral_s1_pct | entidades_s1 | s1 | s2 | s3 | con_2_o_mas | pct_con_2_o_mas | anomalias |
|---|---|---|---|---|---|---|---|---|---|---|
| Todas las entidades (base) | 235562 | 150 | 97.78 | 13 | 23980 | 104763 | 42194 | 31208 | 13.25 | 11709 |
| Sin las entidades candidatas a externas | 216809 | 120 | 97.40 | 10 | 32621 | 100145 | 36458 | 31926 | 14.73 | 10781 |

Top 100 del escenario sin externas vs. top 100 base, sin contar contratos de entidades externas: Jaccard = 0.403; contratos de entidades externas dentro del top 100 base: 19.
Entidades marcadas por la señal 1 — base: .SECRETARÍA DISTRITAL DE SALUD.; AGENCIA DE COMERCIALIZACIÓN Y DE COMPETITIVIDAD PARA EL DESARROLLO REGIONAL - ACODER; DEPARTAMENTO DE CUNDINAMARCA - SECRETARÍA DE COMPETITIVIDAD Y DESARROLLO ECONÓMICO; DEPARTAMENTO DE CUNDINAMARCA- SECRETARIA DE SALUD; DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA DE INTEGRACION REGIONAL; DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA JURIDICA; IDACO; IDRD - ENTIDAD OFICIAL.; INSTITUTO DISTRITAL PARA LA PROTECCIÓN DE LA NIÑEZ Y LA JUVENTUD - IDIPRON*; SECRETARIA GENERAL Y DE CERCANIA AL CIUDADANO; SECRETARÍA DE MOVILIDAD CONTEMPORANEA; SECRETARÍA DE PROSPECTIVA E INTEGRACIÓN TERRITORIAL; SECRETARÍA DE VIVIENDA.
Entidades marcadas por la señal 1 — sin externas: .SECRETARÍA DISTRITAL DE SALUD.; IDRD - ENTIDAD OFICIAL.; INSTITUTO DISTRITAL PARA LA PROTECCIÓN DE LA NIÑEZ Y LA JUVENTUD - IDIPRON*; SECRETARIA DE EDUCACION DEL DISTRITO; SECRETARIA DISTRITAL DE AMBIENTE; SECRETARIA DISTRITAL DE GOBIERNO 1; SECRETARIA GENERAL Y DE CERCANIA AL CIUDADANO; SECRETARÍA DE MOVILIDAD CONTEMPORANEA; SECRETARÍA DE PROSPECTIVA E INTEGRACIÓN TERRITORIAL; SECRETARÍA DE VIVIENDA.

## 13. Muestra para revisión documental acotada

Muestra: 25 contratos (10 priorizados del top 100, 5 con una señal, 10 sin señales). Archivo `evaluacion/muestra_revision_documental.csv` y criterios en `evaluacion/criterios_revision_documental.md`. La revisión la debe hacer la autora; el script no la hace.

## 14. Diccionario de variables y tratamiento de faltantes

`diccionario_variables.csv`: 42 variables originales y 18 derivadas. Las descripciones fueron redactadas a partir del nombre de cada columna: contrastarlas con el diccionario oficial de datos abiertos antes de anexarlas.
**Tratamiento de cada problema en cada señal y en el modelo**

| problema | contratos | señal 1 | señal 2 | señal 3 | modelo y ranking |
|---|---|---|---|---|---|
| Fecha de inicio ausente | 673 | Se evalúa normalmente (solo usa la modalidad) | Se evalúa con la fecha de referencia y la de fin; el plazo no interviene | NO evaluable (exige fecha de inicio real) | Se evalúa con el plazo calculado desde la firma |
| Valor igual a cero | 862 | Se evalúa normalmente | Se evalúa normalmente | Se evalúa normalmente | Excluido del modelo y del ranking |
| Proveedor no identificado | 485 | Se evalúa normalmente | Se evalúa normalmente | NO evaluable (no se agrupa como un solo contratista) | Excluido del modelo |
| Fechas incoherentes (fin < inicio o plazo > 10 años) | 33 | Se evalúa normalmente | No se marca (no evaluable) | NO evaluable | No evaluable (plazo no válido) |


## 15. Archivos para Power BI

Carpeta `powerbi/`: `contratos_alertas.csv` (una fila por contrato), `entidades_resumen.csv` (una fila por entidad), `senales_resumen.csv`, `dim_entidad.csv` (dimensión común) y `verificacion_tablero.csv` (cifras esperadas por año y por sector para probar los filtros).
**Cifras de control del tablero (total y por año)**

| nivel | filtro | contratos | valor_total | con_2_o_mas_senales | anomalias |
|---|---|---|---|---|---|
| Total | Todos | 235562 | 34243828006236 | 31208 | 11709 |
| Año | 2024 | 119370 | 13920667297483 | 15059 | 5152 |
| Año | 2025 | 116192 | 20323160708753 | 16149 | 6557 |


## 16. Ranking de entidades por proporción de contratos con 2 o más señales

**Top 10 (entidades con ≥ 30 contratos)**

| entidad | contratos | contratos_2mas | pct_alertados |
|---|---|---|---|
| IDRD - ENTIDAD OFICIAL. | 7966 | 6492 | 81.50 |
| INSTITUTO DE CAMINOS Y CONSTRUCCIONES DE CUNDINAMARCA - ICCU | 2466 | 1596 | 64.72 |
| INSTITUTO DISTRITAL PARA LA PROTECCIÓN DE LA NIÑEZ Y LA JUVENTUD - IDIPRON* | 5962 | 3049 | 51.14 |
| IDACO | 2375 | 1045 | 44.00 |
| DEPARTAMENTO DE CUNDINAMARCA- SECRETARIA DE SALUD | 2753 | 1174 | 42.64 |
| METRO DE BOGOTA SA | 399 | 127 | 31.83 |
| REGIONAL DE ASEGURAMIENTO EN SALUD No. 1 | 657 | 176 | 26.79 |
| AGENCIA DISTRITAL PARA LA EDUCACIÓN SUPERIOR, LA CIENCIA Y LA TECNOLOGÍA, ATENEA | 1100 | 281 | 25.55 |
| DEPARTAMENTO DE CUNDINAMARCA-SECRETARIA JURIDICA | 86 | 20 | 23.26 |
| DEPARTAMENTO ADMINISTRATIVO DEL SERVICIO CIVIL DISTRITAL | 318 | 73 | 22.96 |
