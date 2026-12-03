# Prototipo analítico de señales de riesgo en SECOP II (Bogotá D.C., 2024-2025)

Código del trabajo de grado "Prototipo analítico para la identificación y visualización de señales de riesgo en procesos de contratación publicados en SECOP II: aplicación en las entidades registradas en Bogotá D.C. de 2024 a 2025" (UNAD, Especialización en Ciencia de Datos y Analítica Digital).

> Las alertas priorizan contratos para una revisión posterior. **No demuestran irregularidades ni corrupción.**

## Qué hace
1. Calcula tres señales con reglas explícitas, inspiradas en el SATI de Bogotá:
   - **Señal 1** : contratación directa alta en la entidad (entidades con al menos 30 contratos y porcentaje de directa en el percentil 90 o más; se marcan sus contratos directos).
   - **Señal 2** : el contrato supera la anualidad (termina en un año posterior al de la firma).
   - **Señal 3** : contratos simultáneos del mismo contratista (traslape estricto, exige fecha de inicio real).
2. Marca anomalías con Isolation Forest (200 árboles, contaminación 5 %, semilla 42) sobre valor (log), plazo, número de contratos del contratista y % de directa de la entidad.
3. Calcula un puntaje transparente `S = 2·I1 + 0,5·I2 + 1,5·I3 + 2·A` y un ranking con desempate reproducible.
4. Corre las pruebas de evaluación (sensibilidad de umbrales y pesos, robustez del modelo, comparación con LOF y con una regla robusta, escenarios territoriales, muestra para revisión documental).
5. Genera los CSV que alimentan el tablero de Power BI.

# Cómo reproducir
Con un solo flujo, desde el portal de datos abiertos hasta los resultados:
```bash
pip install -r requirements.txt

# 1. Descargar y limpiar (Bogotá, como en el trabajo). Ver cómo se escribe cada departamento:
python descargar_y_limpiar.py --listar-departamentos
python descargar_y_limpiar.py --departamento "Distrito Capital de Bogotá" --salida data/SECOP_II_limpio.csv

# 2. Calcular señales, modelo, ranking, evaluación, tablas para Power BI y gráficas
python pipeline_secop.py data/SECOP_II_limpio.csv --salida salidas \
       --externas-archivo data/externas_verificadas.csv
```
Resultados: `salidas/reporte.md` (todas las cifras del documento), `salidas/evaluacion/` (tablas en CSV), `salidas/graficas/` (tres gráficas PNG), `salidas/powerbi/` (insumos del tablero; ver `docs/tablero_powerbi.md`) y `salidas/entorno.json` (versiones, parámetros y huella SHA-256 del archivo de entrada).

**Otro departamento** (por ejemplo, Antioquia):
```bash
python descargar_y_limpiar.py --departamento "Antioquia" --salida data/SECOP_II_limpio_antioquia.csv
python pipeline_secop.py data/SECOP_II_limpio_antioquia.csv --salida salidas_antioquia --territorio Antioquia
```
Con `--territorio` distinto de Bogotá D.C. se desactiva la regla de entidades externas (es propia de Bogotá) y la comparación con las cifras del cuaderno. El periodo se cambia con `--periodo DESDE HASTA`. Los resultados de otro territorio no son comparables con los del trabajo.

**Qué esperar de una repetición.** El portal cambia con el tiempo (contratos nuevos, estados que se actualizan), de modo que quien descargue hoy obtendrá cifras cercanas, pero no idénticas, a las del documento. Las cifras del documento quedan respaldadas por el archivo de trabajo original y su huella SHA-256 (`data/README.md`). El script de descarga reconstruye la limpieza (selección de 42 columnas, sin identificadores vacíos, sin filas duplicadas y sin valores vacíos del contrato) y deja un registro de pasos junto al archivo (`*_limpieza.md`); no se puede garantizar que coincida registro por registro con la limpieza original.

Opciones del pipeline: `--rapido` (menos semillas), `--sin-lof`, `--s3-inclusivo`, `--s3-sin-requerir-inicio`, `--con-valor-cero`, `--territorio`, `--periodo`, `--regla-externas`.

El tablero de Power BI no se puede generar por línea de comandos: se abre con Power BI Desktop y se apunta a la carpeta `salidas/powerbi/` (ver `docs/tablero_powerbi.md`). Las gráficas de `salidas/graficas/` reproducen las páginas 2 y 3 sin necesidad de Power BI.

## Verificación
El pipeline imprime una tabla con las cifras del cuaderno original (señal 1 = 23.980, señal 2 = 104.763, señal 3 = 42.204) frente a las obtenidas, y, con `--comparar-con`, cuenta cuántos contratos difieren uno por uno.

## Estructura
```
descargar_y_limpiar.py       descarga desde datos.gov.co, selección de las 42 columnas y limpieza
pipeline_secop.py            cálculo único de señales, modelo, ranking, evaluación, gráficas y exportes
notebooks/01_exploracion_y_senales.ipynb   exploración (EDA) y figuras; misma lógica de las señales
docs/decisiones_metodologicas.md           decisiones y definiciones
docs/tablero_powerbi.md                    modelo, medidas DAX y granularidad del tablero
data/                        datos (no versionados) y data/externas_verificadas.csv (lista verificada, sí versionada)
resultados/                  reporte y tablas exportadas que respaldan las cifras del documento
```

## Decisiones clave
Ver `docs/decisiones_metodologicas.md`.

## Limitaciones
No incorpora la señal de único proponente (requiere la base de procesos). No se actualiza sola. No fue validado con usuarios. Las alertas dependen de umbrales y pesos definidos por la autora; su sensibilidad se reporta en la evaluación.

## Datos personales
El repositorio no incluye datos. Los identificadores de contratistas que aparezcan en tablas de ejemplo van anonimizados.

## Cita y licencia
Autora: Juliana Sofía Gómez Hernández. Licencia del código: MIT (ver `LICENSE`). Los datos de origen son datos abiertos de Colombia Compra Eficiente y se rigen por su propia licencia.

## Verificación de entidades externas (Cundinamarca / Valle)

La regla de texto («cundinamarca|valle» en el nombre) es solo un filtro y no detecta entidades que figuran con sigla. El pipeline genera
`salidas/evaluacion/entidades_para_verificar.csv` con todas las entidades. Complete `verificacion_manual` (`Externa confirmada`, `Distrital` o
`No determinable`) y `fuente`, guárdelo (por ejemplo como `data/externas_verificadas.csv`) y ejecute:

```
python pipeline_secop.py SECOP_II_limpio.csv --salida salidas --externas-archivo data/externas_verificadas.csv
```

Con esa opción el escenario "sin externas" usa la lista verificada en lugar de la regla de texto.
