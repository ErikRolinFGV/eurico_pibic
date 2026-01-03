
# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
import re, unicodedata
from urllib.parse import urlparse

# Entradas
ANTIGO = "Amazônia_Antiga_Filtrada.csv"
NOVO   = "Amazônia_Nova_Limpa.csv"

# Saídas
OUT_DETALHE = "Amazônia_Duplicatas_por_Links_detalhado.csv"
OUT_RESUMO  = "Amazônia_Duplicatas_por_Links_resumo.csv"
OUT_UNICOS  = "Amazônia_Links_Consolidados_unicos.csv"

# Leitura e marcação de origem
antigo = pd.read_csv(ANTIGO, dtype=str, encoding="utf-8")
novo   = pd.read_csv(NOVO,   dtype=str, encoding="utf-8")
antigo["origem"] = "antigo"
novo["origem"]   = "novo"

# Alinha colunas pela união
all_cols = list(pd.Index(antigo.columns).union(pd.Index(novo.columns)))
antigo = antigo.reindex(columns=all_cols)
novo   = novo.reindex(columns=all_cols)
df = pd.concat([antigo, novo], ignore_index=True)

# Colunas de links (usar só as que existem)
link_cols = [c for c in ["facebook","twitter","instagram","youtube","site","whatsapp","linkedin","tiktok","outro"] if c in df.columns]

# Normalização de URL
SCHEMES = ("http://","https://")
def normalize_url(u: str) -> str:
    if pd.isna(u):
        return ""
    s = str(u).strip()
    if s == "":
        return ""
    if not s.lower().startswith(SCHEMES):
        if s.lower().startswith("www.") or ("." in s.split("/")[0]):
            s = "https://" + s
    try:
        p = urlparse(s)
        netloc = (p.netloc or "").lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = re.sub(r"/+", "/", p.path or "")
        if path.endswith("/") and len(path) > 1:
            path = path[:-1]
        # ignorar query/fragmento
        return ("https://" if p.scheme in ("https","http") else "") + netloc + path
    except Exception:
        s2 = s.strip().lower()
        return s2[:-1] if s2.endswith("/") else s2

# Aplica normalização
for c in link_cols:
    df[f"{c}__norm"] = df[c].apply(normalize_url)

# Fingerprint por tupla de links normalizados
fp_cols = [f"{c}__norm" for c in link_cols]
if fp_cols:
    df["fingerprint"] = df[fp_cols].apply(lambda r: tuple(r.values.tolist()), axis=1)
else:
    df["fingerprint"] = df["nome_veiculo"].fillna("").str.strip().str.lower()

# Quantidade de links válidos — ajuda a escolher representante
df["num_links"] = df[fp_cols].apply(lambda r: sum(x != "" for x in r.values), axis=1) if fp_cols else 0

# Grupo e duplicatas
df["grp_id"] = pd.util.hash_pandas_object(df["fingerprint"], index=False).astype("int64")
grp_sizes = df.groupby("fingerprint").size()
dups_mask = df["fingerprint"].isin(grp_sizes[grp_sizes > 1].index)
df_dups = df[dups_mask].copy()

# --- Detalhe das duplicatas ---
det_cols = ["grp_id","origem","nome_veiculo","uf","municipio","segmento","num_links"] + link_cols
df_dups_det = df_dups.reindex(columns=det_cols).sort_values(["grp_id","origem","nome_veiculo"])
df_dups_det.to_csv(OUT_DETALHE, index=False, encoding="utf-8")

# --- Resumo das duplicatas ---
rows = []
for fp, sub in df_dups.groupby("fingerprint"):
    row = {
        "grp_id": int(pd.util.hash_pandas_object(pd.Series([fp]), index=False).iloc[0]),
        "tamanho_grupo": len(sub),
        "origens": ",".join(sorted(sub["origem"].unique())),
        "ufs": ",".join(sorted([u for u in sub["uf"].dropna().unique()])),
        "segmentos": ",".join(sorted([s for s in sub["segmento"].dropna().unique()])),
        "nomes": "|".join(sorted([n for n in sub["nome_veiculo"].dropna().unique()])),
        "num_links_max": int(sub["num_links"].max()),
    }
    for i, c in enumerate(link_cols):
        row[f"{c}__norm_repr"] = fp[i] if i < len(fp) else ""
    rows.append(row)
pd.DataFrame(rows).to_csv(OUT_RESUMO, index=False, encoding="utf-8")

# --- Consolidação: representante único por fingerprint ---
status_col = "Status" if "Status" in df.columns else None
def score_row(r):
    score = (r["num_links"] or 0) * 10
    if r["origem"] == "antigo":
        score += 5
    if status_col and isinstance(r.get(status_col), str) and r.get(status_col).strip().lower().startswith("check"):
        score += 3
    return score

df["__score"] = df.apply(score_row, axis=1)
idx_rep = df.sort_values(["fingerprint","__score"], ascending=[True, False]).groupby("fingerprint", as_index=False).head(1).index
rep = df.loc[idx_rep].copy()

# Agregados para rastreabilidade
agg = df.groupby("fingerprint").agg({
    "origem": lambda s: ",".join(sorted(s.unique())),
    "nome_veiculo": lambda s: "|".join(sorted(s.dropna().unique())),
    "uf": lambda s: ",".join(sorted(s.dropna().unique())),
    "municipio": lambda s: ",".join(sorted(s.dropna().unique())),
    "segmento": lambda s: ",".join(sorted(s.dropna().unique())),
    "num_links": "max"
}).reset_index(drop=True)

rep = rep.reset_index(drop=True)
rep["origens_agregadas"]   = agg["origem"]
rep["nomes_agregados"]     = agg["nome_veiculo"]
rep["ufs_agregadas"]       = agg["uf"]
rep["municipios_agregados"]= agg["municipio"]
rep["segmentos_agregados"] = agg["segmento"]
rep["num_links_agregado"]  = agg["num_links"]

# Saída compacta para o laboratório
out_cols = ["nome_veiculo","origem","ufs_agregadas","municipios_agregados","segmentos_agregados","origens_agregadas","num_links_agregado"] + link_cols
rep_out = rep.reindex(columns=[c for c in out_cols if c in rep.columns])
rep_out.to_csv(OUT_UNICOS, index=False, encoding="utf-8")

print("OK. Arquivos gerados:",
      OUT_DETALHE, OUT_RESUMO, OUT_UNICOS, sep="\n")

#***************************************************************************************************************************************


import pandas as pd
from urllib.parse import urlparse

# Entradas
FNAME = "Amazônia_Links_Consolidados_unicos.csv"

# Leitura
df = pd.read_csv(FNAME, dtype=str, encoding="utf-8")

# Função de domínio do site
def site_domain(u):
    if pd.isna(u) or not str(u).strip():
        return ""
    s = str(u).strip()
    if not s.lower().startswith(("http://","https://")):
        if s.lower().startswith("www.") or ("." in s.split("/")[0]):
            s = "https://" + s
    p = urlparse(s)
    netloc = (p.netloc or "").lower()
    return netloc[4:] if netloc.startswith("www.") else netloc

df["site_dom"] = df["site"].apply(site_domain)

# Score: mais links preenchidos; preferir 'antigo'
def score_row(r):
    links = [r.get(c) for c in ["facebook","twitter","instagram","youtube","site","whatsapp","linkedin","tiktok"]]
    num_links = sum(bool(str(x or "").strip()) for x in links)
    score = num_links * 10 + (5 if r.get("origem") == "antigo" else 0)
    return score

df["__score"] = df.apply(score_row, axis=1)

# Consolidação por domínio
reps = []
for dom, sub in df.groupby("site_dom"):
    if dom == "":  # sem site: pode tratar depois com similaridade, se desejar
        continue
    best = sub.sort_values("__score", ascending=False).iloc[0].copy()
    # preenche lacunas do best usando os demais do grupo
    for c in ["facebook","twitter","instagram","youtube","site","whatsapp","linkedin","tiktok"]:
        if not str(best.get(c) or "").strip():
            vals = [v for v in sub[c].dropna().astype(str).tolist() if v.strip()]
            if vals:
                best[c] = vals[0]
    best["nomes_agregados"] = "|".join(sorted(sub["nome_veiculo"].dropna().unique()))
    best["origens_agregadas"] = ",".join(sorted(sub["origem"].dropna().unique()))
    reps.append(best)

out = pd.DataFrame(reps)
out.to_csv("Amazônia_Consolidado_por_site_v3.csv", index=False, encoding="utf-8")
