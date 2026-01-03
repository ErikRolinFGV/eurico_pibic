
import pandas as pd
import unicodedata
import re
from urllib.parse import urlparse

# =========================
# Configurações de I/O
# =========================
INPUT_XLSX = "Amazônia_Nova.xlsx"          # arquivo de entrada (Excel)
OUTPUT_CSV  = "Amazônia_Nova_Limpa2.csv"   # saída pedida
MAKE_TXT_REPORT = True                      # se True, salva TXT com estatísticas
REPORT_FILE = "Amazônia_Nova_Limpa2_stats.txt"

# =========================
# Utilidades de normalização
# =========================
def remove_accents(text: str) -> str:
    """Remove acentos usando NFKD."""
    text = unicodedata.normalize('NFKD', text)
    return ''.join(ch for ch in text if not unicodedata.combining(ch))

def normalize_name(name: str) -> str:
    """Minúsculas, remove acentos e qualquer caractere que não seja a-z0-9."""
    if pd.isna(name):
        return ''
    s = str(name).lower().strip()
    s = remove_accents(s)
    s = re.sub(r'[^a-z0-9]', '', s)
    return s

# Mapeia domínios equivalentes (X/Twitter, versões 'm.' e 'web.' etc.)
DOMAIN_MAP = {
    'x.com': 'twitter.com',
    'mobile.twitter.com': 'twitter.com',
    'm.twitter.com': 'twitter.com',
    'm.facebook.com': 'facebook.com',
    'web.facebook.com': 'facebook.com',
    'pt-br.facebook.com': 'facebook.com',
    'm.youtube.com': 'youtube.com',
    'youtu.be': 'youtube.com',
    'www.youtube.com': 'youtube.com',
    'www.facebook.com': 'facebook.com',
    'www.twitter.com': 'twitter.com',
    'www.instagram.com': 'instagram.com',
}

def normalize_url(url: str) -> str:
    """
    Normaliza URL:
    - minúsculas
    - remove http/https
    - remove fragmento após '#'
    - remove 'www.'
    - remove barra final
    - consolida domínios equivalentes (ex.: x.com -> twitter.com)
    """
    if pd.isna(url) or str(url).strip() == '':
        return ''
    s = str(url).strip().lower()
    s = s.split('#')[0]                     # fragmento
    s = re.sub(r'^https?://', '', s)        # protocolo
    parsed = urlparse('http://' + s)        # força esquema para parse
    netloc = parsed.netloc.replace('www.', '')
    netloc = DOMAIN_MAP.get(netloc, netloc)
    path = parsed.path.rstrip('/')
    return f"{netloc}{path}"

# =========================
# Carregar Excel
# =========================
# OBS: engine='openpyxl' é necessário para .xlsx
df = pd.read_excel(INPUT_XLSX, dtype=str, engine="openpyxl")

# Padroniza nomes de colunas
df.columns = [c.strip() for c in df.columns]

# Garante presença das colunas de links
link_cols = ["facebook", "twitter", "instagram", "youtube", "site"]
for c in link_cols:
    if c not in df.columns:
        df[c] = pd.NA

# =========================
# Estatísticas iniciais
# =========================
original_rows = len(df)
original_cols = len(df.columns)

# Normaliza nome e links
df["nome_norm"] = df["nome_veiculo"].apply(normalize_name)
for c in link_cols:
    df[f"{c}_norm"] = df[c].apply(normalize_url)

stats = {}
stats["inicio"] = {
    "linhas_iniciais": int(original_rows),
    "colunas_iniciais": int(original_cols),
    "linhas_com_nome_vazio": int((df["nome_norm"] == "").sum()),
}

# Agrupamento por nome normalizado (para medir duplicidades de nome antes de dedup)
grp_by_name = df.groupby("nome_norm").size()
dupe_groups = grp_by_name[grp_by_name > 1]
stats["agrupamento_por_nome"] = {
    "grupos_total": int(grp_by_name.shape[0]),
    "grupos_com_mais_de_uma_linha": int(dupe_groups.shape[0]),
    "linhas_em_grupos_com_duplicidade_de_nome": int(df[df["nome_norm"].isin(dupe_groups.index)].shape[0]),
}

# =========================
# Deduplicação reforçada
# =========================
# Cria assinatura de links (tupla das 5 colunas normalizadas)
sig_cols = [f"{c}_norm" for c in link_cols]
df["link_signature"] = df[sig_cols].apply(lambda r: tuple(r.values.tolist()), axis=1)

before = len(df)
# Remove duplicatas apenas quando (nome_norm, link_signature) são idênticos
df_dedup = df.drop_duplicates(subset=["nome_norm", "link_signature"])
removed = before - len(df_dedup)

# Mede quantos nomes seguem com múltiplas assinaturas (links diferentes)
grp_after = df_dedup.groupby("nome_norm").size()
multi_sig_groups = grp_after[grp_after > 1]
stats["deduplicacao_por_links"] = {
    "linhas_antes_dedup": int(before),
    "linhas_depois_dedup": int(len(df_dedup)),
    "removidas_por_mesma_assinatura_de_links": int(removed),
    "grupos_com_varios_registros_por_nome_por_links_diferentes": int(multi_sig_groups.shape[0]),
    "total_registros_em_grupos_multiplos_pos_dedup": int(df_dedup[df_dedup["nome_norm"].isin(multi_sig_groups.index)].shape[0]),
}

# =========================
# Limpeza de colunas auxiliares e salvar
# =========================
df_out = df_dedup.drop(columns=["nome_norm", "link_signature"] + sig_cols, errors="ignore")
df_out.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

# =========================
# Relatório
# =========================
report_lines = []
report_lines.append("=== Relatório de Estatísticas de Limpeza (Amazônia_Nova_Limpa2) ===")
report_lines.append(f"1) Início: linhas={stats['inicio']['linhas_iniciais']}, colunas={stats['inicio']['colunas_iniciais']}")
report_lines.append(f"   - Linhas com nome vazio (após normalização): {stats['inicio']['linhas_com_nome_vazio']}")
report_lines.append(f"2) Agrupamento por nome normalizado: total_grupos={stats['agrupamento_por_nome']['grupos_total']}")
report_lines.append(f"   - Grupos com duplicidade de nome: {stats['agrupamento_por_nome']['grupos_com_mais_de_uma_linha']}")
report_lines.append(f"   - Linhas dentro desses grupos: {stats['agrupamento_por_nome']['linhas_em_grupos_com_duplicidade_de_nome']}")
report_lines.append("3) Deduplicação por links (comparando Facebook/Twitter/Instagram/YouTube/Site):")
report_lines.append(f"   - Linhas antes: {stats['deduplicacao_por_links']['linhas_antes_dedup']}")
report_lines.append(f"   - Linhas depois: {stats['deduplicacao_por_links']['linhas_depois_dedup']}")
report_lines.append(f"   - Removidas (mesma assinatura de links): {stats['deduplicacao_por_links']['removidas_por_mesma_assinatura_de_links']}")
report_lines.append(f"   - Grupos (mesmo nome) que permaneceram com múltiplos registros (links distintos): {stats['deduplicacao_por_links']['grupos_com_varios_registros_por_nome_por_links_diferentes']}")
report_lines.append(f"   - Total de registros dentro desses grupos: {stats['deduplicacao_por_links']['total_registros_em_grupos_multiplos_pos_dedup']}")

# Imprime no console
print("\n".join(report_lines))

# Opcional: grava TXT
if MAKE_TXT_REPORT:
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))
