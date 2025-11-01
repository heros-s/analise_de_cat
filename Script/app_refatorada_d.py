import streamlit as st
import pandas as pd
import numpy as np
import io, csv, unicodedata, re
import os
import glob
import pydeck as pdk
from typing import Optional, Tuple, List, Dict

# Configuração da página
st.set_page_config(page_title="Observatório — Acidentes de Trabalho", layout="wide")

# ---------------- Utilidades ----------------
def _strip_accents(s: str) -> str:
    """Remove acentos de uma string"""
    if not isinstance(s, str):
        return s
    return ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch))

def normalize_name(c: str) -> str:
    """Normaliza nomes de colunas"""
    c0 = _strip_accents(str(c).strip()).lower()
    c0 = re.sub(r'[^0-9a-z]+', '_', c0)
    c0 = re.sub(r'_+', '_', c0).strip('_')
    return c0

def normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza os cabeçalhos do DataFrame"""
    df = df.copy()
    df.columns = [normalize_name(c) for c in df.columns]
    return df

def ensure_unique_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Remove colunas duplicadas mantendo a primeira ocorrência"""
    dup = df.columns.duplicated()
    return df.loc[:, ~dup].copy()

def sniff_delimiter(sample_bytes: bytes) -> Optional[str]:
    """Detecta automaticamente o delimitador do CSV"""
    try:
        dialect = csv.Sniffer().sniff(sample_bytes.decode("latin1", errors="ignore"))
        return dialect.delimiter
    except Exception:
        return None

def _read_bytes(src) -> bytes:
    """Lê bytes de diferentes fontes"""
    if hasattr(src, "read"):
        return src.read()
    elif isinstance(src, (bytes, bytearray)):
        return bytes(src)
    else:
        with open(src, "rb") as f:
            return f.read()

ENCODINGS_BR = ["latin1", "utf-8-sig", "utf-8", "cp1252"]

@st.cache_data(show_spinner=False)
def load_csv_simple(src,
                    sep_opt: Optional[str] = None,
                    decimal_opt: str = ",",
                    skiprows: int = 0,
                    encodings: List[str] = ENCODINGS_BR) -> Tuple[pd.DataFrame, str, str]:
    """Carrega CSV com detecção automática de encoding e separador"""
    raw = _read_bytes(src)
    seps = [sep_opt] if sep_opt else []
    
    auto = sniff_delimiter(raw[:65536])
    if auto and auto not in seps: 
        seps.append(auto)
    
    for s in [";", ",", "\t", "|"]:
        if s not in seps:
            seps.append(s)
    
    seps = [s for s in seps if s is not None]
    seps = list(dict.fromkeys(seps))

    last_err = None
    for enc in encodings:
        for sep in seps:
            try:
                bio = io.BytesIO(raw)
                df = pd.read_csv(
                    bio, sep=sep, engine="python", encoding=enc,
                    on_bad_lines="skip", quotechar='"', escapechar="\\",
                    skiprows=skiprows, decimal=decimal_opt
                )
                if df.shape[1] >= 1:
                    return df, enc, sep
            except Exception as e:
                last_err = e
                continue
    raise RuntimeError(f"Falha ao ler o CSV. Último erro: {last_err}")

@st.cache_data(show_spinner=False)
def load_all_csvs_from_folder(folder_path: str, 
                            sep_opt: Optional[str] = None,
                            decimal_opt: str = ",",
                            skiprows: int = 0,
                            encodings: List[str] = ENCODINGS_BR) -> pd.DataFrame:
    """Carrega todos os arquivos CSV de uma pasta e concatena"""
    csv_pattern = os.path.join(folder_path, "*.csv")
    csv_files = glob.glob(csv_pattern)
    
    if not csv_files:
        if os.path.isfile(folder_path) and folder_path.lower().endswith('.csv'):
            csv_files = [folder_path]
        else:
            raise FileNotFoundError(f"Nenhum arquivo CSV encontrado em: {folder_path}")
    
    st.info(f"📁 Encontrados {len(csv_files)} arquivos CSV")
    
    all_dfs = []
    file_info = []
    
    for csv_file in csv_files:
        try:
            df_temp, enc_used, sep_used = load_csv_simple(
                csv_file, sep_opt=sep_opt, decimal_opt=decimal_opt,
                skiprows=skiprows, encodings=encodings
            )
            
            df_temp['arquivo_origem'] = os.path.basename(csv_file)
            all_dfs.append(df_temp)
            file_info.append({
                'arquivo': os.path.basename(csv_file),
                'linhas': len(df_temp),
                'encoding': enc_used,
                'separador': sep_used
            })
            
        except Exception as e:
            st.warning(f"⚠️ Erro ao carregar {csv_file}: {str(e)}")
            continue
    
    if not all_dfs:
        raise RuntimeError("Nenhum arquivo CSV pôde ser carregado")
    
    final_df = pd.concat(all_dfs, ignore_index=True)
    st.success(f"✅ Carregados {len(all_dfs)} arquivos com {len(final_df):,} registros")
    
    info_df = pd.DataFrame(file_info)
    with st.expander("📊 Informações dos arquivos carregados"):
        st.dataframe(info_df, use_container_width=True)
    
    return final_df

def ensure_datetime(df: pd.DataFrame, col: Optional[str]) -> Optional[str]:
    """Converte coluna para datetime"""
    if not col or col not in df.columns:
        return None
    try:
        df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
    except Exception:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return col

def style_heatmap(df: pd.DataFrame, cmap: str = "Blues"):
    """Aplica gradient de cor ao DataFrame"""
    try:
        return df.style.background_gradient(cmap=cmap)
    except Exception:
        return df

# --------------- Mapeamentos ---------------

UF_SIGLAS = {
    "acre":"AC","alagoas":"AL","amapa":"AP","amazonas":"AM","bahia":"BA",
    "ceara":"CE","distrito federal":"DF","espirito santo":"ES","goias":"GO",
    "maranhao":"MA","mato grosso":"MT","mato grosso do sul":"MS",
    "minas gerais":"MG","para":"PA","paraiba":"PB","parana":"PR",
    "pernambuco":"PE","piaui":"PI","rio de janeiro":"RJ",
    "rio grande do norte":"RN","rio grande do sul":"RS",
    "rondonia":"RO","roraima":"RR","santa catarina":"SC",
    "sao paulo":"SP","sergipe":"SE","tocantins":"TO"
}

UF_REGIAO = {
    "AC":"Norte","AP":"Norte","AM":"Norte","PA":"Norte","RO":"Norte","RR":"Norte","TO":"Norte",
    "AL":"Nordeste","BA":"Nordeste","CE":"Nordeste","MA":"Nordeste","PB":"Nordeste",
    "PE":"Nordeste","PI":"Nordeste","RN":"Nordeste","SE":"Nordeste",
    "DF":"Centro-Oeste","GO":"Centro-Oeste","MT":"Centro-Oeste","MS":"Centro-Oeste",
    "ES":"Sudeste","MG":"Sudeste","RJ":"Sudeste","SP":"Sudeste",
    "PR":"Sul","RS":"Sul","SC":"Sul"
}

def normalize_uf_name(x: str) -> str:
    """Normaliza nome de UF"""
    x = _strip_accents(str(x)).strip().lower()
    x = re.sub(r'\s+', ' ', x)
    return x

def derive_sigla_from_name(x: str) -> Optional[str]:
    """Deriva sigla da UF a partir do nome"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    s = str(x).strip()
    
    # Se já é uma sigla de 2 letras, retorna em maiúsculo
    if re.fullmatch(r'[A-Za-z]{2}', s):
        return s.upper()
    
    # Normaliza e busca no dicionário
    key = normalize_uf_name(s)
    sigla = UF_SIGLAS.get(key)
    
    # Se não encontrou, tenta buscar de forma parcial
    if not sigla:
        for nome_uf, sigla_uf in UF_SIGLAS.items():
            if nome_uf in key or key in nome_uf:
                return sigla_uf
    
    return sigla

def derive_regiao_from_sigla(sigla: Optional[str]) -> Optional[str]:
    """Deriva região a partir da sigla da UF"""
    if not sigla:
        return None
    return UF_REGIAO.get(sigla.upper())

@st.cache_data(show_spinner="Carregando mapeamento de municípios...")
def load_municipio_mapping(file_path: str = "municipios.txt") -> Dict[str, str]:
    """Carrega mapeamento de municípios de arquivo TXT"""
    municipio_map = {}
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or '\t' not in line:
                    continue
                
                parts = line.split('\t')
                if len(parts) == 2:
                    key = parts[0].strip()
                    value = parts[1].strip()
                    municipio_map[key] = value
        
        if municipio_map:
            st.success(f"✅ Mapeamento de {len(municipio_map)} municípios carregado")
        return municipio_map
        
    except FileNotFoundError:
        st.warning(f"⚠️ Arquivo '{file_path}' não encontrado. Mapeamento de municípios desabilitado.")
        return {}
    except Exception as e:
        st.warning(f"⚠️ Erro ao carregar mapeamento de municípios: {e}")
        return {}

def extract_municipio_name(munic_value: str) -> str:
    """
    Extrai o nome do município de valores no formato 'CODIGO-NOME'
    Exemplo: '330455-Rio de Janeiro' -> 'Rio de Janeiro'
    """
    if pd.isna(munic_value) or not munic_value:
        return "Não Informado"
    
    munic_str = str(munic_value).strip()
    
    # Se tem hífen, é provável que seja formato CODIGO-NOME
    if '-' in munic_str:
        parts = munic_str.split('-', 1)  # Split apenas no primeiro hífen
        if len(parts) == 2:
            # Retorna a parte do nome (segunda parte)
            return parts[1].strip()
    
    # Se não tem hífen ou não conseguiu extrair, retorna o valor original
    return munic_str

# --------------- Mapeamento de Colunas ---------------
FIX_MAP = {
    "data": "data_acidente",
    "uf_acidente": "uf_munic_acidente",
    "uf_empregador": "uf_munic_empregador",
    "munic_empr": "munic_empr",
    "setor": "cnae2_0_empregador_1",
    "cnae_codigo": "cnae2_0_empregador",
    "lesao": "natureza_da_lesao",
    "origem": "agente_causador_acidente",
    "tipo_acidente": "tipo_do_acidente",
    "obito": "indica_obito_acidente"
}

# --------------- Processamento ---------------
def process_data(df: pd.DataFrame, municipio_map: Dict[str, str]) -> pd.DataFrame:
    """Processa e enriquece os dados"""
    
    # Normaliza headers
    df = normalize_headers(df)
    df = ensure_unique_columns(df)
    
    # Limpa espaços em colunas de texto
    for c in df.select_dtypes(include=['object']).columns:
        df[c] = df[c].astype(str).str.strip()
    
    # Verifica colunas necessárias
    missing = [FIX_MAP[k] for k in FIX_MAP if FIX_MAP[k] not in df.columns]
    if missing:
        st.warning(f"⚠️ Colunas não encontradas: {missing}")
    
    # Renomeia colunas
    rename_dict = {}
    for short_name, long_name in FIX_MAP.items():
        if long_name in df.columns:
            rename_dict[long_name] = short_name
    
    df = df.rename(columns=rename_dict)
    df = ensure_unique_columns(df)
    
    # Processa datas
    if "data" in df.columns:
        ensure_datetime(df, "data")
        df["ano"] = df["data"].dt.year
        df["mes"] = df["data"].dt.to_period("M").astype(str)
    
    # Processa UF
    possible_uf_columns = [
        "uf_empregador",
        "uf_munic_empregador", 
        "uf",
        "uf_acidente"
    ]
    
    uf_col_used = None
    for uf_col in possible_uf_columns:
        if uf_col in df.columns:
            uf_col_used = uf_col
            break
    
    if uf_col_used:
        df["uf_sigla"] = df[uf_col_used].apply(derive_sigla_from_name)
        df["regiao"] = df["uf_sigla"].apply(derive_regiao_from_sigla)
    else:
        df["uf_sigla"] = None
        df["regiao"] = None
    
    # Processa municípios
    if "munic_empr" in df.columns:
        if municipio_map:
            df["municipio_normalizado"] = df["munic_empr"].map(municipio_map)
            mask_nao_mapeado = df["municipio_normalizado"].isna()
            if mask_nao_mapeado.any():
                df.loc[mask_nao_mapeado, "municipio_normalizado"] = df.loc[mask_nao_mapeado, "munic_empr"].apply(extract_municipio_name)
        else:
            df["municipio_normalizado"] = df["munic_empr"].apply(extract_municipio_name)
    else:
        df["municipio_normalizado"] = "Não Disponível"
    
    # Processa óbito
    if "obito" in df.columns:
        df["obito_flag"] = df["obito"].str.strip().str.upper().isin(['SIM', 'S', 'YES', '1', 'ÓBITO', 'OBITO'])
    else:
        df["obito_flag"] = False
    
    return df

# --------------- Interface Principal ---------------
def main():
    st.title("🏢 Observatório de Acidentes de Trabalho")
    st.markdown("Dashboard completo para análise de dados de acidentes de trabalho (CAT)")
    
    # Inicializar estado da sessão
    if 'data_loaded' not in st.session_state:
        st.session_state.data_loaded = False
    if 'df_processed' not in st.session_state:
        st.session_state.df_processed = None

    # Sidebar - Configurações
    with st.sidebar:
        st.header("⚙️ Configurações")
        
        mode = st.radio("Fonte de dados:", ["📁 Pasta com CSVs", "📄 Arquivo único"], index=0)
        
        if mode == "📁 Pasta com CSVs":
            data_path = st.text_input("Caminho da pasta:", value="C:/Users/heros/Documents/Prs/BSI/Tecnologia-e-Sociedade-II/Trabalho_2025/CSVs")
        else:
            uploaded_file = st.file_uploader("Envie o arquivo CSV", type=["csv"])
            data_path = uploaded_file if uploaded_file else None
        
        with st.expander("🔧 Opções avançadas"):
            sep_label = st.selectbox("Delimitador", ["Automático", ";", ",", "\\t", "|"], index=0)
            sep_opt = None if sep_label == "Automático" else ("\t" if sep_label == "\\t" else sep_label)
            decimal_opt = st.selectbox("Decimal", [",", "."], index=0)
            skiprows = st.number_input("Pular linhas", min_value=0, value=0)
        
        col1, col2 = st.columns(2)
        with col1:
            load_btn = st.button("🚀 Carregar dados", type="primary", use_container_width=True)
        with col2:
            if st.session_state.data_loaded:
                reset_btn = st.button("🔄 Resetar", use_container_width=True)
                if reset_btn:
                    st.session_state.data_loaded = False
                    st.session_state.df_processed = None
                    st.rerun()
    
    # Carregar dados
    if load_btn and not st.session_state.data_loaded:
        if not data_path:
            st.error("❌ Selecione uma fonte de dados válida")
            st.stop()
        
        # Carrega mapeamento de municípios
        municipio_map = load_municipio_mapping()
        
        # Carrega dados
        try:
            with st.spinner("Carregando dados..."):
                if mode == "📁 Pasta com CSVs":
                    df_raw = load_all_csvs_from_folder(data_path, sep_opt=sep_opt, 
                                                        decimal_opt=decimal_opt, skiprows=skiprows)
                else:
                    df_raw, enc, sep = load_csv_simple(data_path, sep_opt=sep_opt,
                                                        decimal_opt=decimal_opt, skiprows=skiprows)
                    st.success(f"✅ Arquivo carregado | Encoding: {enc} | Sep: {repr(sep)}")
            
            if df_raw.empty:
                st.warning("⚠️ DataFrame vazio")
                st.stop()
            
            # Processa dados
            with st.spinner("Processando dados..."):
                df_processed = process_data(df_raw, municipio_map)
            
            st.session_state.df_processed = df_processed
            st.session_state.data_loaded = True
            st.success(f"✅ Dados processados: {len(df_processed):,} registros")
            st.rerun()
            
        except Exception as e:
            st.error(f"❌ Erro ao carregar dados: {e}")
            st.stop()
    
    # Se os dados não foram carregados, mostrar instruções
    if not st.session_state.data_loaded:
        st.info("👈 Configure a fonte de dados e clique em **Carregar dados**")
        return
    
    # Obter dados processados do estado da sessão
    df = st.session_state.df_processed
    
    # --------------- Filtros Dinâmicos ---------------
    st.header("🔍 Filtros Dinâmicos")
    
    # Container para filtros
    with st.container():
        f1, f2, f3, f4, f5, f6 = st.columns(6)
        
        # Filtro UF
        if "uf_sigla" in df.columns:
            ufs = sorted([u for u in df["uf_sigla"].dropna().unique() if u])
            uf_sel = f1.multiselect("UF", ufs, key="uf_filter")
        else:
            uf_sel = []
        
        # Filtro Região
        if "regiao" in df.columns:
            regioes = sorted([r for r in df["regiao"].dropna().unique() if r])
            reg_sel = f2.multiselect("Região", regioes, key="reg_filter")
        else:
            reg_sel = []
        
        # Filtro Mês
        if "mes" in df.columns:
            meses = sorted(df["mes"].dropna().unique())
            mes_sel = f3.selectbox("Mês", ["(todos)"] + list(meses), key="mes_filter")
        else:
            mes_sel = "(todos)"
        
        # Filtro Ano
        if "ano" in df.columns:
            anos = sorted(df["ano"].dropna().unique())
            ano_sel = f4.selectbox("Ano", ["(todos)"] + list(anos), key="ano_filter")
        else:
            ano_sel = "(todos)"
        
        # Filtro Tipo
        if "tipo_acidente" in df.columns:
            tipos = sorted(df["tipo_acidente"].dropna().astype(str).unique())
            tipo_sel = f5.multiselect("Tipo", tipos, key="tipo_filter")
        else:
            tipo_sel = []
        
        # Filtro Óbito
        obito_opt = f6.selectbox("Óbito", ["Todos", "Sim", "Não"], key="obito_filter")
        
        # Filtro adicional de município
        if "municipio_normalizado" in df.columns:
            municipios = sorted([
                m for m in df["municipio_normalizado"].dropna().unique() 
                if m not in ["Não Mapeado", "Não Informado", "Não Disponível", "nan", ""]
            ])
            
            if municipios:
                st.write(f"🏙️ **Municípios disponíveis:** {len(municipios)}")
                
                # Busca por município
                municipio_search = st.text_input("🔍 Buscar município:", 
                                                placeholder="Digite parte do nome...",
                                                key="municipio_search")
                
                if municipio_search:
                    municipios_filtrados = [m for m in municipios if municipio_search.upper() in m.upper()]
                else:
                    municipios_filtrados = municipios[:100]
                
                mun_sel = st.multiselect("Filtrar por Município", municipios_filtrados, key="municipio_filter")
            else:
                mun_sel = []
        else:
            mun_sel = []
    
    # Aplicar filtros
    df_f = df.copy()
    
    # Aplicar filtros sequencialmente
    if uf_sel:
        df_f = df_f[df_f["uf_sigla"].isin(uf_sel)]
    
    if reg_sel:
        df_f = df_f[df_f["regiao"].isin(reg_sel)]
    
    if mes_sel != "(todos)":
        df_f = df_f[df_f["mes"] == mes_sel]
    
    if ano_sel != "(todos)":
        df_f = df_f[df_f["ano"] == ano_sel]
    
    if tipo_sel:
        df_f = df_f[df_f["tipo_acidente"].astype(str).isin(tipo_sel)]
    
    if obito_opt == "Sim":
        df_f = df_f[df_f["obito_flag"] == True]
    elif obito_opt == "Não":
        df_f = df_f[df_f["obito_flag"] == False]
    
    if mun_sel:
        df_f = df_f[df_f["municipio_normalizado"].isin(mun_sel)]
    
    # Mostrar estatísticas dos filtros
    st.success(f"📊 **Dados filtrados:** {len(df_f):,} de {len(df):,} registros ({len(df_f)/len(df)*100:.1f}%)")
    
    # --------------- Abas / Dashboards ---------------
    tabs = st.tabs([
        "📊 Visão Geral", 
        "⏱ Série Temporal", 
        "🗺️ UF/Região",
        "🏙️ Municípios",
        "🏭 Setor/CNAE", 
        "🩹 Tipo de Lesão", 
        "⚙️ Origem/Causa",
        "📋 Dados Brutos"
    ])
    
    # Aba: Visão Geral
    with tabs[0]:
        st.subheader("📈 Visão Geral")
        
        k1, k2, k3, k4, k5 = st.columns(5)
        total = len(df_f)
        
        k1.metric("Total de Registros", f"{total:,}")
        
        if "obito_flag" in df_f.columns:
            total_obitos = df_f["obito_flag"].sum()
            k2.metric("Total de Óbitos", f"{total_obitos:,}")
            if total > 0:
                taxa = (total_obitos / total) * 100
                k3.metric("Taxa de Letalidade", f"{taxa:.2f}%")
        
        if "uf_sigla" in df_f.columns:
            k4.metric("UFs Cobertas", f"{df_f['uf_sigla'].nunique()}")
        
        if "municipio_normalizado" in df_f.columns:
            municipios_validos = [m for m in df_f["municipio_normalizado"].unique() 
                                if m not in ["Não Mapeado", "Não Informado", "Não Disponível", "nan", ""]]
            k5.metric("Municípios", f"{len(municipios_validos)}")
        
        st.markdown("---")
        
        cA, cB = st.columns([2, 1])
        
        with cA:
            if "mes" in df_f.columns:
                st.caption("📅 Registros por Mês")
                st.line_chart(df_f.groupby("mes").size().sort_index())
        
        with cB:
            top_n = st.slider("Top N rankings", 5, 30, 10, key="tab0_topn")
            if "uf_sigla" in df_f.columns:
                st.caption(f"🏆 Top {top_n} UFs")
                st.bar_chart(df_f["uf_sigla"].value_counts().head(top_n))
    
    # Aba: Série Temporal
    with tabs[1]:
        st.subheader("⏱ Série Temporal")
        
        if "mes" in df_f.columns:
            st.line_chart(df_f.groupby("mes").size().sort_index())
            
            dim = st.selectbox("Desagregar por:", 
                                ["(nenhuma)", "uf_sigla", "regiao", "setor", "lesao", "tipo_acidente"],
                                index=0, key="tab1_dim")
            
            if dim != "(nenhuma)" and dim in df_f.columns:
                top5 = df_f[dim].astype(str).value_counts().head(5).index.tolist()
                st.caption(f"Top 5 categorias ({dim}) ao longo do tempo")
                pivot = df_f[df_f[dim].astype(str).isin(top5)].groupby(["mes", dim]).size().unstack(fill_value=0).sort_index()
                st.line_chart(pivot)
        else:
            st.info("Coluna de mês não disponível")
    
    # Aba: UF/Região
    with tabs[2]:
        st.subheader("🗺️ Distribuição por UF e Região")
        
        colA, colB = st.columns(2)
        
        with colA:
            if "uf_sigla" in df_f.columns:
                st.caption("Por UF")
                st.bar_chart(df_f["uf_sigla"].value_counts())
        
        with colB:
            if "regiao" in df_f.columns:
                st.caption("Por Região")
                st.bar_chart(df_f["regiao"].value_counts())
        
        st.markdown("---")
        
        # Mapa de calor UF x Tipo
        if "uf_sigla" in df_f.columns and "tipo_acidente" in df_f.columns:
            st.subheader("🔥 Mapa de Calor: UF × Tipo de Acidente")
            heatmap = pd.pivot_table(df_f, index="uf_sigla", columns="tipo_acidente", 
                                    aggfunc="size", fill_value=0)
            if not heatmap.empty:
                st.dataframe(style_heatmap(heatmap, "YlOrRd"), use_container_width=True)
                
        # --------------- Mapa do Paraná por Município ---------------
        st.markdown("---")
        st.subheader("🗺️ Mapa de Calor do Paraná por Município")

        # Verificar se temos dados do Paraná e municípios
        if "uf_sigla" in df_f.columns and "municipio_normalizado" in df_f.columns:
            # Filtrar apenas dados do Paraná
            df_pr = df_f[df_f["uf_sigla"] == "PR"].copy()
            
            if len(df_pr) > 0:
                # Carregar coordenadas dos municípios do Paraná
                @st.cache_data
                def load_pr_municipios_coords():
                    """Coordenadas aproximadas dos municípios do Paraná"""
                    # Coordenadas centrais aproximadas dos principais municípios do PR
                    municipios_pr_coords = {
                        "Curitiba": (-25.4284, -49.2733),
                        "Londrina": (-23.3105, -51.1628),
                        "Maringá": (-23.4205, -51.9333),
                        "Ponta Grossa": (-25.0913, -50.1661),
                        "Cascavel": (-24.9553, -53.4553),
                        "São José dos Pinhais": (-25.5349, -49.2056),
                        "Foz do Iguaçu": (-25.5478, -54.5881),
                        "Colombo": (-25.2922, -49.2264),
                        "Guarapuava": (-25.3907, -51.4628),
                        "Paranaguá": (-25.5149, -48.5225),
                        "Araucária": (-25.5853, -49.4056),
                        "Toledo": (-24.7245, -53.7411),
                        "Apucarana": (-23.5505, -51.4614),
                        "Pinhais": (-25.4489, -49.1925),
                        "Campo Largo": (-25.4596, -49.5253),
                        "Almirante Tamandaré": (-25.3189, -49.3036),
                        "Umuarama": (-23.7661, -53.3206),
                        "Piraquara": (-25.4422, -49.0625),
                        "Cambé": (-23.2775, -51.2786),
                        "Francisco Beltrão": (-26.0811, -53.0550),
                        "Campo Mourão": (-24.0458, -52.3786),
                        "Arapongas": (-23.4194, -51.4244),
                        "Paranavaí": (-23.0817, -52.4619),
                        "Telêmaco Borba": (-24.3242, -50.6347),
                        "Cianorte": (-23.6633, -52.6050),
                        "Pato Branco": (-26.2292, -52.6714),
                        "Jacarezinho": (-23.1592, -49.9719),
                        "Assis Chateaubriand": (-24.4167, -53.5214),
                        "Irati": (-25.4672, -50.6511),
                        "Ivaiporã": (-24.2478, -51.6844),
                        "Palmas": (-26.4839, -51.9889),
                        "Lapa": (-25.7672, -49.7178),
                        "Dois Vizinhos": (-25.7458, -53.0569),
                        "Rio Negro": (-26.1050, -49.7972),
                        "Marechal Cândido Rondon": (-24.5569, -54.0572),
                        "Medianeira": (-25.2950, -54.0939),
                        "Jandaia do Sul": (-23.6028, -51.6431),
                        "Bandeirantes": (-23.1078, -50.3678),
                        "Quedas do Iguaçu": (-25.4500, -52.9083),
                        "União da Vitória": (-26.2300, -51.0861),
                        "Campina Grande do Sul": (-25.3053, -49.0550),
                        "Prudentópolis": (-25.2119, -50.9778),
                        "Mandirituba": (-25.7778, -49.3261),
                        "Goioerê": (-24.1853, -53.0269),
                        "Santo Antônio da Platina": (-23.2950, -50.0772),
                        "Rolândia": (-23.3100, -51.3658),
                        "Ibiporã": (-23.2692, -51.0481),
                        "Sengés": (-24.1128, -49.4619),
                        "Cornélio Procópio": (-23.1811, -50.6469)
                    }
                    return municipios_pr_coords
                
                # Obter coordenadas
                municipios_coords = load_pr_municipios_coords()
                
                # Contar acidentes por município
                acidentes_por_municipio = df_pr["municipio_normalizado"].value_counts().reset_index()
                acidentes_por_municipio.columns = ["municipio", "total_acidentes"]
                
                # Adicionar coordenadas
                acidentes_por_municipio["lat"] = acidentes_por_municipio["municipio"].map(
                    lambda x: municipios_coords.get(x, [0, 0])[0]
                )
                acidentes_por_municipio["lon"] = acidentes_por_municipio["municipio"].map(
                    lambda x: municipios_coords.get(x, [0, 0])[1]
                )
                
                # Filtrar apenas municípios com coordenadas conhecidas
                acidentes_por_municipio = acidentes_por_municipio[
                    (acidentes_por_municipio["lat"] != 0) & (acidentes_por_municipio["lon"] != 0)
                ]
                
                if len(acidentes_por_municipio) > 0:
                    # Normalizar o tamanho dos pontos
                    max_acidentes = acidentes_por_municipio["total_acidentes"].max()
                    acidentes_por_municipio["radius"] = (
                        acidentes_por_municipio["total_acidentes"] / max_acidentes * 50000
                    ).clip(lower=1000)
                    
                    # Criar tooltip
                    acidentes_por_municipio["tooltip"] = (
                        acidentes_por_municipio["municipio"] + ": " + 
                        acidentes_por_municipio["total_acidentes"].astype(str) + " acidentes"
                    )
                    
                    # Configurar a view do mapa
                    view_state = pdk.ViewState(
                        latitude=-24.5,
                        longitude=-51.5,
                        zoom=6.5,
                        pitch=0
                    )
                    
                    # Camada de heatmap
                    heatmap_layer = pdk.Layer(
                        "HeatmapLayer",
                        data=acidentes_por_municipio,
                        get_position=["lon", "lat"],
                        get_weight="total_acidentes",
                        radius_pixels=30,
                        intensity=1,
                        threshold=0.1,
                    )
                    
                    # Camada de scatter plot
                    scatter_layer = pdk.Layer(
                        "ScatterplotLayer",
                        data=acidentes_por_municipio,
                        get_position=["lon", "lat"],
                        get_fill_color=[255, 0, 0, 160],
                        get_radius="radius",
                        pickable=True,
                        auto_highlight=True,
                    )
                    
                    # Tooltip
                    tooltip = {
                        "html": "<b>{tooltip}</b>",
                        "style": {
                            "backgroundColor": "steelblue",
                            "color": "white"
                        }
                    }
                    
                    # Renderizar mapa
                    r = pdk.Deck(
                        layers=[heatmap_layer, scatter_layer],
                        initial_view_state=view_state,
                        tooltip=tooltip,
                        map_style="light"
                    )
                    
                    st.pydeck_chart(r)
                    
                    # Mostrar tabela com os dados
                    with st.expander("📊 Ver dados detalhados por município"):
                        st.dataframe(
                            acidentes_por_municipio[["municipio", "total_acidentes"]]
                            .sort_values("total_acidentes", ascending=False)
                            .reset_index(drop=True),
                            use_container_width=True
                        )
                else:
                    st.warning("⚠️ Não foram encontradas coordenadas para os municípios do Paraná nos dados")
            else:
                st.info("ℹ️ Nenhum dado do Paraná encontrado nos filtros atuais")
        else:
            st.info("ℹ️ Dados de UF ou município não disponíveis para gerar o mapa")
            
            # Aba: Municípios
            with tabs[3]:
                st.subheader("🏙️ Análise por Municípios")
                
                if "municipio_normalizado" in df_f.columns:
                    # Remove valores especiais
                    df_mun = df_f[
                        ~df_f["municipio_normalizado"].isin(["Não Mapeado", "Não Informado", "Não Disponível", "nan", ""])
                    ]
                    
                    if len(df_mun) > 0:
                        top_n = st.slider("Top N municípios", 10, 50, 20, key="mun_top")
                        
                        st.caption(f"Top {top_n} Municípios com mais acidentes")
                        st.bar_chart(df_mun["municipio_normalizado"].value_counts().head(top_n))
                        
                        st.markdown("---")
                        
                        # Cruzamento Município x UF
                        if "uf_sigla" in df_mun.columns:
                            st.subheader("Cruzamento: Município × UF")
                            pivot_mun_uf = pd.pivot_table(df_mun, index="municipio_normalizado", 
                                                        columns="uf_sigla", aggfunc="size", fill_value=0)
                            st.dataframe(style_heatmap(pivot_mun_uf.head(30), "Blues"), use_container_width=True)
                    else:
                        st.warning("⚠️ Nenhum município válido encontrado nos dados filtrados")
                else:
                    st.info("ℹ️ Dados de município não disponíveis")
    
    # Aba: Setor/CNAE
    with tabs[4]:
        st.subheader("🏭 Distribuição por Setor/CNAE")
        
        if "setor" in df_f.columns:
            top_n = st.slider("Top N setores", 10, 50, 20, key="setor_top")
            st.bar_chart(df_f["setor"].astype(str).value_counts().head(top_n))
            
            st.markdown("---")
            
            if "uf_sigla" in df_f.columns:
                st.subheader("Cruzamento: Setor × UF")
                pivot = pd.pivot_table(df_f, index="setor", columns="uf_sigla", 
                                    aggfunc="size", fill_value=0)
                st.dataframe(style_heatmap(pivot.head(30), "Blues"), use_container_width=True)
    
    # Aba: Tipo de Lesão
    with tabs[5]:
        st.subheader("🩹 Distribuição por Tipo de Lesão")
        
        if "lesao" in df_f.columns:
            top_n = st.slider("Top N lesões", 10, 50, 20, key="lesao_top")
            st.bar_chart(df_f["lesao"].astype(str).value_counts().head(top_n))
            
            cruzar = st.selectbox("Cruzar com:", 
                                ["(nenhuma)", "uf_sigla", "setor", "regiao", "tipo_acidente"],
                                index=0, key="lesao_cruz")
            
            if cruzar != "(nenhuma)" and cruzar in df_f.columns:
                pivot = pd.pivot_table(df_f, index="lesao", columns=cruzar, 
                                        aggfunc="size", fill_value=0)
                st.dataframe(style_heatmap(pivot.head(30), "Oranges"), use_container_width=True)
    
    # Aba: Origem/Causa
    with tabs[6]:
        st.subheader("⚙️ Distribuição por Origem/Causa")
        
        if "origem" in df_f.columns:
            top_n = st.slider("Top N origens", 10, 50, 20, key="origem_top")
            st.bar_chart(df_f["origem"].astype(str).value_counts().head(top_n))
            
            st.markdown("---")
            
            if "uf_sigla" in df_f.columns:
                st.subheader("Cruzamento: Origem × UF")
                pivot = pd.pivot_table(df_f, index="origem", columns="uf_sigla", 
                                        aggfunc="size", fill_value=0)
                st.dataframe(style_heatmap(pivot.head(30), "Purples"), use_container_width=True)
    
    # Aba: Dados Brutos
    with tabs[7]:
        st.subheader("📋 Dados Brutos (filtrados)")
        st.write(f"Mostrando {len(df_f):,} registros")
        st.dataframe(df_f, use_container_width=True)
        
        st.download_button(
            "⬇️ Baixar CSV filtrado",
            data=df_f.to_csv(index=False).encode("utf-8-sig"),
            file_name="dados_filtrados.csv",
            mime="text/csv"
        )

if __name__ == "__main__":
    main()