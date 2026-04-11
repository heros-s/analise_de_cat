# Análise de CAT — Documentação

## O Projeto

Script Python + Dashboard Streamlit para carregar, processar e analisar dados públicos de acidentes de trabalho (CAT) de forma dinâmica.

---

## Funcionalidades Principais

### Carregamento de Dados

- Pasta com múltiplos CSVs ou arquivo único
- Detecção automática de encoding (latin1, utf-8, cp1252) e delimitador
- Tratamento de erros com fallbacks configuráveis
- Exibição de metadados dos arquivos carregados

### Processamento

- Normalização de colunas (remoção de acentos, espaçamento)
- Conversão e validação de tipos
- Enriquecimento geográfico:
  - Derivação de siglas UF a partir de nomes
  - Mapeamento de regiões (Norte, Nordeste, Centro-Oeste, Sudeste, Sul)
  - Normalização de nomes de municípios via arquivo externo (`municipios.txt`)
- Extração de período (ano/mês) a partir de datas
- Flagging de óbitos

### Filtros Dinâmicos

- UF, Região, Período (mês/ano)
- Tipo de acidente, Status de óbito
- Busca por município (com autocomplete em 100 resultados)
- Feedback em tempo real: quantidade de registros filtrados

### Dashboards (8 abas)

| Aba | Conteúdo |
|-----|----------|
| Visão Geral | KPIs (total, óbitos, taxa de letalidade), UFs cobertas, municípios, série temporal |
| Série Temporal | Evolução mensal com desagregação por categoria (UF, setor, etc.) |
| UF/Região | Distribuição geográfica + heatmap UF × Tipo de Acidente |
| Municípios | Top municípios, cruzamento Município × UF, mapa de calor do Paraná com pydeck |
| Setor/CNAE | Ranking de setores, cruzamento Setor × UF |
| Tipo de Lesão | Lesões mais comuns com cruzamentos customizáveis |
| Origem/Causa | Agentes causadores, cruzamento Origem × UF |
| Dados Brutos | Tabela completa filtrada com download em CSV |

### Mapa Interativo (Paraná)

- Visualização com HeatmapLayer + ScatterplotLayer (pydeck)
- Raio proporcional ao número de acidentes
- Tooltip com nome do município e total
- Zoom automático na região

---

## Estrutura de Arquivos

```
Projeto/
├── Script/
│   ├── 1 - Dashboard.bat          # Launcher Windows
│   └── app_refatorada_d.py        # App principal Streamlit
├── municipios.txt                  # Mapeamento código→nome
└── CSVs/
    └── *.csv                       # Dados de entrada
```

---

## Configuração

### Dependências

```
streamlit
pandas
numpy
pydeck
```

### Uso

1. Coloque os CSVs em pasta ou selecione arquivo único
2. Execute via `Dashboard.bat` ou `streamlit run app_refatorada_d.py`
3. Configure encoding/delimitador se necessário (avançado)
4. Clique "Carregar dados"

---

## Mapeamentos Internos

### Renomeação de Colunas

| Original | Alias |
|----------|-------|
| data_acidente | data |
| uf_munic_acidente / uf_munic_empregador | uf_* |
| cnae2_0_empregador_1 | setor |
| natureza_da_lesao | lesao |
| agente_causador_acidente | origem |
| tipo_do_acidente | tipo_acidente |
| indica_obito_acidente | obito |

### UF por Região

- **Norte:** AC, AP, AM, PA, RO, RR, TO
- **Nordeste:** AL, BA, CE, MA, PB, PE, PI, RN, SE
- **Centro-Oeste:** DF, GO, MT, MS
- **Sudeste:** ES, MG, RJ, SP
- **Sul:** PR, RS, SC

---

## Aspectos Técnicos

| Recurso | Descrição |
|---------|-----------|
| Caching | `@st.cache_data` em funções de carregamento |
| Session State | Controle de fluxo sem reloads desnecessários |
| Unicode | Normalização NFKD; suporte a encodings brasileiros |
| CSV Sniffing | Detecta delimitador via `csv.Sniffer` |
| Bad Lines | `on_bad_lines='skip'` para CSVs malformados |
| Geoespacial | Pydeck com camadas customizáveis |

---

## KPIs Exibidos

- **Total de Registros:** quantidade filtrada
- **Total de Óbitos:** contagem de flags verdadeiros
- **Taxa de Letalidade:** (Óbitos / Total) × 100
- **UFs Cobertas:** contagem de siglas únicas
- **Municípios:** contagem de nomes válidos (exclui valores especiais)

---

## Robustez

- Múltiplas tentativas de parsing (encoding × delimitador)
- Fallback para extração simples de nome de município se mapeamento falhar
- Validação de valores (NaN, string vazia)
- Avisos contextuais (arquivo não encontrado, colunas faltantes)
- Reset de estado com botão dedicado
