# Tablero de Power BI: modelo, medidas y granularidad

Este documento describe cómo se arma el tablero a partir de las tablas que exporta `pipeline_secop.py` (carpeta `salidas/powerbi/`). El archivo `.pbix` no se versiona porque contiene los datos.

> Las alertas priorizan contratos para una revisión posterior. **No demuestran irregularidades.** Las tres señales del SATI se muestran separadas de la marca de anomalía, que es un resultado del modelo y no una cuarta señal.

## 1. Tablas y granularidad

| Archivo | Una fila por | Contenido |
|---|---|---|
| `contratos_alertas.csv` | contrato | Identificador, entidad, sector, modalidad, año, valor, plazo, señales 1 a 3 (`s1`, `s2`, `s3`), `n_senales`, puntaje, `anomalia_score`, `es_anomalia`, `evaluable_modelo`, `puntaje_total`, `ranking`, `motivo` y `entidad_norm`. El `ranking` queda vacío en los contratos que no se evalúan (valor cero, plazo no válido). |
| `entidades_resumen.csv` | entidad | Contratos, porcentaje de contratación directa, umbral, si la entidad está en alerta de la señal 1, contratos con dos o más señales y porcentajes por señal. |
| `dim_entidad.csv` | entidad | Dimensión común: código, nombre, sector y `grupo_territorial` («Bogotá D.C.» o «Externa verificada», según la lista `data/externas_verificadas.csv`). |
| `senales_resumen.csv` | señal | Totales por señal. Es una tabla fija: no responde a los segmentadores. |
| `verificacion_tablero.csv` | nivel de filtro | Cifras esperadas en total, por año y por sector, para probar el tablero. No se relaciona con nada. |

`entidad_norm` es el nombre de la entidad pensado para mostrar (mayúsculas, sin tildes, sin signos sobrantes). Es solo presentación; la llave es `Codigo Entidad`.

## 2. Relaciones

- `dim_entidad[Codigo Entidad]` → `contratos_alertas[Codigo Entidad]`: uno a varios, filtro en una sola dirección.
- `dim_entidad[Codigo Entidad]` → `entidades_resumen[Codigo Entidad]`: uno a varios (o uno a uno), filtro en una sola dirección.
- `senales_resumen`, `verificacion_tablero` y la tabla auxiliar `Senales` no tienen relaciones.

## 3. Carga de datos (Power Query)

- Los CSV se leen con codificación UTF-8 y configuración regional **Inglés (EE. UU.)**, para que el punto se lea como separador decimal.
- `Codigo Entidad` se limpia quitando los puntos (los códigos se leen como números enteros de nueve dígitos, por ejemplo `701645202`), igual en las tres tablas que lo usan, para que las relaciones coincidan.
- `Valor del Contrato` se carga como entero (se descarta el `.0` final); `evaluable_modelo` se convierte de `True`/`False` a 1/0.

## 4. Medidas (DAX)

Se definen una sola vez, sobre `contratos_alertas`, de modo que todas las páginas responden a los mismos segmentadores (entidad, sector y grupo territorial).

```
Contratos            = COUNTROWS(contratos_alertas)
Valor total          = SUM(contratos_alertas[Valor del Contrato])
Señal 1              = CALCULATE(COUNTROWS(contratos_alertas), contratos_alertas[s1] = 1)
Señal 2              = CALCULATE(COUNTROWS(contratos_alertas), contratos_alertas[s2] = 1)
Señal 3              = CALCULATE(COUNTROWS(contratos_alertas), contratos_alertas[s3] = 1)
Con 2+ señales       = CALCULATE([Contratos], contratos_alertas[n_senales] >= 2)
% con 2+ señales     = DIVIDE([Con 2+ señales], [Contratos])
Anomalías            = CALCULATE([Contratos], contratos_alertas[es_anomalia] = 1)
```

«2+ señales» significa **dos o más señales** del SATI (la anomalía no cuenta como señal).

Para el gráfico de contratos según la señal activada se usa una tabla auxiliar sin relaciones y una medida que elige la cifra:

```
Senales = DATATABLE("Señal", STRING, "Orden", INTEGER, {
  {"Señal 1: contratación directa", 1},
  {"Señal 2: supera la anualidad", 2},
  {"Señal 3: contratos simultáneos", 3},
  {"Anomalía del modelo", 4}})

Contratos por señal = SWITCH(SELECTEDVALUE(Senales[Orden]),
                             1, [Señal 1], 2, [Señal 2], 3, [Señal 3], 4, [Anomalías])
```

## 5. Páginas

1. Resumen general. 2. Señales por contrato. 3. Señales por entidad (quince entidades con mayor proporción de contratos con dos o más señales, con al menos 30 contratos). 4. Detalle por entidad. 5. Contratos priorizados (filtro `ranking` ≤ 100). 6. Cómo leer este tablero.

## 6. Pruebas

Con todos los segmentadores en «Todas», el tablero debe dar:

| Medida | Valor esperado |
|---|---|
| Contratos | 235.562 |
| Con 2+ señales | 31.208 |
| Anomalías | 11.709 |
| Señal 1 / Señal 2 / Señal 3 | 23.980 / 104.763 / 42.194 |

Con un sector elegido, las cifras deben coincidir con la fila de ese sector en `verificacion_tablero.csv` (nivel «Sector»), que trae los nombres con mayúsculas y minúsculas normales. Las tarjetas abrevian los números (por ejemplo «2 mil»); para comparar, usar una tabla, que muestra el valor completo.

## 7. Limitaciones del tablero

- El ranking de contratos es global y se calcula en el código con todas las entidades registradas en Bogotá. Filtrar por grupo territorial selecciona contratos, pero no recalcula umbrales, señales ni ranking; el escenario sin entidades externas se reporta en el documento (Tabla 17) y en `salidas/evaluacion/`.
- No se actualiza solo: depende de volver a ejecutar el pipeline y recargar los datos. No se validó con usuarios.
