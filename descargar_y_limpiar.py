# -*- coding: utf-8 -*-
"""
descargar_y_limpiar.py
Paso previo al pipeline: baja los contratos de SECOP II desde el portal de Datos Abiertos (datos.gov.co, conjunto
«SECOP II - Contratos Electrónicos», identificador jbjy-vk9h), deja las 42 columnas que usa el análisis con los
nombres que espera `pipeline_secop.py` y escribe `SECOP_II_limpio.csv`.

USO
    # ver cómo se escribe cada departamento en el portal (con sus conteos)
    python descargar_y_limpiar.py --listar-departamentos

    # Bogotá (los filtros del trabajo): departamento = Distrito Capital de Bogotá, orden = Territorial
    python descargar_y_limpiar.py --departamento "Distrito Capital de Bogotá" --salida data/SECOP_II_limpio.csv

    # otro departamento
    python descargar_y_limpiar.py --departamento "Antioquia" --salida data/SECOP_II_limpio_antioquia.csv

    # limpiar un archivo ya descargado con la API (sin conexión)
    python descargar_y_limpiar.py --desde-csv descarga_api.csv --salida data/SECOP_II_limpio.csv

Notas
  * No se filtra por fecha por defecto: la señal 3 usa como contexto los contratos de años anteriores del mismo
    contratista, así que bajar solo 2024-2025 la cambiaría. `--desde-anio` existe para pruebas rápidas.
  * El portal cambia con el tiempo (contratos nuevos, estados que se actualizan): quien repita la descarga hoy obtendrá
    cifras cercanas, pero no idénticas, a las del trabajo. La referencia exacta del trabajo es su archivo y su huella SHA-256.
  * Para descargar más rápido y sin límite de peticiones se puede definir la variable de entorno SODA_APP_TOKEN
    (token gratuito de datos.gov.co).
  * Se conservan las columnas de proveedor (el pipeline las necesita) y se anonimizan al reportar. Con `--minimizar`
    se omiten las columnas de datos personales del representante legal, que el análisis no usa.
"""
import argparse
import io
import os
import sys
import time
import urllib.parse
import urllib.request

import pandas as pd

DATASET = "jbjy-vk9h"
BASE = f"https://www.datos.gov.co/resource/{DATASET}.csv"
PAGINA = 50000

# campo de la API  ->  nombre que usa el pipeline (42 columnas, en el orden del archivo de trabajo)
COLUMNAS = [
    ("nombre_entidad", "Nombre Entidad"),
    ("nit_entidad", "Nit Entidad"),
    ("departamento", "Departamento"),
    ("orden", "Orden"),
    ("sector", "Sector"),
    ("rama", "Rama"),
    ("entidad_centralizada", "Entidad Centralizada"),
    ("id_contrato", "ID Contrato"),
    ("estado_contrato", "Estado Contrato"),
    ("codigo_de_categoria_principal", "Codigo de Categoria Principal"),
    ("descripcion_del_proceso", "Descripcion del Proceso"),
    ("tipo_de_contrato", "Tipo de Contrato"),
    ("modalidad_de_contratacion", "Modalidad de Contratacion"),
    ("justificacion_modalidad_de", "Justificacion Modalidad de Contratacion"),
    ("fecha_de_firma", "Fecha de Firma"),
    ("fecha_de_inicio_del_contrato", "Fecha de Inicio del Contrato"),
    ("fecha_de_fin_del_contrato", "Fecha de Fin del Contrato"),
    ("tipodocproveedor", "TipoDocProveedor"),
    ("documento_proveedor", "Documento Proveedor"),
    ("proveedor_adjudicado", "Proveedor Adjudicado"),
    ("es_grupo", "Es Grupo"),
    ("es_pyme", "Es Pyme"),
    ("habilita_pago_adelantado", "Habilita Pago Adelantado"),
    ("liquidaci_n", "Liquidación"),
    ("obligaci_n_ambiental", "Obligación Ambiental"),
    ("obligaciones_postconsumo", "Obligaciones Postconsumo"),
    ("reversion", "Reversion"),
    ("valor_del_contrato", "Valor del Contrato"),
    ("espostconflicto", "EsPostConflicto"),
    ("urlproceso", "URLProceso"),
    ("dias_adicionados", "Dias adicionados"),
    ("puntos_del_acuerdo", "Puntos del Acuerdo"),
    ("pilares_del_acuerdo", "Pilares del Acuerdo"),
    ("nombre_representante_legal", "Nombre Representante Legal"),
    ("nacionalidad_representante_legal", "Nacionalidad Representante Legal"),
    ("tipo_de_identificaci_n_representante_legal", "Tipo de Identificación Representante Legal"),
    ("identificaci_n_representante_legal", "Identificación Representante Legal"),
    ("g_nero_representante_legal", "Género Representante Legal"),
    ("ultima_actualizacion", "Ultima Actualizacion"),
    ("codigo_entidad", "Codigo Entidad"),
    ("codigo_proveedor", "Codigo Proveedor"),
    ("origen_de_los_recursos", "Origen Recursos Detallado"),
]
PERSONALES_NO_USADOS = ["Nombre Representante Legal", "Nacionalidad Representante Legal",
                        "Tipo de Identificación Representante Legal", "Identificación Representante Legal",
                        "Género Representante Legal"]
FECHAS = ["Fecha de Firma", "Fecha de Inicio del Contrato", "Fecha de Fin del Contrato", "Ultima Actualizacion"]


def pedir(params, reintentos=5):
    url = BASE + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    cab = {"User-Agent": "secop-riesgo/1.0"}
    if os.environ.get("SODA_APP_TOKEN"):
        cab["X-App-Token"] = os.environ["SODA_APP_TOKEN"]
    for i in range(reintentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=180) as r:
                return r.read()
        except Exception as e:                                  # red caída, límite de peticiones, etc.
            espera = 5 * (i + 1)
            print(f"  aviso: {e}. Reintento en {espera} s ({i + 1}/{reintentos})", file=sys.stderr)
            time.sleep(espera)
    sys.exit("No se pudo consultar el portal. Revisa la conexión o intenta más tarde.")


def listar_departamentos():
    datos = pedir({"$select": "departamento, count(*) as contratos", "$group": "departamento", "$order": "contratos DESC"})
    t = pd.read_csv(io.BytesIO(datos), dtype=str, encoding="utf-8")
    print("Escriba el departamento exactamente como aparece (columna departamento):\n")
    print(t.to_string(index=False))


def reparar_texto(t):
    """Si el nombre viene con caracteres raros (VaupÃ©s por Vaupés, por abrir un UTF-8 como si fuera Windows-1252), lo corrige."""
    if any(m in t for m in ("Ã", "Â")):
        try:
            return t.encode("cp1252").decode("utf-8")
        except Exception:
            pass
    return t


def condiciones(a):
    # comparaciones en mayúsculas para no depender de cómo vengan escritas; las tildes sí deben coincidir
    dep = a.departamento.replace("'", "''")
    c = [f"upper(departamento) = upper('{dep}')"]
    if a.orden:
        c.append(f"upper(orden) = upper('{a.orden.replace(chr(39), chr(39) * 2)}')")
    if a.desde_anio:
        c.append(f"(fecha_de_firma >= '{a.desde_anio}-01-01T00:00:00' OR "
                 f"(fecha_de_firma IS NULL AND fecha_de_inicio_del_contrato >= '{a.desde_anio}-01-01T00:00:00'))")
    return " AND ".join(c)


def descargar(a, campos):
    donde = condiciones(a)
    n = pd.read_csv(io.BytesIO(pedir({"$select": "count(*) as n", "$where": donde})), dtype=str)["n"].iloc[0]
    print(f"Contratos que cumplen el filtro: {int(n):,}".replace(",", "."))
    if int(n) == 0:
        sys.exit("El filtro no devolvió contratos. Use --listar-departamentos para ver cómo se escribe el departamento.")
    trozos, off = [], 0
    while True:
        datos = pedir({"$select": ",".join(campos), "$where": donde, "$order": ":id", "$limit": PAGINA, "$offset": off})
        t = pd.read_csv(io.BytesIO(datos), dtype=str, encoding="utf-8", keep_default_na=False, na_values=[""])
        trozos.append(t)
        off += len(t)
        print(f"  descargados {off:,} de {int(n):,}".replace(",", "."), flush=True)
        if len(t) < PAGINA:
            break
    return pd.concat(trozos, ignore_index=True)


def formatear_fecha(s):
    """Fechas del portal (2026-01-16T21:17:23.257) -> mm/dd/aaaa, el formato del archivo de trabajo."""
    return pd.to_datetime(s, errors="coerce").dt.strftime("%m/%d/%Y")


def limpiar(df, minimizar, log):
    faltan = [c for c, _ in COLUMNAS if c not in df.columns]
    if faltan:
        sys.exit(f"La descarga no trae estos campos: {faltan}. El portal pudo cambiar los nombres; revise COLUMNAS.")
    log.append(("Registros descargados", len(df)))
    df = df[[c for c, _ in COLUMNAS]].rename(columns=dict(COLUMNAS))
    n = len(df)
    df = df[df["ID Contrato"].notna() & (df["ID Contrato"].str.strip() != "")]
    log.append(("Sin identificador de contrato (se eliminan)", -(n - len(df))))
    n = len(df)
    df = df.drop_duplicates()
    log.append(("Filas completamente duplicadas (se eliminan)", -(n - len(df))))
    df["Valor del Contrato"] = pd.to_numeric(df["Valor del Contrato"], errors="coerce")
    n = len(df)
    df = df[df["Valor del Contrato"].notna()]
    log.append(("Sin valor del contrato (se eliminan)", -(n - len(df))))
    for c in FECHAS:
        df[c] = formatear_fecha(df[c])
    df["Nombre Entidad"] = df["Nombre Entidad"].astype(str).str.strip()
    if minimizar:
        df = df.drop(columns=PERSONALES_NO_USADOS)
        log.append(("Columnas de datos personales del representante legal omitidas (--minimizar)", -len(PERSONALES_NO_USADOS)))
    log.append(("Registros en el archivo limpio", len(df)))
    return df.reset_index(drop=True)


def main():
    for f in (sys.stdout, sys.stderr):
        try:
            f.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listar-departamentos", action="store_true")
    ap.add_argument("--departamento", default="Distrito Capital de Bogotá",
                    help="como figura en el portal; use --listar-departamentos")
    ap.add_argument("--orden", default="Territorial", help='orden de la entidad (por defecto "Territorial"; vacío = todos)')
    ap.add_argument("--desde-anio", type=int, default=None, help="solo para pruebas: limita la descarga (afecta el contexto de la señal 3)")
    ap.add_argument("--desde-csv", default=None, help="limpia un CSV ya descargado con los nombres de campo de la API, sin conectarse")
    ap.add_argument("--salida", default="data/SECOP_II_limpio.csv")
    ap.add_argument("--minimizar", action="store_true", help="omite las columnas de datos personales del representante legal")
    a = ap.parse_args()
    a.departamento = reparar_texto(a.departamento)
    if a.listar_departamentos:
        return listar_departamentos()
    if a.desde_csv:
        df = pd.read_csv(a.desde_csv, dtype=str, encoding="utf-8", keep_default_na=False, na_values=[""])
    else:
        df = descargar(a, [c for c, _ in COLUMNAS])
    log = []
    limpio = limpiar(df, a.minimizar, log)
    os.makedirs(os.path.dirname(os.path.abspath(a.salida)), exist_ok=True)
    limpio.to_csv(a.salida, index=False, encoding="utf-8")
    ruta_log = os.path.splitext(a.salida)[0] + "_limpieza.md"
    with open(ruta_log, "w", encoding="utf-8") as f:
        f.write("# Limpieza de la descarga\n\n")
        f.write(f"- Conjunto: SECOP II - Contratos Electrónicos (`{DATASET}`), consultado el {time.strftime('%Y-%m-%d')}.\n")
        if not a.desde_csv:
            f.write(f"- Filtros: departamento = {a.departamento}; orden = {a.orden or 'todos'}"
                    + (f"; desde {a.desde_anio}" if a.desde_anio else "; sin filtro de fechas") + ".\n")
        f.write("\n| Paso | Registros |\n|---|---:|\n")
        for k, v in log:
            f.write(f"| {k} | {v:,} |\n".replace(",", "."))
    print("\n".join(f"{k}: {v:,}".replace(",", ".") for k, v in log))
    print(f"\nListo: {a.salida} (y el registro de pasos en {ruta_log}).")


if __name__ == "__main__":
    main()
