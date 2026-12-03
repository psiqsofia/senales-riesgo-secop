# -*- coding: utf-8 -*-
"""
pipeline_secop.py
Pipeline reproducible del prototipo analítico (SECOP II, entidades registradas en Bogotá D.C., 2024-2025).

Genera, a partir de UNA sola corrida y con los mismos datos de entrada:
  - las tablas que consume Power BI (carpeta  <salida>/powerbi)
  - las pruebas de evaluación del método pedidas en la revisión (carpeta <salida>/evaluacion)
  - un reporte en texto (<salida>/reporte.md) con todas las cifras que van al documento

USO (terminal):
    python pipeline_secop.py SECOP_II_limpio.csv --salida salidas
USO (Jupyter):
    %run pipeline_secop.py SECOP_II_limpio.csv --salida salidas

Opciones útiles:
    --rapido                  menos semillas y sin comparaciones pesadas (para probar)
    --sin-lof                 omite la comparación con LOF (es la parte más lenta)
    --objetivo-s3 42204       avisa cuál variante de la señal 3 reproduce esa cifra
    --s3-inclusivo            la señal 3 cuenta como simultáneos los extremos coincidentes (<=)
    --s3-sin-requerir-inicio  la señal 3 usa la fecha de firma cuando falta la de inicio
    --con-valor-cero          conserva los contratos de valor cero en el modelo y en el ranking
"""
import argparse
import hashlib
import itertools
import json
import os
import platform
import re
import sys
import unicodedata
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.stats import spearmanr
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler

warnings.filterwarnings("ignore")

# ----------------------------------------------------------------------------------------------
# CONFIGURACIÓN
# ----------------------------------------------------------------------------------------------
COL = {
    "id": "ID Contrato",
    "entidad": "Nombre Entidad",
    "cod_entidad": "Codigo Entidad",
    "sector": "Sector",
    "modalidad": "Modalidad de Contratacion",
    "f_firma": "Fecha de Firma",
    "f_inicio": "Fecha de Inicio del Contrato",
    "f_fin": "Fecha de Fin del Contrato",
    "valor": "Valor del Contrato",
    "proveedor": "Documento Proveedor",
    "prov_nom": "Proveedor Adjudicado",
    "tipo_doc": "TipoDocProveedor",
    "estado": "Estado Contrato",
    "tipo": "Tipo de Contrato",
    "justif": "Justificacion Modalidad de Contratacion",
    "descr": "Descripcion del Proceso",
    "url": "URLProceso",
    "dias_adic": "Dias adicionados",
    "pyme": "Es Pyme",
    "pago_adel": "Habilita Pago Adelantado",
    "liquid": "Liquidación",
}
CFG = dict(
    periodo=(2024, 2025),
    min_contratos=30,            # señal 1: mínimo de contratos por entidad
    percentil=0.90,              # señal 1: percentil de corte
    pesos=dict(s1=2.0, s2=0.5, s3=1.5, a=2.0),   # S = 2·I1 + 0,5·I2 + 1,5·I3 + 2·A  (rango 0 a 6)
    contaminacion=0.05,
    n_arboles=200,
    semilla=42,
    plazo_max_dias=3650,
    s3_estricto=True,
    s3_requiere_inicio=True,
    s3_excluir_cancelados=False,
    excluir_valor_cero=True,
    top_k=100,
    regla_externas=r"cundinamarca|valle",   # solo aplica a Bogotá; con otro territorio usar --regla-externas ""
    territorio="Bogotá D.C.",
    verifica_cuaderno=True,                 # las cifras esperadas (23.980 / 104.763 / 42.204) son de Bogotá 2024-2025
)
# Valores que NO son proveedores reales (mismos del cuaderno original)
TOKENS_SIN_PROVEEDOR = ["sin descripcion", "sin descripción", "no definido", "no aplica", "n/a", "nan", ""]
MODALIDADES_DIRECTA = ["Contratación directa"]      # texto exacto de SECOP II
ESPERADO_CUADERNO = dict(s1=23980, s2=104763, s3=42204)   # cifras del cuaderno señales_secop (verificación)
EPS = 1e-3   # el score continuo del modelo solo desempata (nunca altera el orden del puntaje)


# ----------------------------------------------------------------------------------------------
# UTILIDADES
# ----------------------------------------------------------------------------------------------
def norm(s):
    s = s.astype(str).str.lower().str.strip()
    return s.str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii")


def parse_fecha(s):
    r = pd.to_datetime(s, format="%m/%d/%Y", errors="coerce")
    if r.isna().mean() > 0.5 and s.notna().mean() > 0.5:      # formato distinto al esperado
        r = pd.to_datetime(s, errors="coerce")
    return r


def md(df, index=False, nd=2, maxfilas=None):
    d = df.reset_index() if index else df.copy()
    if maxfilas:
        d = d.head(maxfilas)

    def fmt(v):
        if isinstance(v, (float, np.floating)):
            return "" if pd.isna(v) else f"{v:.{nd}f}"
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)

    cols = [str(c) for c in d.columns]
    filas = [[fmt(v) for v in r] for r in d.itertuples(index=False, name=None)]
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    out += ["| " + " | ".join(f) + " |" for f in filas]
    return "\n".join(out)


class Reporte:
    def __init__(self, ruta):
        self.ruta, self.l = ruta, []

    def _a(self, t):
        self.l.append(t)
        print(t, flush=True)

    def h(self, t, n=2):
        self._a("\n" + "#" * n + " " + t + "\n")

    def p(self, t):
        self._a(t)

    def t(self, df, titulo=None, nd=2, index=False, maxfilas=None):
        if titulo:
            self._a(f"**{titulo}**\n")
        self._a(md(df, index=index, nd=nd, maxfilas=maxfilas) + "\n")

    def guardar(self):
        with open(self.ruta, "w", encoding="utf-8") as f:
            f.write("\n".join(self.l))


def anon(x):
    return hashlib.sha1(str(x).encode("utf-8")).hexdigest()[:8]


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if (a | b) else np.nan


# ----------------------------------------------------------------------------------------------
# CARGA Y PREPARACIÓN
# ----------------------------------------------------------------------------------------------
def cargar(ruta):
    df = pd.read_csv(ruta, low_memory=False)
    obligatorias = ["id", "entidad", "cod_entidad", "sector", "modalidad", "f_firma", "f_inicio", "f_fin", "valor", "proveedor"]
    faltan = [COL[k] for k in obligatorias if COL[k] not in df.columns]
    if faltan:
        sys.exit(f"Faltan columnas obligatorias en el CSV: {faltan}. Ajusta el diccionario COL.")
    for k in ("f_firma", "f_inicio", "f_fin"):
        df[COL[k]] = parse_fecha(df[COL[k]])
    df[COL["valor"]] = pd.to_numeric(df[COL["valor"]], errors="coerce")
    return df


def derivar(d):
    """Columnas derivadas. Definiciones idénticas a las del cuaderno original:
    - plazo_dias = fin - inicio REAL (queda vacío si no hay fecha de inicio)
    - fecha_sospechosa = plazo < 0 o > 10 años (los vacíos NO se consideran sospechosos)
    - proveedor válido = ni el documento ni el nombre están en la lista de marcadores
    Para el modelo se usa aparte plazo_modelo (con la firma como inicio si falta), sin imputar."""
    d["ini_real"] = d[COL["f_inicio"]]
    d["ini"] = d["ini_real"].fillna(d["fecha_ref"])
    d["fin"] = d[COL["f_fin"]]
    d["plazo_dias"] = (d["fin"] - d["ini_real"]).dt.days
    d["fecha_sospechosa"] = (d["plazo_dias"] < 0) | (d["plazo_dias"] > CFG["plazo_max_dias"])
    d["fechas_ok"] = ~d["fecha_sospechosa"]
    d["plazo_modelo"] = (d["fin"] - d["ini"]).dt.days
    d["plazo_modelo_ok"] = d["plazo_modelo"].between(0, CFG["plazo_max_dias"])
    d["prov"] = d[COL["proveedor"]].astype(str)
    doc = d[COL["proveedor"]].astype(str).str.strip().str.lower()
    ok = ~doc.isin(TOKENS_SIN_PROVEEDOR)
    if COL["prov_nom"] in d.columns:
        ok &= ~d[COL["prov_nom"]].astype(str).str.strip().str.lower().isin(TOKENS_SIN_PROVEEDOR)
    d["prov_ok"] = ok
    return d


def preparar(raw):
    d = raw.copy()
    d[COL["entidad"]] = d[COL["entidad"]].astype(str).str.replace("\x96", "-", regex=False).str.strip()
    d["fecha_ref"] = d[COL["f_firma"]].fillna(d[COL["f_inicio"]])
    d["ref_por_inicio"] = d[COL["f_firma"]].isna() & d[COL["f_inicio"]].notna()
    d["anio"] = d["fecha_ref"].dt.year
    n0 = len(d)
    sin_ref = int(d["fecha_ref"].isna().sum())
    en_periodo = d["anio"].between(*CFG["periodo"])
    fuera = int((~en_periodo & d["fecha_ref"].notna()).sum())
    n_dup = int(d.loc[en_periodo, COL["id"]].duplicated().sum())
    flujo = [("Registros del histórico (archivo de entrada)", n0),
             ("Sin fecha de firma ni de inicio (no se puede ubicar en el tiempo)", -sin_ref),
             (f"Fuera del periodo {CFG['periodo'][0]}-{CFG['periodo'][1]}", -fuera),
             (f"ID de contrato repetido dentro del periodo (se conserva el primero)", -n_dup),
             ("Contratos del periodo (base de análisis)", int(en_periodo.sum()) - n_dup)]
    hist = derivar(d.copy())
    per = hist[en_periodo].drop_duplicates(subset=COL["id"], keep="first").copy()
    # etiqueta de entidad: el nombre más frecuente de cada código (una entidad = un código)
    etq = per.groupby(COL["cod_entidad"])[COL["entidad"]].agg(lambda x: x.value_counts().index[0])
    per[COL["entidad"]] = per[COL["cod_entidad"]].map(etq).fillna(per[COL["entidad"]])
    ctx = hist[~en_periodo & hist["fecha_ref"].notna() & hist["fechas_ok"] & hist["prov_ok"]
               & hist["ini_real"].notna() & hist["fin"].notna()].copy()
    d2 = per.copy()
    m = norm(d2[COL["modalidad"]])
    d2["es_directa"] = d2[COL["modalidad"]].isin(MODALIDADES_DIRECTA)
    d2["es_directa_amp"] = m.str.startswith("contratacion directa")
    est = norm(d2[COL["estado"]]) if COL["estado"] in d2.columns else pd.Series("", index=d2.index)
    d2["cancelado"] = est.str.contains("cancel|anulad", regex=True)
    just = norm(d2[COL["justif"]]) if COL["justif"] in d2.columns else pd.Series("", index=d2.index)
    tipo = norm(d2[COL["tipo"]]) if COL["tipo"] in d2.columns else pd.Series("", index=d2.index)
    d2["es_interadmin"] = just.str.contains("interadministrativ") | tipo.str.contains("interadministrativ")
    td = norm(d2[COL["tipo_doc"]]) if COL["tipo_doc"] in d2.columns else pd.Series("", index=d2.index)
    d2["persona"] = np.where(td.str.contains("nit"), "Persona jurídica (NIT)", "Persona natural (CC, CE, otros)")
    if CFG["regla_externas"]:
        d2["externa"] = norm(d2[COL["entidad"]]).str.contains(CFG["regla_externas"], regex=True)
    else:
        d2["externa"] = False
    if CFG.get("externas_archivo"):
        ver = pd.read_csv(CFG["externas_archivo"], dtype=str, encoding="utf-8-sig")
        cc = [c for c in ver.columns if norm(pd.Series([c])).iloc[0].replace(" ", "") in ("codigoentidad", "codentidad")]
        vc = [c for c in ver.columns if "verificacion" in norm(pd.Series([c])).iloc[0]]
        if not cc or not vc:
            raise SystemExit("--externas-archivo necesita las columnas 'Codigo Entidad' y 'verificacion_manual'.")
        v = norm(ver[vc[0]].fillna(""))
        cods = set(ver.loc[v.str.startswith("externa"), cc[0]].astype(str).str.strip())
        d2["externa"] = d2[COL["cod_entidad"]].astype(str).str.strip().isin(cods)
        CFG["externas_origen"] = f"lista verificada ({CFG['externas_archivo']}): {len(cods)} entidades confirmadas como externas"
    d2 = d2.reset_index(drop=True)
    return d2, ctx, flujo


# ----------------------------------------------------------------------------------------------
# SEÑALES
# ----------------------------------------------------------------------------------------------
def calc_s1(d, min_c, pct, col_directa="es_directa", por_sector=False):
    cod = COL["cod_entidad"]
    ent = d.groupby(cod).agg(entidad=(COL["entidad"], "first"), sector=(COL["sector"], "first"),
                             contratos=(COL["id"], "count"), directos=(col_directa, "sum"),
                             valor_total=(COL["valor"], "sum")).reset_index()
    vd = d[COL["valor"]].where(d[col_directa], 0).groupby(d[cod]).sum().rename("valor_directo")
    ent = ent.merge(vd, left_on=cod, right_index=True, how="left")
    ent["pct_directa"] = ent["directos"] / ent["contratos"]
    ent["pct_directa_valor"] = ent["valor_directo"] / ent["valor_total"].replace(0, np.nan)
    elig = ent["contratos"] >= min_c
    if not por_sector:
        ent["umbral"] = ent.loc[elig, "pct_directa"].quantile(pct)
    else:
        thr = ent[elig].groupby("sector")["pct_directa"].quantile(pct)
        n_s = ent[elig].groupby("sector").size()
        ent["umbral"] = ent["sector"].map(thr)
        ent.loc[ent["sector"].map(n_s).fillna(0) < 5, "umbral"] = np.nan
    ent["elegible"] = elig
    ent["en_alerta"] = elig & (ent["pct_directa"] >= ent["umbral"])
    return ent


def simultaneos(d, estricto, requiere_inicio, excl_cancel, ctx=None):
    """Marca contratos que se traslapan con otro del mismo contratista.
    Comparación exacta: ordenado por inicio, un contrato se traslapa con alguno anterior si su inicio es menor
    que el máximo fin previo, y con alguno posterior si el inicio del siguiente es menor que su fin."""
    m = d["fechas_ok"] & d["prov_ok"] & d["fin"].notna()
    if requiere_inicio:
        m &= d["ini_real"].notna()
    if excl_cancel:
        m &= ~d["cancelado"]
    a = d.loc[m, ["prov", "ini", "fin"]].copy()
    a["_idx"] = a.index
    a["_per"] = True
    if ctx is not None and len(ctx):
        c = ctx[["prov", "ini", "fin"]].copy()
        c["_idx"] = -1
        c["_per"] = False
        a = pd.concat([a, c], ignore_index=True)
    a = a.sort_values(["prov", "ini", "fin"], kind="mergesort").reset_index(drop=True)
    a["_ini"] = a["ini"].values.astype("datetime64[ns]").astype("int64")
    a["_fin"] = a["fin"].values.astype("datetime64[ns]").astype("int64")
    g = a.groupby("prov", sort=False)
    a["_cm"] = g["_fin"].cummax()
    prev_max = a.groupby("prov", sort=False)["_cm"].shift()
    nxt_ini = a.groupby("prov", sort=False)["_ini"].shift(-1)
    if estricto:
        ov = (a["_ini"] < prev_max) | (nxt_ini < a["_fin"])
    else:
        ov = (a["_ini"] <= prev_max) | (nxt_ini <= a["_fin"])
    flag = pd.Series(0, index=d.index)
    flag.loc[a.loc[ov & a["_per"], "_idx"].values] = 1
    eva = pd.Series(False, index=d.index)
    eva.loc[a.loc[a["_per"], "_idx"].values] = True
    return flag, eva


NOMBRES_SENAL = {"s1": "Señal 1: contratación directa alta en la entidad",
                 "s2": "Señal 2: supera la anualidad",
                 "s3": "Señal 3: contratos simultáneos del contratista"}


def features(d):
    return pd.DataFrame({
        "log_valor": np.log1p(d[COL["valor"]].clip(lower=0)),                    # ln(1 + valor)
        "plazo_dias": d["plazo_modelo"].where(d["plazo_modelo_ok"]),
        "n_contratos_contratista": d["n_contratos_contratista"],
        "pct_directa_entidad": d["pct_directa"],
    })


def entrenar_if(X, semilla, contaminacion, n_arboles, max_samples="auto"):
    m = IsolationForest(n_estimators=n_arboles, max_samples=max_samples, contamination=contaminacion,
                        random_state=semilla, n_jobs=-1)
    m.fit(X)
    s = -m.score_samples(X)               # s(x, n) en (0, 1]: más cerca de 1 = más aislado
    return s, (m.predict(X) == -1), m


def calcular(d_in, ctx, cfg=CFG, semilla=None, ent_override=None):
    """Calcula señales, modelo, puntaje y ranking. Devuelve (df, ent, info)."""
    d = d_in.copy().reset_index(drop=True)
    cod = COL["cod_entidad"]
    semilla = cfg["semilla"] if semilla is None else semilla
    ent = calc_s1(d, cfg["min_contratos"], cfg["percentil"])
    alert = set(ent.loc[ent["en_alerta"], cod])
    d["pct_directa"] = d[cod].map(ent.set_index(cod)["pct_directa"])
    d["s1"] = (d["es_directa"] & d[cod].isin(alert)).astype(int)
    d["s2"] = ((d["fin"].dt.year > d["anio"]) & d["fechas_ok"]).astype(int)
    d["s3"], d["s3_evaluable"] = simultaneos(d, cfg["s3_estricto"], cfg["s3_requiere_inicio"],
                                              cfg["s3_excluir_cancelados"], ctx=None)
    d["n_senales"] = d[["s1", "s2", "s3"]].sum(axis=1)
    w = cfg["pesos"]
    d["puntaje"] = w["s1"] * d["s1"] + w["s2"] * d["s2"] + w["s3"] * d["s3"]
    d["n_contratos_contratista"] = d.groupby("prov")[COL["id"]].transform("count").where(d["prov_ok"])
    X = features(d)
    ev = X.notna().all(axis=1)
    if cfg["excluir_valor_cero"]:
        ev &= d[COL["valor"]] > 0
    d["evaluable_modelo"] = ev.astype(int)
    d["anomalia_score"] = np.nan
    d["es_anomalia"] = 0
    s, flag, modelo = entrenar_if(X[ev], semilla, cfg["contaminacion"], cfg["n_arboles"])
    d.loc[ev, "anomalia_score"] = s
    d.loc[ev, "es_anomalia"] = flag.astype(int)
    d["puntaje_total"] = d["puntaje"] + w["a"] * d["es_anomalia"]
    d["puntaje_orden"] = d["puntaje_total"] + EPS * d["anomalia_score"].fillna(0)
    d["rankable"] = (d[COL["valor"]] > 0) if cfg["excluir_valor_cero"] else True
    r = d[d["rankable"]].sort_values(["puntaje_orden", COL["id"]], ascending=[False, True], kind="mergesort")
    d["ranking"] = pd.array([pd.NA] * len(d), dtype="Int64")
    d.loc[r.index, "ranking"] = np.arange(1, len(r) + 1)
    partes = [np.where(d[k] == 1, NOMBRES_SENAL[k], "") for k in ("s1", "s2", "s3")]
    partes.append(np.where(d["es_anomalia"] == 1, "Marca de anomalía del modelo (no es señal del SATI)", ""))
    d["motivo"] = ["; ".join(x for x in t if x) or "Sin señales ni marca de anomalía" for t in zip(*partes)]
    info = dict(X=X, ev=ev, modelo=modelo, alert=alert)
    return d, ent, info


# ----------------------------------------------------------------------------------------------
# SECCIONES DEL REPORTE
# ----------------------------------------------------------------------------------------------
def sec_entorno(R, ruta, args, out):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    info = dict(fecha_ejecucion=datetime.now().isoformat(timespec="seconds"), archivo=os.path.basename(ruta),
                tamano_bytes=os.path.getsize(ruta), sha256=h.hexdigest(),
                modificado=datetime.fromtimestamp(os.path.getmtime(ruta)).isoformat(timespec="seconds"),
                python=platform.python_version(), pandas=pd.__version__, numpy=np.__version__,
                scipy=scipy.__version__, scikit_learn=sklearn.__version__, parametros=CFG, opciones=vars(args))
    with open(os.path.join(out, "entorno.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2, default=str)
    R.h("0. Entorno y versión del archivo")
    R.p(f"- Archivo: `{info['archivo']}` ({info['tamano_bytes']} bytes), modificado {info['modificado']}")
    R.p(f"- SHA-256: `{info['sha256']}`")
    R.p(f"- Python {info['python']}, pandas {info['pandas']}, numpy {info['numpy']}, scipy {info['scipy']}, scikit-learn {info['scikit_learn']}")
    R.p(f"- Parámetros: {json.dumps(CFG, ensure_ascii=False, default=str)}")


def sec_flujo_calidad(R, raw, d, flujo, ev_dir):
    R.h("1. Flujo de datos y calidad")
    f = pd.DataFrame(flujo, columns=["paso", "registros"])
    f.to_csv(os.path.join(ev_dir, "flujo_datos.csv"), index=False, encoding="utf-8-sig")
    R.t(f, f"Flujo {len(raw):,} → base de análisis".replace(",", "."))
    sf = d[COL["f_firma"]].isna()
    if sf.any():
        R.p(f"Contratos del periodo sin fecha de firma: {int(sf.sum())} (se usa la fecha de inicio como sustituto).")
        R.t(d.loc[sf, [COL["id"], COL["entidad"], COL["f_inicio"], "anio"]], "Detalle de los contratos sin fecha de firma")
    flags = pd.DataFrame({
        "sin_fecha_firma": d[COL["f_firma"]].isna(),
        "sin_fecha_inicio": d[COL["f_inicio"]].isna(),
        "sin_fecha_fin": d[COL["f_fin"]].isna(),
        "proveedor_no_identificado": ~d["prov_ok"],
        "valor_cero": d[COL["valor"]].eq(0),
        "valor_ausente": d[COL["valor"]].isna(),
        "fin_anterior_al_inicio": (d["plazo_dias"] < 0),
        f"plazo_mayor_{CFG['plazo_max_dias']}_dias": (d["plazo_dias"] > CFG["plazo_max_dias"]),
    })
    ind = pd.DataFrame({"problema": flags.columns, "contratos": flags.sum().values})
    ind["pct_del_total"] = ind["contratos"] / len(d) * 100
    union = flags.any(axis=1)
    ind.loc[len(ind)] = ["UNIÓN (contratos con al menos un problema, sin doble conteo)", int(union.sum()), union.mean() * 100]
    ind.to_csv(os.path.join(ev_dir, "calidad_individual_y_union.csv"), index=False, encoding="utf-8-sig")
    R.t(ind, "Calidad: cada problema y unión sin doble conteo")
    inter = pd.DataFrame(index=flags.columns, columns=flags.columns, dtype="int64")
    for a, b in itertools.product(flags.columns, flags.columns):
        inter.loc[a, b] = int((flags[a] & flags[b]).sum())
    inter.to_csv(os.path.join(ev_dir, "calidad_intersecciones.csv"), encoding="utf-8-sig")
    R.t(inter, "Intersecciones entre problemas de calidad (diagonal = total de cada problema)", index=True, nd=0)
    nm = flags.columns[flags.any()]
    if len(nm):
        pat = flags[nm].astype(int).astype(str).agg("".join, axis=1)
        pc = pat[union].value_counts().rename_axis("patron " + "|".join(nm)).reset_index(name="contratos")
        pc.to_csv(os.path.join(ev_dir, "calidad_patrones.csv"), index=False, encoding="utf-8-sig")
        R.t(pc, "Patrones de problemas simultáneos (1 = presente)", maxfilas=15)


def sec_descriptivos(R, d, ev_dir):
    R.h("2. Valor y plazo: distribución")
    qs = [0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99]

    def desc(x):
        x = x.dropna()
        q = x.quantile(qs)
        r = {"n": len(x), "media": x.mean(), "desv": x.std(), "min": x.min()}
        r.update({f"p{int(k*100)}": v for k, v in q.items()})
        r.update({"max": x.max(), "IQR": q[0.75] - q[0.25]})
        return r

    val = d[COL["valor"]]
    tab = []
    for nombre, x in (("valor (COP), todos", val), ("valor (COP), solo > 0", val[val > 0]),
                      ("plazo (días), válidos", d.loc[d["plazo_modelo_ok"], "plazo_modelo"])):
        tab.append(dict(variable=nombre, anio="Total", **desc(x)))
        for a, g in d.groupby("anio"):
            xx = {"valor (COP), todos": g[COL["valor"]], "valor (COP), solo > 0": g.loc[g[COL["valor"]] > 0, COL["valor"]],
                  "plazo (días), válidos": g.loc[g["plazo_modelo_ok"], "plazo_modelo"]}[nombre]
            tab.append(dict(variable=nombre, anio=int(a), **desc(xx)))
    t = pd.DataFrame(tab)
    t.to_csv(os.path.join(ev_dir, "descriptivos_valor_plazo.csv"), index=False, encoding="utf-8-sig")
    R.t(t[["variable", "anio", "n", "media", "p25", "p50", "p75", "IQR", "p90", "p99", "max"]], "Cuartiles, IQR y percentiles", nd=0)
    pos = d[d[COL["valor"]] > 0]
    s = pos.groupby("Sector")[COL["valor"]].describe(percentiles=[.25, .5, .75, .9]).reset_index()
    s["IQR"] = s["75%"] - s["25%"]
    s["valor_total"] = pos.groupby("Sector")[COL["valor"]].sum().values
    s.to_csv(os.path.join(ev_dir, "valor_por_sector.csv"), index=False, encoding="utf-8-sig")
    sa = pos.groupby(["Sector", "anio"])[COL["valor"]].agg(["count", "median", "sum"]).reset_index()
    sa.to_csv(os.path.join(ev_dir, "valor_por_sector_y_anio.csv"), index=False, encoding="utf-8-sig")
    R.t(s.sort_values("count", ascending=False)[["Sector", "count", "50%", "IQR", "90%", "valor_total"]].head(12),
        "Valor por contrato por sector (solo valor > 0; los 12 sectores con más contratos). Ver CSV completo", nd=0)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 3.6))
        for a, g in d.groupby("anio"):
            x = np.log10(g.loc[g[COL["valor"]] > 0, COL["valor"]])
            ax[0].hist(x, bins=60, histtype="step", label=str(int(a)))
            ax[1].hist(g.loc[g["plazo_modelo_ok"] & (g["plazo_modelo"] <= 730), "plazo_modelo"], bins=60, histtype="step", label=str(int(a)))
        ax[0].set(title="Valor del contrato (log10 de pesos, valor > 0)", xlabel="log10(COP)", ylabel="contratos")
        ax[1].set(title="Plazo (días; se muestran los de hasta 730)", xlabel="días", ylabel="contratos")
        ax[0].legend()
        plt.tight_layout()
        plt.savefig(os.path.join(ev_dir, "histogramas_valor_plazo.png"), dpi=200)
        plt.close()
        R.p("Histogramas guardados en `evaluacion/histogramas_valor_plazo.png`.")
    except Exception as e:  # noqa
        R.p(f"(No se pudo generar el histograma: {e})")


def sec_modalidades(R, d, ev_dir):
    R.h("3. Categorías de modalidad y efecto de agrupar")
    m = d[COL["modalidad"]].value_counts(dropna=False).rename_axis("categoria_SECOP").reset_index(name="contratos")
    m["pct"] = m["contratos"] / len(d) * 100
    m["valor_total"] = d.groupby(COL["modalidad"])[COL["valor"]].sum().reindex(m["categoria_SECOP"]).values
    m.to_csv(os.path.join(ev_dir, "modalidades.csv"), index=False, encoding="utf-8-sig")
    R.t(m, "Todas las categorías de SECOP II (conteos y totales)", nd=2)
    R.p(f"Suma de contratos: {int(m['contratos'].sum())} (debe ser {len(d)}). Categorías con menos de 0,5 %: "
        f"{int((m['pct'] < 0.5).sum())}, que suman {m.loc[m['pct'] < 0.5, 'pct'].sum():.2f} %.")
    base = calc_s1(d, CFG["min_contratos"], CFG["percentil"], "es_directa")
    amp = calc_s1(d, CFG["min_contratos"], CFG["percentil"], "es_directa_amp")
    cod = COL["cod_entidad"]
    fila = []
    for nombre, e in (("Solo «Contratación directa» (base)", base),
                      ("Agrupando «Contratación Directa (con ofertas)»", amp)):
        fila.append(dict(variante=nombre, entidades_marcadas=int(e["en_alerta"].sum()), umbral=e["umbral"].iloc[0],
                         contratos_marcados=int(e.loc[e["en_alerta"], "directos"].sum())))
    u = base[cod][base["en_alerta"]]
    v = amp[cod][amp["en_alerta"]]
    t = pd.DataFrame(fila)
    t["jaccard_vs_base_entidades"] = [1.0, jaccard(u, v)]
    t.to_csv(os.path.join(ev_dir, "s1_agrupacion_modalidades.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Efecto de agrupar la contratación directa «con ofertas» sobre la señal 1", nd=3)


def sec_s1_sens(R, d, ev_dir):
    R.h("4. Señal 1: sensibilidad del umbral")
    cod = COL["cod_entidad"]
    base = calc_s1(d, CFG["min_contratos"], CFG["percentil"])
    R.p(f"Método del percentil: pandas `quantile` con interpolación lineal sobre las entidades con al menos "
        f"{CFG['min_contratos']} contratos ({int(base['elegible'].sum())} de {len(base)}). Umbral base = {base['umbral'].iloc[0]*100:.2f} %. "
        f"Se marcan las entidades con porcentaje ≥ umbral (los empates con el umbral se incluyen: "
        f"{int((base['elegible'] & np.isclose(base['pct_directa'], base['umbral'].iloc[0])).sum())} entidad(es) exactamente en el umbral).")
    A = set(base.loc[base["en_alerta"], cod])
    filas = []
    for mc, p in itertools.product((20, 30, 50), (0.85, 0.90, 0.95)):
        e = calc_s1(d, mc, p)
        B = set(e.loc[e["en_alerta"], cod])
        den = base.set_index(cod)["directos"]
        inter = den.reindex(list(A & B)).sum()
        uni = den.reindex(list(A | B)).sum()
        filas.append(dict(min_contratos=mc, percentil=p, entidades_elegibles=int(e["elegible"].sum()),
                          umbral_pct=e["umbral"].iloc[0] * 100, entidades_marcadas=len(B),
                          contratos_marcados=int(e.loc[e["en_alerta"], "directos"].sum()),
                          jaccard_contratos_vs_base=inter / uni if uni else np.nan))
    t = pd.DataFrame(filas)
    t.to_csv(os.path.join(ev_dir, "s1_sensibilidad_umbral.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Mínimo de contratos × percentil (la base es 30 y 0,90)", nd=3)
    es = calc_s1(d, CFG["min_contratos"], CFG["percentil"], por_sector=True)
    B = set(es.loc[es["en_alerta"], cod])
    den = base.set_index(cod)["directos"]
    R.p(f"Variante por grupos comparables: percentil {int(CFG['percentil']*100)} calculado DENTRO de cada sector "
        f"(sectores con menos de 5 entidades elegibles no generan alerta): {len(B)} entidades marcadas, "
        f"{int(es.loc[es['en_alerta'], 'directos'].sum())} contratos, Jaccard de contratos frente a la base = "
        f"{den.reindex(list(A & B)).sum() / max(den.reindex(list(A | B)).sum(), 1):.3f}.")
    t5 = base[base["en_alerta"]].sort_values("pct_directa", ascending=False)
    t5 = t5[["entidad", "contratos", "directos", "pct_directa", "pct_directa_valor"]].copy()
    t5["pct_directa"] *= 100
    t5["pct_directa_valor"] *= 100
    t5.to_csv(os.path.join(ev_dir, "tabla_senal1_entidades.csv"), index=False, encoding="utf-8-sig")
    R.t(t5, "Entidades marcadas por la señal 1, con número exacto de contratos directos", nd=2)
    R.p(f"Suma de directos de las entidades marcadas = {int(t5['directos'].sum())}; contratos totales de esas entidades = "
        f"{int(t5['contratos'].sum())}. La señal 1 marca SOLO los contratos directos de esas entidades "
        f"({int(t5['directos'].sum())}), no todos sus contratos.")


def sec_s2_prev(R, d, ev_dir):
    R.h("5. Señal 2: prevalencia por mes, tipo de contrato y sector")
    ok = d[d["fechas_ok"]]
    mes = ok.groupby(ok["fecha_ref"].dt.month)["s2"].agg(["count", "sum", "mean"]).reset_index()
    mes.columns = ["mes_firma", "contratos", "activan_s2", "prevalencia"]
    mes["prevalencia"] *= 100
    mes.to_csv(os.path.join(ev_dir, "s2_por_mes.csv"), index=False, encoding="utf-8-sig")
    R.t(mes, "Prevalencia de la señal 2 por mes de firma (efecto mecánico: lo firmado a fin de año cruza la vigencia)", nd=1)
    for nombre, col in (("tipo de contrato", COL["tipo"]), ("sector", COL["sector"]), ("modalidad", COL["modalidad"])):
        if col in ok.columns:
            t = ok.groupby(col)["s2"].agg(["count", "sum", "mean"]).reset_index()
            t.columns = [nombre, "contratos", "activan_s2", "prevalencia"]
            t["prevalencia"] *= 100
            t = t.sort_values("contratos", ascending=False)
            t.to_csv(os.path.join(ev_dir, f"s2_por_{nombre.replace(' ', '_')}.csv"), index=False, encoding="utf-8-sig")
            R.t(t.head(10), f"Prevalencia de la señal 2 por {nombre} (los 10 con más contratos)", nd=1)


def sec_s3(R, d, ctx, ev_dir, objetivo):
    R.h("6. Señal 3: definición, variantes y normalización")
    filas = []
    for est, req, can, hist in itertools.product((True, False), (True, False), (False, True), (False, True)):
        flag, eva = simultaneos(d, est, req, can, ctx=ctx if hist else None)
        filas.append(dict(traslape="estricto (<)" if est else "inclusivo (<=)",
                          exige_fecha_inicio=("sí" if req else "no, usa firma"),
                          excluye_cancelados=("sí" if can else "no"),
                          incluye_contratos_fuera_del_periodo=("sí" if hist else "no"),
                          evaluables=int(eva.sum()), contratos_en_alerta=int(flag.sum()),
                          pct_sobre_evaluables=flag.sum() / max(eva.sum(), 1) * 100,
                          pct_sobre_total=flag.sum() / len(d) * 100))
    t = pd.DataFrame(filas)
    t.to_csv(os.path.join(ev_dir, "s3_variantes.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Señal 3 según las decisiones de definición (la de la base está en la configuración)", nd=2)
    if objetivo:
        hit = t[t["contratos_en_alerta"] == objetivo]
        R.p(f"**Variantes que reproducen {objetivo}:** " + (f"{len(hit)} → " + hit.iloc[:, :4].to_string(index=False) if len(hit) else "NINGUNA. Revisa la definición usada en el cálculo original."))
    ok = d[d["s3_evaluable"]]
    sel = d[d["s3"] == 1]
    R.p(f"Variante base: traslape {'estricto' if CFG['s3_estricto'] else 'inclusivo'}, "
        f"{'exige' if CFG['s3_requiere_inicio'] else 'no exige'} fecha de inicio. Evaluables: {len(ok)}; en alerta: {len(sel)} "
        f"({len(sel)/max(len(ok), 1)*100:.2f} % de los evaluables; {len(sel)/max(len(d), 1)*100:.2f} % del total); contratistas distintos: {sel['prov'].nunique()}.")
    sep = sel.groupby("persona").size().rename("contratos").reset_index()
    sep["pct"] = sep["contratos"] / max(len(sel), 1) * 100
    R.t(sep, "Contratos en alerta por tipo de contratista", nd=2)
    ia = int(sel["es_interadmin"].sum())
    R.p(f"Contratos interadministrativos (por la justificación/tipo): {ia} = {ia/max(len(sel), 1)*100:.2f} % de los {len(sel)} contratos en alerta.")
    # casos para revisión documental (con identificador anonimizado)
    g = sel.groupby("prov").agg(contratos=(COL["id"], "count"), entidades=(COL["cod_entidad"], "nunique"),
                                valor_total=(COL["valor"], "sum"), valor_max=(COL["valor"], "max"),
                                persona=("persona", "first"), interadmin=("es_interadmin", "mean")).reset_index()
    dup = sel.assign(_k=sel[COL["cod_entidad"]].astype(str) + "|" + sel[COL["valor"]].astype(str) + "|" + sel["ini"].astype(str) + "|" + sel["fin"].astype(str))
    g["posibles_duplicados"] = g["prov"].map(dup.groupby("prov")["_k"].apply(lambda s: int(s.duplicated().sum())))
    g["id_anonimo"] = g["prov"].map(anon)
    g["contratos_por_entidad"] = g["contratos"] / g["entidades"]
    casos = pd.concat([g[g["persona"].str.startswith("Persona natural")].nlargest(10, "valor_total"),
                       g[g["persona"].str.startswith("Persona jurídica")].nlargest(10, "valor_total")]).drop(columns=["prov"])
    casos.to_csv(os.path.join(ev_dir, "s3_casos_para_revision.csv"), index=False, encoding="utf-8-sig")
    R.t(casos[["id_anonimo", "persona", "contratos", "entidades", "valor_total", "valor_max", "posibles_duplicados"]],
        "Mayores montos entre contratos simultáneos (id anonimizado; verificar identificación, monto y duplicidades en el registro original)", nd=0)
    # normalización por entidad
    cod = COL["cod_entidad"]
    s3e = sel.groupby(cod).agg(contratos_s3=(COL["id"], "count"), contratistas_s3=("prov", "nunique"))
    ev = ok.groupby(cod).agg(entidad=(COL["entidad"], "first"), contratos_eval=(COL["id"], "count"), contratistas_eval=("prov", "nunique"))
    e = ev.join(s3e).fillna({"contratos_s3": 0, "contratistas_s3": 0}).reset_index()
    e["pct_contratistas_s3"] = e["contratistas_s3"] / e["contratistas_eval"] * 100
    e["pct_contratos_s3"] = e["contratos_s3"] / e["contratos_eval"] * 100
    elig = e[e["contratos_eval"] >= CFG["min_contratos"]].copy()
    elig["rank_absoluto"] = elig["contratistas_s3"].rank(ascending=False, method="min")
    elig["rank_normalizado"] = elig["pct_contratistas_s3"].rank(ascending=False, method="min")
    rho = spearmanr(elig["contratistas_s3"], elig["pct_contratistas_s3"]).correlation
    e.to_csv(os.path.join(ev_dir, "s3_entidades_normalizado.csv"), index=False, encoding="utf-8-sig")
    R.p(f"Correlación de Spearman entre el conteo absoluto de contratistas con simultáneos y su proporción sobre los contratistas "
        f"evaluables de cada entidad (entidades con ≥ {CFG['min_contratos']} contratos): {rho:.3f}.")
    R.t(elig.nlargest(10, "contratistas_s3")[["entidad", "contratistas_eval", "contratistas_s3", "pct_contratistas_s3", "rank_absoluto", "rank_normalizado"]],
        "Top 10 por conteo absoluto de contratistas con simultáneos, con su posición al normalizar", nd=1)
    R.t(elig.nlargest(10, "pct_contratistas_s3")[["entidad", "contratistas_eval", "contratistas_s3", "pct_contratistas_s3", "rank_absoluto", "rank_normalizado"]],
        "Top 10 por proporción (normalizado por el número de contratistas evaluables)", nd=1)


def sec_tablas_6_7(R, d, ev_dir):
    R.h("7. Tablas 6 y 7 reconstruidas desde las mismas tres columnas binarias")
    N = len(d)
    t6 = pd.DataFrame({"señal": ["1. Contratación directa (directos de entidades en alerta)", "2. Supera la anualidad", "3. Contratos simultáneos"],
                       "contratos_en_alerta": [int(d["s1"].sum()), int(d["s2"].sum()), int(d["s3"].sum())],
                       "no_evaluables": [int((~d["es_directa"] & False).sum()), int((~d["fechas_ok"]).sum()), int((~d["s3_evaluable"]).sum())]})
    t6["pct_del_total"] = t6["contratos_en_alerta"] / N * 100
    t6.to_csv(os.path.join(ev_dir, "tabla6_activaciones.csv"), index=False, encoding="utf-8-sig")
    R.t(t6, f"Tabla 6 (denominador = {N} contratos del periodo)", nd=2)
    t7 = d["n_senales"].value_counts().sort_index().rename_axis("senales_activadas").reset_index(name="contratos")
    t7["pct_del_total"] = t7["contratos"] / N * 100
    t7.to_csv(os.path.join(ev_dir, "tabla7_distribucion.csv"), index=False, encoding="utf-8-sig")
    R.t(t7, "Tabla 7", nd=2)
    a = int(t6["contratos_en_alerta"].sum())
    b = int((t7["senales_activadas"] * t7["contratos"]).sum())
    R.p(f"**Verificación:** activaciones por señal = {a}; activaciones implícitas en la distribución (Σ k·n_k) = {b}; "
        f"coinciden: {'SÍ' if a == b else 'NO (revisar)'}. Contratos con 2 o más señales: {int(t7.loc[t7['senales_activadas'] >= 2, 'contratos'].sum())} "
        f"({t7.loc[t7['senales_activadas'] >= 2, 'contratos'].sum() / N * 100:.2f} %).")
    R.p(f"Nota sobre «no evaluables»: señal 2 = fechas ausentes o incoherentes; señal 3 = proveedor no identificado, fechas incoherentes o sin fecha de inicio; "
        f"señal 1 evalúa todas las entidades, pero solo se marcan las que tienen ≥ {CFG['min_contratos']} contratos.")


def sec_contingencia(R, d, ev_dir):
    R.h("8. Contingencia señales × anomalía")
    d = d.copy()
    d["anomalia_txt"] = np.where(d["evaluable_modelo"] == 0, "No evaluable", np.where(d["es_anomalia"] == 1, "Anómalo", "No anómalo"))
    ct = pd.crosstab(d["n_senales"], d["anomalia_txt"], margins=True, margins_name="Total")
    for c in ("No anómalo", "Anómalo", "No evaluable"):
        if c not in ct.columns:
            ct[c] = 0
    ct = ct[["No anómalo", "Anómalo", "No evaluable", "Total"]]
    ev_den = ct["No anómalo"] + ct["Anómalo"]
    ct["pct_anomalo_sobre_evaluables"] = ct["Anómalo"] / ev_den * 100
    ct.reset_index().to_csv(os.path.join(ev_dir, "contingencia_senales_anomalia.csv"), index=False, encoding="utf-8-sig")
    R.t(ct.reset_index(), "Contingencia exacta (porcentaje por fila sobre los contratos evaluables por el modelo)", nd=2)
    tot = int(ct.loc["Total", "Anómalo"])
    R.p(f"Anomalías marcadas: {tot} (= {CFG['contaminacion']*100:.0f} % de los {int(ev_den['Total'])} evaluables, por construcción). "
        f"Contratos no evaluables por el modelo: {int(ct.loc['Total', 'No evaluable'])} (valor cero, plazo no válido o proveedor sin identificar).")


def sec_pesos(R, d, ev_dir, rapido):
    R.h("9. Sensibilidad del puntaje a los pesos")
    r = d[d["rankable"]].sort_values(COL["id"], kind="mergesort").reset_index(drop=True)
    S = {k: r[k].values.astype(float) for k in ("s1", "s2", "s3")}
    A = r["es_anomalia"].values.astype(float)
    a = r["anomalia_score"].fillna(0).values
    esc = {"Base (2,0 / 0,5 / 1,5 / 2,0)": (2, .5, 1.5, 2, True),
           "Pesos iguales (1/1/1/1)": (1, 1, 1, 1, True),
           "Solo reglas, pesos base (sin anomalía)": (2, .5, 1.5, 0, False),
           "Solo reglas, pesos iguales": (1, 1, 1, 0, False),
           "Anomalía con doble peso (4,0)": (2, .5, 1.5, 4, True),
           "Anualidad con peso 1,0": (2, 1.0, 1.5, 2, True),
           "Anualidad con peso 0 (se excluye)": (2, 0, 1.5, 2, True),
           "Simultáneos con peso 0,5": (2, .5, .5, 2, True),
           "Contratación directa con peso 1,0": (1, .5, 1.5, 2, True)}

    def score(w):
        return w[0] * S["s1"] + w[1] * S["s2"] + w[2] * S["s3"] + w[3] * A + (EPS * a if w[4] else 0)

    def top(sc, k):
        return set(np.argsort(-sc, kind="stable")[:k])

    base = score(esc["Base (2,0 / 0,5 / 1,5 / 2,0)"])
    tb100, tb1000 = top(base, 100), top(base, 1000)
    filas = []
    for n, w in esc.items():
        sc = score(w)
        corte = np.sort(sc)[::-1][min(99, len(sc) - 1)]
        filas.append(dict(escenario=n, top100_comunes_con_base=len(top(sc, 100) & tb100), top1000_comunes_con_base=len(top(sc, 1000) & tb1000),
                          spearman_con_base=spearmanr(sc, base).correlation,
                          empatados_en_el_corte_del_top100=int((sc == corte).sum())))
    t = pd.DataFrame(filas)
    t.to_csv(os.path.join(ev_dir, "pesos_sensibilidad.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Estabilidad del top 100 y del top 1000 (desempate: score continuo del modelo cuando el escenario incluye anomalía; ID en los demás casos) y correlación de rangos", nd=3)
    R.p("Con puntaje discreto hay muchos empates; el desempate reproducible es: mayor puntaje total, luego mayor score continuo de anomalía, luego ID de contrato ascendente.")


def sec_modelo(R, d, info, ev_dir, rapido, sin_lof):
    R.h("10. Modelo de anomalías: robustez y alternativas")
    ev = info["ev"]
    X = info["X"][ev].copy()
    base_s = d.loc[ev, "anomalia_score"].values
    ns = d.loc[ev, "n_senales"].values
    n = len(X)
    k5 = max(int(round(n * CFG["contaminacion"])), 1)

    def top5(s):
        return set(np.argsort(-s, kind="stable")[:k5])

    t_base = top5(base_s)

    def grad(flag):
        return [flag[ns == k].mean() * 100 if (ns == k).any() else np.nan for k in range(4)]

    filas = []

    def reg(nombre, s):
        fl = np.zeros(n, bool)
        fl[list(top5(s))] = True
        g = grad(fl)
        filas.append(dict(variante=nombre, spearman_con_base=spearmanr(s, base_s).correlation,
                          jaccard_top5pct=jaccard(t_base, top5(s)), pct_anomalo_0_señales=g[0], pct_1=g[1], pct_2=g[2], pct_3=g[3]))

    reg("Base: IF, 4 variables, 200 árboles, max_samples=256, semilla 42", base_s)
    for sem in (range(1, 4) if rapido else range(1, 11)):
        s, _, _ = entrenar_if(X, sem, CFG["contaminacion"], CFG["n_arboles"])
        reg(f"Semilla {sem}", s)
    for ms in ((1024,) if rapido else (128, 1024, 4096)):
        s, _, _ = entrenar_if(X, CFG["semilla"], CFG["contaminacion"], CFG["n_arboles"], max_samples=min(ms, n))
        reg(f"max_samples={ms}", s)
    # modelos con otras variables
    s, _, _ = entrenar_if(X[["log_valor", "plazo_dias"]], CFG["semilla"], CFG["contaminacion"], CFG["n_arboles"])
    reg("IF solo con valor (log) y plazo", s)
    dd = d.loc[ev]
    extra = pd.DataFrame({"log_valor": X["log_valor"]})
    sn = lambda col: norm(dd[COL[col]]).str.startswith("s").astype(int) if COL[col] in dd.columns else None  # noqa
    if COL["dias_adic"] in dd.columns:
        extra["log_dias_adicionados"] = np.log1p(pd.to_numeric(dd[COL["dias_adic"]], errors="coerce").fillna(0).clip(lower=0))
    for nm, c in (("es_pyme", "pyme"), ("pago_adelantado", "pago_adel"), ("liquidacion", "liquid")):
        v = sn(c)
        if v is not None:
            extra[nm] = v
    if extra.shape[1] > 1:
        s, _, _ = entrenar_if(extra, CFG["semilla"], CFG["contaminacion"], CFG["n_arboles"])
        reg("IF SIN variables asociadas a las señales (" + ", ".join(extra.columns) + ")", s)
    else:
        R.p("(No hay columnas adicionales para el modelo sin variables asociadas a las señales; se omitió.)")
    # regla robusta
    z = pd.DataFrame({c: (X[c] - X[c].median()) / (1.4826 * (X[c] - X[c].median()).abs().median() + 1e-9) for c in ("log_valor", "plazo_dias")})
    sr = z.abs().max(axis=1).values
    reg("Regla robusta: máximo |z robusto| (mediana/MAD) de valor (log) y plazo", sr)
    if not sin_lof:
        Xs = RobustScaler().fit_transform(X)
        lof = LocalOutlierFactor(n_neighbors=35, n_jobs=-1)
        lof.fit(Xs)
        reg("LOF (35 vecinos, variables escaladas con mediana/IQR)", -lof.negative_outlier_factor_)
    t = pd.DataFrame(filas)
    t.to_csv(os.path.join(ev_dir, "modelo_variantes.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Comparación frente al modelo base: correlación de rangos, coincidencia del 5 % más atípico y % de atípicos por número de señales", nd=3)
    ss = t[t["variante"].str.startswith("Semilla")]
    if len(ss):
        R.p(f"Estabilidad ante la semilla ({len(ss)} semillas): Spearman medio {ss['spearman_con_base'].mean():.4f} (mín. {ss['spearman_con_base'].min():.4f}); "
            f"Jaccard medio del 5 % más atípico {ss['jaccard_top5pct'].mean():.3f} (mín. {ss['jaccard_top5pct'].min():.3f}).")
    # contaminación
    fc = []
    for c in (0.01, 0.05, 0.10):
        thr = np.quantile(base_s, 1 - c)
        fl = base_s >= thr
        g = grad(fl)
        fc.append(dict(contaminacion=f"{int(c*100)} %", contratos_marcados=int(fl.sum()), pct_0=g[0], pct_1=g[1], pct_2=g[2], pct_3=g[3]))
    tc = pd.DataFrame(fc)
    tc.to_csv(os.path.join(ev_dir, "modelo_contaminacion.csv"), index=False, encoding="utf-8-sig")
    R.t(tc, "Contaminación 1 %, 5 % y 10 % (el score continuo es el mismo; solo cambia el corte). % de atípicos por número de señales", nd=2)


def sec_comparacion_rankings(R, d, ev_dir):
    R.h("11. Aporte del modelo frente a las reglas solas")
    r = d[d["rankable"]].sort_values(COL["id"], kind="mergesort").reset_index(drop=True)
    sr = (2 * r["s1"] + .5 * r["s2"] + 1.5 * r["s3"]).values
    sa = r["anomalia_score"].fillna(0).values
    sc = r["puntaje_orden"].values

    def top(s, k):
        return set(np.argsort(-s, kind="stable")[:k])

    filas = []
    for k in (100, 1000):
        a, b, c = top(sr, k), top(sa, k), top(sc, k)
        corte = np.sort(sr)[::-1][min(k, len(sr)) - 1]
        filas.append(dict(k=k, reglas_y_combinado=len(a & c), anomalia_y_combinado=len(b & c), reglas_y_anomalia=len(a & b),
                          anadidos_por_el_modelo_al_combinado=len(c - a), empatados_en_el_corte_de_las_reglas=int((sr == corte).sum())))
    t = pd.DataFrame(filas)
    t.to_csv(os.path.join(ev_dir, "comparacion_rankings.csv"), index=False, encoding="utf-8-sig")
    R.t(t, "Coincidencia top-k entre ranking de reglas solas, de anomalía sola y combinado", nd=0)
    top100 = r.nsmallest(100, "ranking")
    comp = top100.groupby(["n_senales", "es_anomalia"]).size().rename("contratos").reset_index()
    R.t(comp, "Composición del top 100 combinado", nd=0)
    cols = [c for c in [COL["id"], COL["entidad"], COL["sector"], COL["modalidad"], COL["valor"], "n_senales", "es_anomalia", "puntaje_total", "anomalia_score", "ranking", "motivo"] if c in top100.columns]
    top100.sort_values("ranking")[cols].to_csv(os.path.join(ev_dir, "ranking_top100.csv"), index=False, encoding="utf-8-sig")
    ce = top100.groupby(COL["entidad"]).size().sort_values(ascending=False).rename("contratos_en_top100").reset_index()
    cs = top100.groupby(COL["sector"]).size().sort_values(ascending=False).rename("contratos_en_top100").reset_index()
    R.t(ce.head(15), "Entidades que concentran el top 100", nd=0)
    R.t(cs.head(10), "Sectores que concentran el top 100", nd=0)
    R.p(f"Contratos distintos con puntaje máximo (3 señales + anomalía) entre los rankeables: {int(((d['rankable']) & (d['n_senales']==3) & (d['es_anomalia']==1)).sum())}.")


def sec_territorial(R, d0, ctx, ev_dir, d, rapido):
    # d0 = base preparada (sin calcular); d = base con señales calculadas
    R.h("12. Delimitación territorial: con y sin las entidades externas")
    cod = COL["cod_entidad"]
    ext = d.groupby(cod).agg(entidad=(COL["entidad"], "first"), contratos=(COL["id"], "count"), externa=("externa", "max")).reset_index()
    plantilla = ext.rename(columns={"externa": "marcada_por_regla_de_texto"}).sort_values("contratos", ascending=False)
    plantilla["verificacion_manual"] = ""
    plantilla["fuente"] = ""
    plantilla.to_csv(os.path.join(ev_dir, "entidades_para_verificar.csv"), index=False, encoding="utf-8-sig")
    cand = ext[ext["externa"]].copy()
    cand["regla"] = f"nombre contiene /{CFG['regla_externas']}/"
    cand["verificacion_manual"] = ""
    cand.drop(columns="externa").to_csv(os.path.join(ev_dir, "entidades_externas_candidatas.csv"), index=False, encoding="utf-8-sig")
    if CFG.get("externas_origen"):
        R.p("**Criterio de externas usado en este escenario: " + CFG["externas_origen"] + ".** Las filas siguientes describen ese grupo.")
    R.p(f"Entidades {'externas según la lista verificada' if CFG.get('externas_origen') else 'candidatas a «externas» por la regla de texto'}: {len(cand)} entidades, {int(cand['contratos'].sum())} contratos "
        f"({cand['contratos'].sum()/len(d)*100:.2f} %). "
        + ("La lista y la fuente de cada entidad están en el archivo de verificación." if CFG.get("externas_origen") else
           "**Esta regla es solo un filtro de texto; el CSV `entidades_externas_candidatas.csv` debe verificarse entidad por entidad contra un registro oficial (columna `verificacion_manual`).**"))
    t = d.groupby("externa").agg(contratos=(COL["id"], "count"), con_2_o_mas=("n_senales", lambda s: int((s >= 2).sum()))).reset_index()
    t["pct_con_2_o_mas"] = t["con_2_o_mas"] / t["contratos"] * 100
    t["grupo"] = np.where(t["externa"], ("Entidades externas verificadas" if CFG.get("externas_origen") else "Entidades candidatas a externas"), "Resto")
    R.t(t[["grupo", "contratos", "con_2_o_mas", "pct_con_2_o_mas"]], "Tasas con denominadores explícitos (escenario con todas las entidades)", nd=2)
    R.p(f"Control: {int(t['con_2_o_mas'].sum())} = total de contratos con 2 o más señales ({int((d['n_senales']>=2).sum())}).")
    # escenario sin externas, recalculando todo
    d2, ent2, info2 = calcular(d0[~d0["externa"]], ctx)
    d1 = d

    def resumen(x, ent, nombre):
        top = set(x.loc[x["ranking"].notna() & (x["ranking"] <= CFG["top_k"]), COL["id"]])
        return dict(escenario=nombre, contratos=len(x), entidades=x[cod].nunique(), umbral_s1_pct=ent["umbral"].iloc[0] * 100,
                    entidades_s1=int(ent["en_alerta"].sum()), s1=int(x["s1"].sum()), s2=int(x["s2"].sum()), s3=int(x["s3"].sum()),
                    con_2_o_mas=int((x["n_senales"] >= 2).sum()), pct_con_2_o_mas=(x["n_senales"] >= 2).mean() * 100,
                    anomalias=int(x["es_anomalia"].sum())), top

    a, top_a = resumen(d1, calc_s1(d1, CFG["min_contratos"], CFG["percentil"]), "Todas las entidades (base)")
    b, top_b = resumen(d2, ent2, ("Sin las entidades externas verificadas" if CFG.get("externas_origen") else "Sin las entidades candidatas a externas"))
    tt = pd.DataFrame([a, b])
    tt.to_csv(os.path.join(ev_dir, "territorial_escenarios.csv"), index=False, encoding="utf-8-sig")
    R.t(tt, "Escenarios territoriales (umbrales, señales, modelo y ranking recalculados en cada uno)", nd=2)
    ids_ext = set(d.loc[d["externa"], COL["id"]])
    R.p(f"Top 100 del escenario sin externas vs. top 100 base, sin contar contratos de entidades externas: Jaccard = {jaccard(top_b, top_a - ids_ext):.3f}; "
        f"contratos de entidades externas dentro del top 100 base: {len(top_a & ids_ext)}.")
    e1 = calc_s1(d1, CFG["min_contratos"], CFG["percentil"])
    R.p("Entidades marcadas por la señal 1 — base: " + "; ".join(sorted(e1.loc[e1['en_alerta'], 'entidad'].astype(str))) + ".")
    R.p("Entidades marcadas por la señal 1 — sin externas: " + "; ".join(sorted(ent2.loc[ent2['en_alerta'], 'entidad'].astype(str))) + ".")


def sec_muestra(R, d, ev_dir, out):
    R.h("13. Muestra para revisión documental acotada")
    rng = np.random.default_rng(CFG["semilla"])
    base = d[d["rankable"]]
    prio = base[base["ranking"] <= CFG["top_k"]]
    sin = base[(base["n_senales"] == 0) & (base["es_anomalia"] == 0)]
    una = base[(base["n_senales"] == 1) & (base["es_anomalia"] == 0)]
    pick = lambda x, n: x.iloc[rng.choice(len(x), size=min(n, len(x)), replace=False)]  # noqa
    m = pd.concat([pick(prio, 10).assign(grupo="Priorizado (top 100)"), pick(una, 5).assign(grupo="Una señal, sin anomalía"),
                   pick(sin, 10).assign(grupo="Sin señales ni anomalía")])
    cols = [c for c in [COL["id"], COL["entidad"], COL["modalidad"], COL["justif"], COL["tipo"], COL["descr"], COL["url"], COL["valor"], "plazo_dias", "n_senales", "es_anomalia", "motivo"] if c in m.columns]
    m = m[["grupo"] + cols].copy()
    if COL["descr"] in m.columns:
        m[COL["descr"]] = m[COL["descr"]].astype(str).str.slice(0, 250)
    for c in ("C1_modalidad_coherente_con_objeto (Sí/No/No determinable)", "C2_justificacion_publicada (Sí/No)",
              "C3_valor_y_plazo_coherentes_con_objeto (Sí/No/No determinable)", "C4_documentos_publicados_en_SECOP (Sí/No)", "observaciones"):
        m[c] = ""
    m.to_csv(os.path.join(ev_dir, "muestra_revision_documental.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(ev_dir, "criterios_revision_documental.md"), "w", encoding="utf-8") as f:
        f.write("""# Criterios de revisión documental (definidos ANTES de mirar los contratos)

Objetivo: contrastar si los contratos priorizados presentan, en su documentación pública, más rasgos que ameritan atención
que los no priorizados. NO es una prueba de corrupción ni de irregularidad.

Para cada contrato de la muestra, abrir el proceso en SECOP II (URLProceso) y responder:

- C1. ¿La modalidad de contratación es coherente con el objeto contractual descrito? (Sí / No / No determinable)
- C2. ¿La justificación de la modalidad (causal) está publicada? (Sí / No)
- C3. ¿El valor y el plazo son coherentes con el objeto? (Sí / No / No determinable)
- C4. ¿Los documentos del proceso están publicados en SECOP II? (Sí / No)
- Observaciones: texto libre, sin datos personales.

Regla: se revisa sin saber a qué grupo pertenece cada contrato (ordenar la hoja al azar antes de revisar, o tapar la columna «grupo»).
Reportar: % de «No» o «No determinable» por criterio y por grupo, con el número de contratos revisados. Muestra pequeña: resultado cualitativo, no inferencial.
""")
    R.p(f"Muestra: {len(m)} contratos (10 priorizados del top {CFG['top_k']}, 5 con una señal, 10 sin señales). Archivo `evaluacion/muestra_revision_documental.csv` "
        f"y criterios en `evaluacion/criterios_revision_documental.md`. La revisión la debe hacer la autora; el script no la hace.")


DESC = {
    "Nombre Entidad": ("Nombre de la entidad contratante tal como figura en SECOP II (con variantes de escritura).", "texto", "Identificador (no se usa para agrupar)"),
    "Nit Entidad": ("NIT de la entidad; se repite entre entidades distintas, por eso no se usa como llave.", "texto/numérico", "No usada"),
    "Departamento": ("Departamento de registro de la entidad (todas: Distrito Capital de Bogotá).", "categórica", "Filtro de la base"),
    "Orden": ("Orden de la entidad (todas: Territorial).", "categórica", "No usada"),
    "Sector": ("Sector administrativo de la entidad.", "categórica", "Comparación y filtro del tablero"),
    "Rama": ("Rama del poder público a la que pertenece la entidad.", "categórica", "No usada"),
    "Entidad Centralizada": ("Si la entidad es centralizada o descentralizada.", "categórica", "No usada"),
    "ID Contrato": ("Identificador único del contrato en SECOP II.", "texto", "Unidad de análisis; llave"),
    "Estado Contrato": ("Estado del contrato en SECOP II.", "categórica", "Variante de la señal 3 (cancelados)"),
    "Codigo de Categoria Principal": ("Código UNSPSC de la categoría principal del objeto.", "texto", "No usada"),
    "Descripcion del Proceso": ("Descripción del objeto del proceso (texto libre).", "texto", "Revisión documental"),
    "Tipo de Contrato": ("Tipo de contrato (prestación de servicios, obra, suministro, etc.).", "categórica", "Descriptivo"),
    "Modalidad de Contratacion": ("Modalidad o categoría operativa de SECOP II; no coincide uno a uno con las modalidades legales.", "categórica", "Señal 1"),
    "Justificacion Modalidad de Contratacion": ("Causal o justificación de la modalidad.", "texto", "Identificación de interadministrativos"),
    "Fecha de Firma": ("Fecha de firma del contrato (mes/día/año).", "fecha", "Fecha de referencia (principal)"),
    "Fecha de Inicio del Contrato": ("Fecha de inicio de ejecución.", "fecha", "Fecha de referencia (alterna); señales 2 y 3"),
    "Fecha de Fin del Contrato": ("Fecha de finalización pactada.", "fecha", "Señales 2 y 3; plazo"),
    "TipoDocProveedor": ("Tipo de documento del proveedor (cédula, NIT, etc.).", "categórica", "Separación natural / jurídica"),
    "Documento Proveedor": ("Documento de identificación del proveedor. Dato personal cuando es cédula: no se publica.", "texto", "Señal 3; modelo"),
    "Proveedor Adjudicado": ("Nombre del proveedor. Dato personal cuando es persona natural: no se publica.", "texto", "No usada"),
    "Es Grupo": ("Si el proveedor es un grupo (consorcio o unión temporal).", "categórica", "No usada"),
    "Es Pyme": ("Si el proveedor es pyme.", "categórica", "Variante del modelo"),
    "Habilita Pago Adelantado": ("Si el contrato habilita pago adelantado.", "categórica", "Variante del modelo"),
    "Liquidación": ("Si el contrato requiere liquidación.", "categórica", "Variante del modelo"),
    "Obligación Ambiental": ("Si el contrato tiene obligación ambiental.", "categórica", "No usada"),
    "Obligaciones Postconsumo": ("Si tiene obligaciones posconsumo.", "categórica", "No usada"),
    "Reversion": ("Si el contrato contempla reversión.", "categórica", "No usada"),
    "Valor del Contrato": ("Valor del contrato en pesos colombianos (COP).", "numérica (COP)", "Modelo; descriptivos"),
    "EsPostConflicto": ("Si el contrato está asociado al posconflicto.", "categórica", "No usada"),
    "URLProceso": ("Enlace al proceso en SECOP II; permite integrar la base de procesos (señal de único proponente).", "texto (URL)", "Revisión documental; trabajo futuro"),
    "Dias adicionados": ("Días adicionados al plazo por modificaciones.", "numérica (días)", "Variante del modelo"),
    "Puntos del Acuerdo": ("Puntos del Acuerdo de Paz a los que se asocia el contrato.", "texto", "No usada"),
    "Pilares del Acuerdo": ("Pilares del Acuerdo de Paz a los que se asocia el contrato.", "texto", "No usada"),
    "Nombre Representante Legal": ("Dato personal: no se usa ni se publica.", "texto", "No usada"),
    "Nacionalidad Representante Legal": ("Dato personal: no se usa.", "categórica", "No usada"),
    "Tipo de Identificación Representante Legal": ("Dato personal: no se usa.", "categórica", "No usada"),
    "Identificación Representante Legal": ("Dato personal: no se usa ni se publica.", "texto", "No usada"),
    "Género Representante Legal": ("Dato personal: no se usa.", "categórica", "No usada"),
    "Ultima Actualizacion": ("Fecha de la última actualización del registro en SECOP II.", "fecha", "No usada"),
    "Codigo Entidad": ("Código único de la entidad en SECOP II; llave para identificar entidades.", "numérico", "Llave de entidad"),
    "Codigo Proveedor": ("Código del proveedor en SECOP II.", "numérico", "No usada"),
    "Origen Recursos Detallado": ("Origen detallado de los recursos del contrato.", "categórica", "No usada"),
}
DESC_DER = {
    "fecha_ref": ("Fecha de firma o, si falta, de inicio. Define el año del contrato.", "fecha"),
    "ref_por_inicio": ("1 si la fecha de referencia salió de la fecha de inicio por falta de firma.", "binaria"),
    "anio": ("Año de la fecha de referencia (2024 o 2025).", "entero"),
    "plazo_dias": ("Fin − inicio REAL, en días (vacío si no hay fecha de inicio). Define las fechas sospechosas (< 0 o > 3650).", "entero (días)"),
    "plazo_modelo": ("Fin − inicio (o firma si falta el inicio), en días; se usa solo en el modelo de anomalías.", "entero (días)"),
    "fecha_sospechosa": ("1 si el plazo es negativo o mayor a 10 años (error de datos; no se evalúa en las señales 2 y 3).", "binaria"),
    "fechas_ok": ("1 si el plazo es válido.", "binaria"),
    "es_directa": ("1 si la modalidad es «Contratación directa» exactamente.", "binaria"),
    "s1": ("Señal 1 (I1): contrato directo de una entidad en alerta (≥ P90 entre entidades con ≥ 30 contratos).", "binaria"),
    "s2": ("Señal 2 (I2): año de fin posterior al año de referencia, con fechas válidas.", "binaria"),
    "s3": ("Señal 3 (I3): traslape con otro contrato del mismo contratista (definición en la metodología).", "binaria"),
    "n_senales": ("s1 + s2 + s3 (0 a 3).", "entero"),
    "puntaje": ("2·s1 + 0,5·s2 + 1,5·s3 (0 a 4).", "decimal"),
    "anomalia_score": ("Score continuo de Isolation Forest s(x,n) = 2^(−E[h(x)]/c(n)), en (0,1]; vacío si no es evaluable.", "decimal"),
    "es_anomalia": ("A: 1 si el score está en el 5 % superior de los evaluables.", "binaria"),
    "puntaje_total": ("S = 2·I1 + 0,5·I2 + 1,5·I3 + 2·A (0 a 6).", "decimal"),
    "ranking": ("Posición por S (desempate: score continuo y luego ID). Vacío para contratos de valor cero.", "entero"),
    "motivo": ("Texto con las señales y la marca de anomalía que activó el contrato.", "texto"),
}


def sec_diccionario(R, raw, d, ev_dir):
    rows = []
    for c in raw.columns:
        s = raw[c]
        desc = DESC.get(c, ("(por completar)", "", ""))
        vals = "—"
        if s.nunique(dropna=True) <= 25:
            vals = " | ".join(sorted(map(str, s.dropna().unique())))[:300]
        mn = mx = ""
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
            mn, mx = s.min(), s.max()
        rows.append(dict(variable=c, origen="original", tipo=str(s.dtype), no_nulos=int(s.notna().sum()), pct_faltante=s.isna().mean() * 100,
                         n_unicos=int(s.nunique(dropna=True)), valores_permitidos_o_rango=vals if vals != "—" else (f"{mn} a {mx}" if mn != "" else "—"),
                         descripcion=desc[0], unidad_o_tipo=desc[1], uso_en_el_trabajo=desc[2],
                         tratamiento_de_faltantes="Ver tabla de tratamiento de faltantes"))
    for c, (ds, un) in DESC_DER.items():
        if c in d.columns:
            s = d[c]
            rows.append(dict(variable=c, origen="derivada", tipo=str(s.dtype), no_nulos=int(s.notna().sum()), pct_faltante=s.isna().mean() * 100,
                             n_unicos=int(s.nunique(dropna=True)), valores_permitidos_o_rango="—", descripcion=ds, unidad_o_tipo=un,
                             uso_en_el_trabajo="Derivada", tratamiento_de_faltantes=""))
    t = pd.DataFrame(rows)
    t.to_csv(os.path.join(ev_dir, "diccionario_variables.csv"), index=False, encoding="utf-8-sig")
    R.h("14. Diccionario de variables y tratamiento de faltantes")
    R.p(f"`diccionario_variables.csv`: {int((t['origen']=='original').sum())} variables originales y {int((t['origen']=='derivada').sum())} derivadas. "
        "Las descripciones fueron redactadas a partir del nombre de cada columna: contrastarlas con el diccionario oficial de datos abiertos antes de anexarlas.")
    n_nat = int(d["prov_ok"].eq(False).sum())
    n_sin_ini = int(d[COL["f_inicio"]].isna().sum())
    n_cero = int(d[COL["valor"]].eq(0).sum())
    ft = pd.DataFrame([
        ["Fecha de inicio ausente", n_sin_ini, "Se evalúa normalmente (solo usa la modalidad)", "Se evalúa con la fecha de referencia y la de fin; el plazo no interviene", "NO evaluable (exige fecha de inicio real)", "Se evalúa con el plazo calculado desde la firma"],
        ["Valor igual a cero", n_cero, "Se evalúa normalmente", "Se evalúa normalmente", "Se evalúa normalmente", "Excluido del modelo y del ranking" if CFG["excluir_valor_cero"] else "Incluido"],
        ["Proveedor no identificado", n_nat, "Se evalúa normalmente", "Se evalúa normalmente", "NO evaluable (no se agrupa como un solo contratista)", "Excluido del modelo"],
        ["Fechas incoherentes (fin < inicio o plazo > 10 años)", int(d['fecha_sospechosa'].sum()), "Se evalúa normalmente", "No se marca (no evaluable)", "NO evaluable", "No evaluable (plazo no válido)"],
    ], columns=["problema", "contratos", "señal 1", "señal 2", "señal 3", "modelo y ranking"])
    ft.to_csv(os.path.join(ev_dir, "tratamiento_faltantes.csv"), index=False, encoding="utf-8-sig")
    R.t(ft, "Tratamiento de cada problema en cada señal y en el modelo", nd=0)


# ----------------------------------------------------------------------------------------------
# EXPORTACIÓN PARA POWER BI
# ----------------------------------------------------------------------------------------------
def sec_verificacion(R, df, ruta_cmp, ev_dir):
    R.h("Verificación frente al cuaderno original")
    if not CFG.get("verifica_cuaderno", True):
        R.p("No aplica: las cifras del cuaderno original corresponden a Bogotá D.C., 2024-2025.")
        return
    filas = []
    for k, v in ESPERADO_CUADERNO.items():
        got = int(df[k].sum())
        filas.append(dict(señal=k, esperado_cuaderno=v, obtenido=got, diferencia=got - v, coincide="SÍ" if got == v else "NO"))
    R.t(pd.DataFrame(filas), "Cifras del cuaderno (23.980 / 104.763 / 42.204) frente a esta corrida", nd=0)
    if ruta_cmp:
        c = pd.read_csv(ruta_cmp, usecols=[COL["id"], "senal2", "senal3", "senal4"], low_memory=False)
        m = df[[COL["id"], "s1", "s2", "s3"]].merge(c, on=COL["id"], how="outer", indicator=True)
        R.p(f"Contratos solo en esta corrida: {int((m['_merge']=='left_only').sum())}; solo en el archivo del cuaderno: {int((m['_merge']=='right_only').sum())}.")
        b = m[m["_merge"] == "both"]
        t = pd.DataFrame([dict(señal=n, contratos_que_difieren=int((b[a].astype(int) != b[o].astype(int)).sum()))
                          for n, a, o in (("1 (directa)", "s1", "senal2"), ("2 (anualidad)", "s2", "senal3"), ("3 (simultáneos)", "s3", "senal4"))])
        t.to_csv(os.path.join(ev_dir, "verificacion_vs_cuaderno.csv"), index=False, encoding="utf-8-sig")
        R.t(t, "Comparación contrato por contrato con SECOP_II_2024_2025_con_senales.csv", nd=0)
        dif = b[b["s3"].astype(int) != b["senal4"].astype(int)][[COL["id"], "s3", "senal4"]]
        if len(dif):
            x = df[df[COL["id"]].isin(dif[COL["id"]])][[COL["id"], COL["entidad"], "prov", "ini_real", "fin", "plazo_dias"]].merge(dif, on=COL["id"])
            k = df.groupby(["prov", "ini_real"])[COL["id"]].transform("count")
            x["contratos_del_mismo_contratista_con_el_mismo_inicio"] = x[COL["id"]].map(dict(zip(df[COL["id"]], k)))
            x["id_contratista_anonimo"] = x["prov"].map(anon)
            x = x.rename(columns={"s3": "esta_corrida", "senal4": "cuaderno"}).drop(columns="prov")
            x.to_csv(os.path.join(ev_dir, "verificacion_s3_diferencias.csv"), index=False, encoding="utf-8-sig")
            R.t(x, f"Los {len(x)} contratos de la señal 3 que difieren (esta_corrida vs cuaderno)", nd=0)
            R.p(f"De {len(x)}: {int((x['contratos_del_mismo_contratista_con_el_mismo_inicio'] > 1).sum())} comparten fecha de inicio con otro contrato del mismo contratista; "
                f"{int((x['plazo_dias'] == 0).sum())} tienen plazo de 0 días; {int((x['cuaderno'].astype(int) > x['esta_corrida'].astype(int)).sum())} los marca solo el cuaderno. "
                "Si todos comparten inicio, la diferencia viene del orden de los empates en el cuaderno (ver docs).")


def nombre_limpio(x):
    """Nombre de entidad para mostrar en el tablero: mayúsculas, sin tildes (se conserva la Ñ), espacios únicos,
    sin signos sueltos al inicio o al final y sin paréntesis desbalanceados. Solo es presentación; la llave es Codigo Entidad."""
    import re, unicodedata
    t = str(x).replace("Ñ", "\u0001").replace("ñ", "\u0001")
    t = unicodedata.normalize("NFKD", t.upper()).encode("ascii", "ignore").decode("ascii").replace("\u0001", "Ñ")
    out, abiertos = [], []
    for ch in t:
        if ch == "(":
            abiertos.append(len(out)); out.append(ch)
        elif ch == ")":
            if abiertos: abiertos.pop(); out.append(ch)
        else:
            out.append(ch)
    for i in sorted(abiertos, reverse=True):
        out.pop(i)
    t = re.sub(r"\s+", " ", "".join(out)).strip()
    t = re.sub(r"^[^0-9A-ZÑ(]+|[^0-9A-ZÑ)]+$", "", t)
    t = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", t))
    t = re.sub(r"\s+", " ", t).strip()
    m = re.fullmatch(r"\(([^()]*)\)", t)   # nombre completo entre paréntesis: se quitan
    return m.group(1).strip() if m else t


def sector_limpio(serie):
    """Unifica variantes del mismo sector (mayúsculas, tildes, espacios): usa la grafía más frecuente, con inicial en mayúscula."""
    import re
    s0 = serie.astype(str).map(lambda x: re.sub(r"\s+", " ", x).strip())
    clave = norm(s0)
    modo = s0.groupby(clave).agg(lambda v: v.value_counts().idxmax())
    out = clave.map(modo)
    return out.map(lambda x: x[:1].upper() + x[1:] if isinstance(x, str) else x)


def exportar_powerbi(R, d, ent, pb_dir):
    cod = COL["cod_entidad"]
    d = d.copy()
    ent = ent.copy()
    d[COL["sector"]] = sector_limpio(d[COL["sector"]])
    if "sector" in ent.columns:
        ent["sector"] = sector_limpio(ent["sector"])
    cols = [COL["id"], cod, COL["entidad"], COL["sector"], COL["modalidad"], "anio", COL["valor"], "plazo_dias", "s1", "s2", "s3",
            "n_senales", "puntaje", "anomalia_score", "es_anomalia", "evaluable_modelo", "puntaje_total", "ranking", "motivo"]
    out = d[cols].copy()
    out["entidad_norm"] = out[COL["entidad"]].map(nombre_limpio)
    out["plazo_dias"] = d["plazo_modelo"]
    out["anomalia_score"] = out["anomalia_score"].round(6)
    out.sort_values("ranking", na_position="last").to_csv(os.path.join(pb_dir, "contratos_alertas.csv"), index=False, encoding="utf-8-sig")
    g = d.groupby(cod).agg(contratos_2mas=("n_senales", lambda s: int((s >= 2).sum())), contratos_s1=("s1", "sum"),
                           pct_s2=("s2", "mean"), pct_s3=("s3", "mean"), pct_anomalia=("es_anomalia", "mean")).reset_index()
    ok = d[d["s3_evaluable"]]
    c3 = ok.groupby(cod)["prov"].nunique().rename("contratistas_eval")
    c3s = d[d["s3"] == 1].groupby(cod)["prov"].nunique().rename("contratistas_s3")
    e = ent.merge(g, on=cod, how="left").merge(c3, left_on=cod, right_index=True, how="left").merge(c3s, left_on=cod, right_index=True, how="left")
    e["contratistas_s3"] = e["contratistas_s3"].fillna(0)
    e["pct_contratistas_s3"] = e["contratistas_s3"] / e["contratistas_eval"]
    e["pct_alertados"] = e["contratos_2mas"] / e["contratos"]
    e = e.rename(columns={"en_alerta": "entidad_en_alerta_s1"})
    if "entidad" in e.columns:
        e["entidad_norm"] = e["entidad"].map(nombre_limpio)
    e.round(6).to_csv(os.path.join(pb_dir, "entidades_resumen.csv"), index=False, encoding="utf-8-sig")
    N = len(d)
    tt = pd.DataFrame({
        "senal": ["Señal 1: contratación directa (entidades en alerta)", "Señal 2: supera la anualidad", "Señal 3: contratos simultáneos",
                  "Marca de anomalía del modelo"],
        "tipo": ["Señal SATI", "Señal SATI", "Señal SATI", "Modelo (no es señal del SATI)"],
        "contratos": [int(d["s1"].sum()), int(d["s2"].sum()), int(d["s3"].sum()), int(d["es_anomalia"].sum())]})
    tt["pct_del_total"] = tt["contratos"] / N
    tt["denominador"] = N
    tt.round(6).to_csv(os.path.join(pb_dir, "senales_resumen.csv"), index=False, encoding="utf-8-sig")
    dim = d.groupby(cod).agg(entidad=(COL["entidad"], "first"), sector=(COL["sector"], "first"), externa=("externa", "max")).reset_index()
    etiqueta_ext = "Externa verificada" if CFG.get("externas_origen") else "Candidata a externa (verificar)"
    dim["entidad_norm"] = dim["entidad"].map(nombre_limpio)
    dim["grupo_territorial"] = np.where(dim["externa"], etiqueta_ext, CFG["territorio"])
    dim.drop(columns="externa").to_csv(os.path.join(pb_dir, "dim_entidad.csv"), index=False, encoding="utf-8-sig")
    v = []
    v.append(dict(nivel="Total", filtro="Todos", contratos=N, valor_total=d[COL["valor"]].sum(), con_2_o_mas_senales=int((d["n_senales"] >= 2).sum()),
                  anomalias=int(d["es_anomalia"].sum())))
    for k, nom in (("anio", "Año"), (COL["sector"], "Sector")):
        for val, gg in d.groupby(k):
            v.append(dict(nivel=nom, filtro=val, contratos=len(gg), valor_total=gg[COL["valor"]].sum(),
                          con_2_o_mas_senales=int((gg["n_senales"] >= 2).sum()), anomalias=int(gg["es_anomalia"].sum())))
    pd.DataFrame(v).to_csv(os.path.join(pb_dir, "verificacion_tablero.csv"), index=False, encoding="utf-8-sig")
    R.h("15. Archivos para Power BI")
    R.p("Carpeta `powerbi/`: `contratos_alertas.csv` (una fila por contrato), `entidades_resumen.csv` (una fila por entidad), "
        "`senales_resumen.csv`, `dim_entidad.csv` (dimensión común) y `verificacion_tablero.csv` (cifras esperadas por año y por sector para probar los filtros).")
    R.t(pd.DataFrame(v).head(3), "Cifras de control del tablero (total y por año)", nd=0)


# ----------------------------------------------------------------------------------------------
def sec_graficas(R, df, out):
    """Tres gráficas PNG que resumen el resultado (equivalen a las páginas 2 y 3 del tablero). Se guardan en salidas/graficas/."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.ticker
    import matplotlib.pyplot as plt
    gdir = os.path.join(out, "graficas")
    os.makedirs(gdir, exist_ok=True)
    morado, naranja = "#6F4E8E", "#E8895A"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    N = len(df)
    nota = f"Elaboración propia con datos de SECOP II. {N:,} contratos.".replace(",", ".")

    # 1. Contratos según la señal que activan
    vals = [int(df["s1"].sum()), int(df["s2"].sum()), int(df["s3"].sum()), int(df["es_anomalia"].sum())]
    nombres = ["Señal 1:\ncontratación directa", "Señal 2:\nsupera la anualidad", "Señal 3:\ncontratos simultáneos", "Anomalía\ndel modelo"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    b = ax.bar(nombres, vals, color=[morado] * 3 + [naranja])
    for r, v in zip(b, vals):
        ax.text(r.get_x() + r.get_width() / 2, v, f"{v:,}".replace(",", "."), ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("Contratos")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v):,}".replace(",", ".")))
    ax.set_title("Contratos según la señal que activan")
    fig.text(0.01, 0.01, nota + " Un contrato puede activar varias señales.", fontsize=7, color="gray")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(gdir, "01_contratos_por_senal.png"), dpi=200)
    plt.close(fig)

    # 2. Contratos según el número de señales
    k = df["n_senales"].value_counts().reindex([0, 1, 2, 3], fill_value=0)
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    b = ax.bar([str(i) for i in k.index], k.values, color=morado)
    for r, v in zip(b, k.values):
        ax.text(r.get_x() + r.get_width() / 2, v, f"{int(v):,}".replace(",", "."), ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("Número de señales del SATI activadas")
    ax.set_ylabel("Contratos")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v):,}".replace(",", ".")))
    ax.set_title("Contratos según el número de señales")
    fig.text(0.01, 0.01, nota, fontsize=7, color="gray")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(gdir, "02_contratos_por_numero_de_senales.png"), dpi=200)
    plt.close(fig)

    # 3. Entidades con mayor proporción de contratos con dos o más señales
    cod, nom = COL["cod_entidad"], COL["entidad"]
    g = df.groupby(cod).agg(entidad=(nom, lambda x: x.value_counts().idxmax()), contratos=(COL["id"], "count"),
                            con2=("n_senales", lambda x: int((x >= 2).sum())))
    g = g[g["contratos"] >= CFG["min_contratos"]].copy()
    g["pct"] = g["con2"] / g["contratos"] * 100
    top = g.nlargest(15, "pct").iloc[::-1]
    if top.empty:
        R.h("17. Gráficas")
        R.p("Se guardaron `01_contratos_por_senal.png` y `02_contratos_por_numero_de_senales.png`. La gráfica de entidades no se generó: "
            f"ninguna entidad tiene al menos {CFG['min_contratos']} contratos en este territorio y periodo.")
        return
    etiquetas = [nombre_limpio(x)[:48] for x in top["entidad"]]
    fig, ax = plt.subplots(figsize=(9, 6))
    b = ax.barh(etiquetas, top["pct"], color=morado)
    for r, v in zip(b, top["pct"]):
        ax.text(v, r.get_y() + r.get_height() / 2, f" {v:.1f} %".replace(".", ","), va="center", fontsize=8)
    ax.set_xlabel("Contratos con dos o más señales (%)")
    ax.set_title("Entidades con mayor proporción de contratos con dos o más señales*")
    fig.text(0.01, 0.01, f"*Solo entidades con al menos {CFG['min_contratos']} contratos. Una proporción alta no implica irregularidad: indica dónde conviene revisar primero. " + nota,
             fontsize=6.5, color="gray", wrap=True)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(gdir, "03_entidades_con_mas_contratos_alertados.png"), dpi=200)
    plt.close(fig)
    R.h("17. Gráficas")
    R.p("Se guardaron en `graficas/`: `01_contratos_por_senal.png`, `02_contratos_por_numero_de_senales.png` y `03_entidades_con_mas_contratos_alertados.png`. "
        "Equivalen a las páginas 2 y 3 del tablero y se generan sin necesidad de Power BI.")


def seccion(R, nombre, fn, *args):
    """Ejecuta una sección de evaluación. Si el territorio no tiene datos suficientes (por ejemplo, ninguna entidad con 30 contratos),
    lo deja escrito en el reporte y sigue, para que igual se generen las tablas del tablero y las gráficas."""
    try:
        return fn(*args)
    except (ZeroDivisionError, IndexError, ValueError, KeyError, TypeError) as e:
        msg = f"Sección omitida ({nombre}): datos insuficientes para calcularla ({type(e).__name__}: {e})."
        print("AVISO: " + msg, file=sys.stderr)
        R.p("**" + msg + "**")


def main(argv=None):
    for _f in (sys.stdout, sys.stderr):          # consolas de Windows (cp1252) no imprimen «→» ni tildes raras
        try:
            _f.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--salida", default="salidas")
    ap.add_argument("--rapido", action="store_true")
    ap.add_argument("--sin-lof", action="store_true")
    ap.add_argument("--objetivo-s3", type=int, default=None)
    ap.add_argument("--s3-inclusivo", action="store_true")
    ap.add_argument("--s3-sin-requerir-inicio", action="store_true")
    ap.add_argument("--con-valor-cero", action="store_true")
    ap.add_argument("--externas-archivo", default=None, help="CSV verificado (Codigo Entidad, verificacion_manual='Externa confirmada') que reemplaza la regla de texto")
    ap.add_argument("--territorio", default="Bogotá D.C.", help="Nombre del territorio para el reporte y el tablero (por defecto Bogotá D.C.). Con otro valor se omite la comparación con las cifras del cuaderno de Bogotá.")
    ap.add_argument("--periodo", nargs=2, type=int, default=[2024, 2025], metavar=("DESDE", "HASTA"), help="Años de análisis (por defecto 2024 2025)")
    ap.add_argument("--regla-externas", default=None, help="Expresión regular sobre el nombre de la entidad para marcar candidatas a externas. Por defecto la de Bogotá (cundinamarca|valle); usar \"\" para desactivarla en otros territorios.")
    ap.add_argument("--comparar-con", default=None, help="SECOP_II_2024_2025_con_senales.csv del cuaderno, para verificar contrato por contrato")
    a = ap.parse_args(argv)
    if a.s3_inclusivo:
        CFG["s3_estricto"] = False
    if a.s3_sin_requerir_inicio:
        CFG["s3_requiere_inicio"] = False
    if a.con_valor_cero:
        CFG["excluir_valor_cero"] = False
    if a.externas_archivo:
        CFG["externas_archivo"] = a.externas_archivo
    CFG["periodo"] = (a.periodo[0], a.periodo[1])
    _t = "".join(c for c in unicodedata.normalize("NFD", a.territorio) if unicodedata.category(c) != "Mn").lower()
    es_bogota = "bogota" in _t
    CFG["territorio"] = "Bogotá D.C." if es_bogota else a.territorio
    if a.regla_externas is not None:
        CFG["regla_externas"] = a.regla_externas
    if not es_bogota:
        CFG["verifica_cuaderno"] = False
        if a.regla_externas is None:
            CFG["regla_externas"] = ""      # la regla por defecto es de Bogotá; en otro territorio se activa solo si se pide
    out = a.salida
    ev_dir, pb_dir = os.path.join(out, "evaluacion"), os.path.join(out, "powerbi")
    for p in (out, ev_dir, pb_dir):
        os.makedirs(p, exist_ok=True)
    R = Reporte(os.path.join(out, "reporte.md"))
    R.p(f"# Reporte del pipeline — SECOP II, {CFG['territorio']}, {CFG['periodo'][0]}-{CFG['periodo'][1]}")
    sec_entorno(R, a.csv, a, out)
    raw = cargar(a.csv)
    d, ctx, flujo = preparar(raw)
    sec_flujo_calidad(R, raw, d, flujo, ev_dir)
    seccion(R, "descriptivos", sec_descriptivos, R, d, ev_dir)
    seccion(R, "modalidades", sec_modalidades, R, d, ev_dir)
    R.h("Cálculo base")
    df, ent, info = calcular(d, ctx)
    R.p(f"Contratos: {len(df)} | entidades: {df[COL['cod_entidad']].nunique()} | valor total: {df[COL['valor']].sum():,.0f} COP | "
        f"S1: {int(df.s1.sum())} | S2: {int(df.s2.sum())} | S3: {int(df.s3.sum())} | anomalías: {int(df.es_anomalia.sum())}")
    sec_verificacion(R, df, a.comparar_con, ev_dir)
    seccion(R, "sensibilidad señal 1", sec_s1_sens, R, d, ev_dir)
    seccion(R, "prevalencia señal 2", sec_s2_prev, R, df, ev_dir)
    seccion(R, "señal 3", sec_s3, R, df, ctx, ev_dir, a.objetivo_s3)
    seccion(R, "tablas 6 y 7", sec_tablas_6_7, R, df, ev_dir)
    seccion(R, "contingencia", sec_contingencia, R, df, ev_dir)
    seccion(R, "pesos", sec_pesos, R, df, ev_dir, a.rapido)
    seccion(R, "modelo", sec_modelo, R, df, info, ev_dir, a.rapido, a.sin_lof)
    seccion(R, "comparación de rankings", sec_comparacion_rankings, R, df, ev_dir)
    seccion(R, "escenarios territoriales", sec_territorial, R, d, ctx, ev_dir, df, a.rapido)
    seccion(R, "muestra para revisión", sec_muestra, R, df, ev_dir, out)
    seccion(R, "diccionario", sec_diccionario, R, raw, df, ev_dir)
    exportar_powerbi(R, df, ent, pb_dir)
    # top 10 entidades por proporción de contratos alertados (Tabla del documento)
    e = pd.read_csv(os.path.join(pb_dir, "entidades_resumen.csv"))
    top = e[e["contratos"] >= CFG["min_contratos"]].nlargest(10, "pct_alertados")[["entidad", "contratos", "contratos_2mas", "pct_alertados"]]
    top["pct_alertados"] *= 100
    R.h("16. Ranking de entidades por proporción de contratos con 2 o más señales")
    R.t(top, "Top 10 (entidades con ≥ 30 contratos)", nd=2)
    sec_graficas(R, df, out)
    R.guardar()
    print(f"\nListo. Reporte en {os.path.join(out, 'reporte.md')}")


if __name__ == "__main__":
    main()
