# Resultados exportados

Tablas y reporte que respaldan las cifras del documento. **No contienen identificadores personales**: los contratistas aparecen con códigos anonimizados.

Copiar aquí, desde la carpeta `salidas/` que genera el pipeline:

- `reporte.md` — todas las cifras del capítulo de resultados.
- `evaluacion/` — tablas de evaluación (sensibilidad de umbrales y pesos, robustez del modelo, escenarios territoriales, diccionario de variables, indicadores descartados).
- `powerbi/` — solo `entidades_resumen.csv`, `senales_resumen.csv`, `dim_entidad.csv` y `verificacion_tablero.csv`.

`powerbi/contratos_alertas.csv` no contiene datos personales (identificador de contrato, entidad, sector, modalidad, valor, plazo, señales, puntaje, ranking y motivo). Se incluye comprimido (`contratos_alertas.zip`, el CSV pesa 54 MB) y se regenera con el pipeline. No subir ningún archivo con documentos de identificación de contratistas.
