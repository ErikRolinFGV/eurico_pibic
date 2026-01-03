
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import pandas as pd

def read_csv_robust(path):
    """
    Lê CSV tentando encodings comuns (utf-8, utf-8-sig, latin-1).
    """
    for enc in ['utf-8', 'utf-8-sig', 'latin-1']:
        try:
            return pd.read_csv(path, encoding=enc)
        except Exception as e:
            last_err = e
    raise last_err

def main(v3_path, faltantes_path):
    # 1) Ler os dois arquivos
    v3   = read_csv_robust(v3_path)
    falt = read_csv_robust(faltantes_path)

    # 2) Garantir que faltantes tenha as mesmas colunas e ordem do v3
    for col in v3.columns:
        if col not in falt.columns:
            falt[col] = ""  # cria colunas ausentes com vazio
    falt = falt[v3.columns]  # reordena para bater com v3

    # 3) Empilhar (concat)
    merged = pd.concat([v3, falt], ignore_index=True)

    # 4) Dedup 1: por site_dom (se existir)
    if 'site_dom' in merged.columns:
        before = len(merged)
        # Ordena por site_dom para manter a primeira ocorrência
        merged = merged.sort_values(by=['site_dom']).drop_duplicates(subset=['site_dom'], keep='first')
        print(f"[Dedup site_dom] {before} -> {len(merged)}")

    # 5) Dedup 2: por nome_veiculo (apenas em quem não tem site_dom)
    if 'nome_veiculo' in merged.columns:
        before = len(merged)
        # separa quem não tem site_dom (vazio/NaN); se a coluna não existir, considera tudo sem dom
        if 'site_dom' in merged.columns:
            no_dom_mask = merged['site_dom'].fillna('').astype(str).str.strip() == ''
            no_dom = merged.loc[no_dom_mask].copy()
            rest   = merged.loc[~no_dom_mask].copy()
        else:
            no_dom = merged.copy()
            rest   = merged.iloc[0:0].copy()  # vazio

        # remove duplicatas por nome_veiculo apenas dentro do grupo sem dom
        no_dom = no_dom.drop_duplicates(subset=['nome_veiculo'], keep='first')

        merged = pd.concat([rest, no_dom], ignore_index=True)
        print(f"[Dedup nome_veiculo (sem site_dom)] {before} -> {len(merged)}")

    # 6) Salvar
    out_path = "Amazônia_Consolidado_por_site_v3_PLUS_faltantes_DEDUP.csv"
    merged.to_csv(out_path, index=False, encoding="utf-8")

    print(f"\n✅ OK! Arquivo gerado: {out_path}")
    print(f"Linhas total (após dedup): {len(merged)}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso: python merge_csvs_dedup.py <Amazônia_Consolidado_por_site_v3.csv> <Amazônia_Faltantes_para_incluir_v4.csv>")
        raise SystemExit(1)
    main(sys.argv[1], sys.argv[2])
