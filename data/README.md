# Datos (no incluidos en el repositorio)

`SECOP\_II\_limpio.csv` se excluye por tamaño (unos 815 MB) y porque contiene documentos de identificación de contratistas (datos personales). Sí se incluye `externas\_verificadas.csv` (lista de entidades externas con su fuente), que no contiene datos personales.

Archivos esperados en esta carpeta para reproducir:

* `SECOP\_II\_limpio.csv` — 863.243 registros, 42 columnas (entrada del pipeline).
* `SECOP\_II\_2024\_2025\_con\_senales.csv` — salida del cuaderno de señales, usada solo para verificar (opcional).
* `externas\_verificadas.csv` — entidades de la Gobernación de Cundinamarca y de la Gobernación del Valle registradas bajo Bogotá, verificadas por código de entidad (30 entidades confirmadas como externas).

## Procedencia

* Conjunto de datos: «SECOP II - Contratos Electrónicos», Agencia Nacional de Contratación Pública - Colombia Compra Eficiente, portal de Datos Abiertos Colombia.
* Enlace e identificador del conjunto: **https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h/explore/page/filter**.
* Filtros aplicados en la descarga: Departamento = Distrito Capital de Bogotá y Orden = Territorial. No se aplicaron filtros de fecha ni de estado contractual.
* Fecha de la descarga: entre el 17 y el 19 de septiembre de 2026 (la fecha de firma más reciente del archivo es el 17 de septiembre; el archivo se modificó el 19). No se conserva el registro de la consulta exacta.
* Variables: de 95 columnas de la descarga se conservaron 42. Se descartaron 4 vacías en el 100 % de los registros, 3 con 79 % a 94 % de valores vacíos y el resto por no ser necesarias para el análisis. Hay una columna que el portal hoy llama «Origen de los Recursos» y que en el archivo de trabajo se llama «Origen Recursos Detallado».
* Limpieza: sin identificadores de contrato ni filas duplicadas y sin valores vacíos en el valor del contrato. No se eliminaron registros por ausencia de fechas ni por valor cero. Los pasos exactos entre la descarga y el archivo de trabajo **no se conservan en un cuaderno**; el tratamiento posterior de fechas, valores y proveedores se hace en el código (`pipeline\_secop.py`).
* Huella SHA-256 de `SECOP\_II\_limpio.csv`: `e2e86189f730e0aea9c05ad8e6e0f9e67f35d08f386dd9bed329324e0b615dce`.
* Comprobación posterior: al contrastar el archivo de trabajo con una descarga nueva con los mismos filtros (806.305 registros), el 92,0 % de sus registros figura en ella; las diferencias corresponden sobre todo a contratos en Borrador y Cancelado, que la consulta actual ya no lista. En la base de análisis 2024-2025 (235.562 contratos) coinciden el 98,1 %. La reproducibilidad exacta se garantiza con el archivo y su huella, no con el enlace.

