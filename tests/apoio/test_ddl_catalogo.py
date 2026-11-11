"""Testes do oraculo estatico do DDL (``apoio.ddl_catalogo``).

Os valores esperados vem do proprio ``referencias/ddl/dw_smdhc_v5.1.0.sql``: as contagens da
secao 14 sao lidas do texto da validacao final e os demais itens foram conferidos no DDL.
"""

import re
from collections import Counter
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apoio.ddl_catalogo import (
    CAMINHO_DDL,
    CONTAGENS_ESPERADAS,
    FUNCAO_CONTEXTO_FATO,
    Catalogo,
    Coluna,
    LinhaInsert,
    PadraoRegex,
    RestricaoCheck,
    Tabela,
    _compacto,
    _instrucoes,
    _normalizar,
    _valor_literal,
    analisar_ddl,
    carregar_catalogo,
    contagens,
)

# ---------------------------------------------------------------------------
# Fixtures e leitura independente do texto do DDL
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ddl() -> str:
    return CAMINHO_DDL.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def secao14(ddl: str) -> str:
    marcador = "-- 14. VALIDACAO FINAL"
    assert ddl.count(marcador) == 1
    return ddl[ddl.index(marcador) :]


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _limite_secao14(secao: str, variavel: str) -> int:
    achado = re.search(rf"IF {variavel} <> (\d+) THEN", secao)
    assert achado is not None, variavel
    return int(achado.group(1))


# ---------------------------------------------------------------------------
# Contagens da secao 14
# ---------------------------------------------------------------------------


def test_secao14_contem_somente_as_contagens_conhecidas(secao14: str) -> None:
    """Toda condicao ``IF ... <> N`` da secao 14 e coberta por um teste abaixo."""
    variaveis = re.findall(r"IF (\w+) <> ", secao14)
    assert variaveis == ["v_origens", "v_endpoints", "v_datas", "v_ghosts", "v_views_api"]


def test_origens_dado_secao14(catalogo: Catalogo, secao14: str) -> None:
    assert _limite_secao14(secao14, "v_origens") == 3
    assert len(catalogo.origens) == 3


def test_endpoints_secao14(catalogo: Catalogo, secao14: str) -> None:
    assert _limite_secao14(secao14, "v_endpoints") == 33
    assert len(catalogo.endpoints) == 33


def test_views_api_secao14(catalogo: Catalogo, secao14: str) -> None:
    assert _limite_secao14(secao14, "v_views_api") == 24
    assert len(catalogo.views_api) == 24


def test_ghost_members_secao14(catalogo: Catalogo, secao14: str) -> None:
    assert _limite_secao14(secao14, "v_ghosts") == 31
    assert len(catalogo.dimensoes_nao_informado) == 31


def test_dimensoes_com_membro_menos_um_sao_as_da_secao14(catalogo: Catalogo, secao14: str) -> None:
    """A lista de tabelas somadas em v_ghosts e a deduzida dos INSERTs de membro -1."""
    consultadas = re.findall(
        r"SELECT COUNT\(\*\) FROM dw_smdhc\.(\w+) WHERE (\w+) = -1", secao14, re.IGNORECASE
    )
    assert len(consultadas) == 31
    assert tuple(tabela for tabela, _ in consultadas) == catalogo.dimensoes_nao_informado
    for tabela, chave in consultadas:
        assert catalogo.tabela(tabela).chave_primaria == (chave,)


def test_d_tempo_secao14(ddl: str, secao14: str) -> None:
    """D_TEMPO: a carga cobre exatamente o intervalo usado na contagem esperada."""
    esperado = re.search(
        r"v_datas_esperadas INT := DATE '(\d{4}-\d\d-\d\d)' - DATE '(\d{4}-\d\d-\d\d)'", secao14
    )
    assert esperado is not None
    fim_exclusivo = date.fromisoformat(esperado.group(1))
    inicio = date.fromisoformat(esperado.group(2))

    carga = re.search(
        r"SELECT dw_smdhc\.popular_d_tempo\(DATE '(\d{4}-\d\d-\d\d)', DATE '(\d{4}-\d\d-\d\d)'\)",
        ddl,
    )
    assert carga is not None
    assert (date.fromisoformat(carga.group(1)), date.fromisoformat(carga.group(2))) == (
        inicio,
        date(fim_exclusivo.year - 1, 12, 31),
    )
    assert (fim_exclusivo - inicio).days == 35794  # 2003-01-01 .. 2100-12-31 inclusive


def test_total_de_tabelas_dw_smdhc(catalogo: Catalogo, ddl: str) -> None:
    nomes = re.findall(r"^CREATE TABLE dw_smdhc\.(\w+)", ddl, re.MULTILINE)
    assert len(nomes) == 57
    assert [t.nome for t in catalogo.tabelas] == nomes
    assert {t.schema for t in catalogo.tabelas} == {"dw_smdhc"}
    assert len({t.nome for t in catalogo.tabelas}) == 57


def test_total_de_triggers_de_fato(catalogo: Catalogo, ddl: str) -> None:
    chamadas = re.findall(r"EXECUTE FUNCTION dw_smdhc\.validar_contexto_fato\(", ddl)
    assert len(chamadas) == 14
    assert len(catalogo.triggers_fato) == 14


def test_views_api_sao_as_declaradas_no_ddl(catalogo: Catalogo, ddl: str) -> None:
    nomes = re.findall(r"^CREATE VIEW api_smdhc\.(\w+)", ddl, re.MULTILINE)
    assert [v.nome for v in catalogo.views_api] == nomes
    assert {v.schema for v in catalogo.views_api} == {"api_smdhc"}


def test_contagens_esperadas_e_obtidas(catalogo: Catalogo) -> None:
    assert CONTAGENS_ESPERADAS == {
        "tabelas": 57,
        "views_api": 24,
        "origens": 3,
        "endpoints": 33,
        "dimensoes_nao_informado": 31,
        "triggers_fato": 14,
    }
    assert contagens(catalogo) == CONTAGENS_ESPERADAS


def test_todos_os_triggers_do_ddl_foram_lidos(catalogo: Catalogo, ddl: str) -> None:
    assert len(re.findall(r"^CREATE TRIGGER ", ddl, re.MULTILINE)) == len(catalogo.triggers) == 44


# ---------------------------------------------------------------------------
# Seeds: d_origem_dado e cfg_endpoint
# ---------------------------------------------------------------------------


def test_linhas_de_d_origem_dado(catalogo: Catalogo) -> None:
    assert [o.como_dict() for o in catalogo.origens] == [
        {"cod_origem_dado": "SOF_API", "desc_origem_dado": "SOF API versao 4"},
        {
            "cod_origem_dado": "PAINEL",
            "desc_origem_dado": "Painel ou planilha/CSV de execucao e gestao orcamentaria SOF",
        },
        {
            "cod_origem_dado": "CADASTRO",
            "desc_origem_dado": "Cadastro administrativo interno da SMDHC",
        },
    ]


def _endpoint(catalogo: Catalogo, codigo: str) -> LinhaInsert:
    achados = [e for e in catalogo.endpoints if e["cod_endpoint"] == codigo]
    assert len(achados) == 1
    return achados[0]


def test_endpoints_codigos_unicos_e_origens_validas(catalogo: Catalogo) -> None:
    codigos = [e["cod_endpoint"] for e in catalogo.endpoints]
    assert len(set(codigos)) == 33
    assert codigos[:7] == [
        "PAINEL_EXECUCAO",
        "PAINEL_DOTACOES",
        "PAINEL_RESERVAS",
        "PAINEL_EMPENHOS",
        "PAINEL_LIQUIDACOES",
        "PAINEL_CONTRATOS",
        "CADASTRO_CONTRATOS",
    ]
    assert codigos[-1] == "compromissosPagar"
    origens = {o["cod_origem_dado"] for o in catalogo.origens}
    por_origem = {origem: 0 for origem in origens}
    for endpoint in catalogo.endpoints:
        origem = endpoint["cod_origem_dado"]
        assert isinstance(origem, str)
        por_origem[origem] += 1
    assert por_origem == {"SOF_API": 26, "PAINEL": 6, "CADASTRO": 1}


def test_endpoint_painel_execucao(catalogo: Catalogo) -> None:
    assert _endpoint(catalogo, "PAINEL_EXECUCAO").como_dict() == {
        "cod_endpoint": "PAINEL_EXECUCAO",
        "cod_origem_dado": "PAINEL",
        "base_url": None,
        "caminho": None,
        "nome_lista_retorno": None,
        "nome_lista_alternativo": None,
        "parametros_obrigatorios": '["anoReferencia"]',
        "parametros_ao_menos_um": "[]",
        "paginado": False,
    }


def test_endpoint_compromissos_pagar(catalogo: Catalogo) -> None:
    assert _endpoint(catalogo, "compromissosPagar").como_dict() == {
        "cod_endpoint": "compromissosPagar",
        "cod_origem_dado": "SOF_API",
        "base_url": "https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4",
        "caminho": "compromissosPagar",
        "nome_lista_retorno": "lstCompromisso",
        "nome_lista_alternativo": None,
        "parametros_obrigatorios": '["anoEmpenho"]',
        "parametros_ao_menos_um": "[]",
        "paginado": True,
    }


def test_endpoint_cartoes_de_despesas_exige_ao_menos_um_parametro(catalogo: Catalogo) -> None:
    linha = _endpoint(catalogo, "cartoesDeDespesas")
    assert linha["parametros_obrigatorios"] == "[]"
    assert linha["parametros_ao_menos_um"] == '["cpfPortador","nmPortador","numCartao"]'
    assert linha["nome_lista_retorno"] == "lstCartoes"


# ---------------------------------------------------------------------------
# Colunas
# ---------------------------------------------------------------------------


def _col(catalogo: Catalogo, tabela: str, coluna: str) -> Coluna:
    return catalogo.tabela(tabela).coluna(coluna)


def test_coluna_identity_always(catalogo: Catalogo) -> None:
    col = _col(catalogo, "etl_requisicao", "id_requisicao")
    assert (col.tipo, col.geracao, col.identidade, col.armazenada) == (
        "BIGINT",
        "ALWAYS",
        True,
        False,
    )
    assert col.chave_primaria and col.nao_nulo
    assert catalogo.tabela("etl_requisicao").chave_primaria == ("id_requisicao",)


def test_coluna_identity_by_default(catalogo: Catalogo) -> None:
    empresa = _col(catalogo, "d_empresa", "sk_empresa")
    assert (empresa.tipo, empresa.geracao, empresa.identidade) == ("INT", "BY DEFAULT", True)
    dotacao = _col(catalogo, "d_dotacao", "sk_dotacao")
    assert (dotacao.tipo, dotacao.geracao, dotacao.identidade) == ("BIGINT", "BY DEFAULT", True)
    assert not dotacao.armazenada and dotacao.expressao_geracao is None


def test_coluna_generated_stored_com_expressao(catalogo: Catalogo) -> None:
    col = _col(catalogo, "etl_requisicao", "fingerprint_parametros")
    assert col.tipo == "CHAR(128)"
    assert (col.geracao, col.armazenada, col.identidade) == ("ALWAYS", True, False)
    assert col.expressao_geracao == "dw_smdhc.gerar_fingerprint_jsonb(parametros)"
    assert not col.nao_nulo
    stg = _col(catalogo, "stg_raw_json", "fingerprint_payload")
    assert (stg.tipo, stg.geracao, stg.armazenada) == ("CHAR(128)", "ALWAYS", True)
    assert stg.expressao_geracao == "dw_smdhc.gerar_fingerprint_jsonb(payload)"


def test_colunas_geradas_de_d_tempo(catalogo: Catalogo) -> None:
    tempo = catalogo.tabela("d_tempo")
    assert tempo.chave_primaria == ("data",)
    assert tempo.nomes_colunas == (
        "data",
        "sk_tempo",
        "ano",
        "mes",
        "dia",
        "nome_mes",
        "trimestre",
        "semestre",
    )
    data = tempo.coluna("data")
    assert (data.tipo, data.nao_nulo, data.geracao) == ("DATE", True, None)

    sk = tempo.coluna("sk_tempo")
    assert (sk.tipo, sk.geracao, sk.armazenada, sk.unica) == ("INT", "ALWAYS", True, True)
    assert sk.expressao_geracao == (
        "EXTRACT(YEAR FROM data)::INT * 10000 + EXTRACT(MONTH FROM data)::INT * 100 "
        "+ EXTRACT(DAY FROM data)::INT"
    )
    assert tempo.coluna("ano").expressao_geracao == "EXTRACT(YEAR FROM data)::SMALLINT"
    assert tempo.coluna("trimestre").expressao_geracao == "EXTRACT(QUARTER FROM data)::SMALLINT"
    assert tempo.coluna("nome_mes").tipo == "VARCHAR(20)"
    assert tempo.coluna("semestre").expressao_geracao == (
        "CASE WHEN EXTRACT(MONTH FROM data)::INT <= 6 THEN 1 ELSE 2 END"
    )
    nome_mes = tempo.coluna("nome_mes").expressao_geracao
    assert nome_mes is not None
    assert "WHEN 3 THEN 'Marco'" in nome_mes
    assert nome_mes.endswith("ELSE 'Dezembro' END")


def test_colunas_stored_do_ddl_sao_exatamente_as_esperadas(catalogo: Catalogo) -> None:
    armazenadas = {(t.nome, c.nome) for t in catalogo.tabelas for c in t.colunas if c.armazenada}
    assert armazenadas == {
        ("etl_requisicao", "fingerprint_parametros"),
        ("stg_raw_json", "fingerprint_payload"),
        ("d_tempo", "sk_tempo"),
        ("d_tempo", "ano"),
        ("d_tempo", "mes"),
        ("d_tempo", "dia"),
        ("d_tempo", "nome_mes"),
        ("d_tempo", "trimestre"),
        ("d_tempo", "semestre"),
    }


def test_identities_coincidem_com_o_texto_do_ddl(catalogo: Catalogo, ddl: str) -> None:
    colunas = [c for t in catalogo.tabelas for c in t.colunas]
    sempre = len(re.findall(r"GENERATED ALWAYS AS IDENTITY", ddl))
    por_padrao = len(re.findall(r"GENERATED BY DEFAULT AS IDENTITY", ddl))
    assert sempre == sum(c.identidade and c.geracao == "ALWAYS" for c in colunas)
    assert por_padrao == sum(c.identidade and c.geracao == "BY DEFAULT" for c in colunas)
    assert (sempre, por_padrao) == (23, 31)
    for coluna in colunas:
        assert coluna.identidade == (
            coluna.geracao is not None and coluna.expressao_geracao is None
        )
        assert coluna.armazenada == (coluna.expressao_geracao is not None)


def test_colunas_com_default_e_not_null(catalogo: Catalogo) -> None:
    carga = catalogo.tabela("controle_carga")
    assert (carga.coluna("status").tipo, carga.coluna("status").padrao) == (
        "VARCHAR(20)",
        "'EM_ANDAMENTO'",
    )
    assert carga.coluna("status").nao_nulo
    assert carga.coluna("tipo_carga").padrao == "'SNAPSHOT'"
    assert carga.coluna("parametros").padrao == "'{}'::JSONB"
    assert carga.coluna("qtd_requisicoes").padrao == "0"
    assert carga.coluna("iniciado_em").padrao == "CURRENT_TIMESTAMP"
    assert carga.coluna("iniciado_em").tipo == "TIMESTAMPTZ"
    assert not carga.coluna("finalizado_em").nao_nulo
    assert carga.coluna("finalizado_em").padrao is None
    assert not carga.coluna("mensagem_erro").nao_nulo

    requisicao = catalogo.tabela("etl_requisicao")
    assert requisicao.coluna("metodo").padrao == "'GET'"
    assert requisicao.coluna("finalidade").padrao == "'DIAGNOSTICO'"
    assert requisicao.coluna("num_pagina").padrao == "1"
    assert requisicao.coluna("hash_parametros").tipo == "dw_smdhc.hash_sha512"
    assert requisicao.coluna("hash_parametros").nao_nulo
    assert requisicao.coluna("http_status").tipo == "SMALLINT"
    assert not requisicao.coluna("http_status").nao_nulo
    assert requisicao.coluna("url_sem_credencial").tipo == "TEXT"


def test_default_numerico_negativo_e_boolean(catalogo: Catalogo) -> None:
    assert _col(catalogo, "d_orgao", "sk_empresa").padrao == "-1"
    assert _col(catalogo, "d_orgao", "sk_empresa").nao_nulo
    ativo = _col(catalogo, "d_origem_dado", "ativo")
    assert (ativo.tipo, ativo.padrao, ativo.nao_nulo) == ("BOOLEAN", "TRUE", True)


def test_unique_inline_em_coluna(catalogo: Catalogo) -> None:
    carga = catalogo.tabela("controle_carga")
    assert carga.coluna("codigo_execucao").unica
    assert not carga.coluna("status").unica
    assert ("codigo_execucao",) in [u.colunas for u in carga.uniques]


# ---------------------------------------------------------------------------
# UNIQUE
# ---------------------------------------------------------------------------


def test_unique_nulls_not_distinct_de_d_fonte_recurso(catalogo: Catalogo, ddl: str) -> None:
    fonte = catalogo.tabela("d_fonte_recurso")
    assert [(u.nome, u.nulls_not_distinct) for u in fonte.uniques] == [
        ("uq_fonte_recurso", True),
        ("uq_fonte_sk_ano", False),  # ALTER TABLE ... ADD CONSTRAINT
    ]
    assert fonte.uniques[0].colunas == (
        "ano_exercicio",
        "cod_fonte_recurso",
        "cod_exercicio_fonte",
        "cod_referencia",
        "cod_destinacao_recurso",
        "cod_vinculacao_recurso",
        "cod_vinculacao_pmsp",
        "cod_reduzido_fonte",
    )
    # Unica restricao UNIQUE ... NULLS NOT DISTINCT do DDL (o outro NULLS NOT DISTINCT e indice).
    assert len(re.findall(r"UNIQUE\s+NULLS\s+NOT\s+DISTINCT", ddl)) == 1
    com_nulls = [u for t in catalogo.tabelas for u in t.uniques if u.nulls_not_distinct]
    assert [u.nome for u in com_nulls] == ["uq_fonte_recurso"]


def test_unique_comuns_tem_nulls_distinct(catalogo: Catalogo) -> None:
    requisicao = catalogo.tabela("etl_requisicao")
    por_nome = {u.nome: u for u in requisicao.uniques}
    assert por_nome["uq_requisicao_carga"].colunas == ("id_requisicao", "id_carga")
    assert por_nome["uq_requisicao_pagina"].colunas == (
        "id_carga",
        "cod_endpoint",
        "fingerprint_parametros",
        "num_pagina",
    )
    assert not any(u.nulls_not_distinct for u in requisicao.uniques)
    assert {u.nome: u.colunas for u in catalogo.tabela("d_empresa").uniques} == {
        "uq_empresa": ("ano_exercicio", "cod_empresa"),
        "uq_empresa_sk_ano": ("sk_empresa", "ano_exercicio"),
    }


def test_unique_adicionados_por_alter_table(catalogo: Catalogo, ddl: str) -> None:
    """Um ALTER TABLE com varios ``ADD CONSTRAINT`` registra todos eles."""
    assert {u.nome: u.colunas for u in catalogo.tabela("d_orgao").uniques} == {
        "uq_orgao": ("ano_exercicio", "sk_empresa", "cod_orgao"),
        "uq_orgao_sk_ano": ("sk_orgao", "ano_exercicio"),
        "uq_orgao_sk_empresa_ano": ("sk_orgao", "sk_empresa", "ano_exercicio"),
    }
    adicionadas = re.findall(r"ADD CONSTRAINT (\w+) UNIQUE \(", ddl)
    registradas = {u.nome for t in catalogo.tabelas for u in t.uniques}
    assert adicionadas
    assert set(adicionadas) <= registradas


# ---------------------------------------------------------------------------
# CHECK ... IN (...)
# ---------------------------------------------------------------------------


def _listas_in(
    catalogo: Catalogo, tabela: str, restricao: str
) -> list[tuple[str, tuple[object, ...], bool]]:
    checks = [c for c in catalogo.tabela(tabela).checks if c.nome == restricao]
    assert len(checks) == 1
    return [(i.expressao, i.valores, i.negada) for i in checks[0].listas_in]


@pytest.mark.parametrize(
    ("tabela", "restricao", "esperado"),
    [
        (
            "controle_carga",
            "chk_carga_status",
            [("status", ("EM_ANDAMENTO", "SUCESSO", "PARCIAL", "ERRO", "CANCELADO"), False)],
        ),
        (
            "controle_carga",
            "chk_carga_tipo",
            [("tipo_carga", ("SNAPSHOT", "INCREMENTAL"), False)],
        ),
        ("etl_requisicao", "chk_requisicao_metodo", [("metodo", ("GET", "FILE"), False)]),
        (
            "etl_requisicao",
            "chk_requisicao_finalidade",
            [("finalidade", ("PUBLICACAO", "RECONCILIACAO", "DIAGNOSTICO"), False)],
        ),
        (
            "etl_requisicao",
            "chk_requisicao_status",
            [
                (
                    "status_sof",
                    ("PENDENTE", "OK", "SEM_REGISTROS", "ERRO_HTTP", "ERRO_SOF"),
                    False,
                )
            ],
        ),
        (
            "etl_requisicao",
            "chk_requisicao_status_http",
            [("status_sof", ("OK", "SEM_REGISTROS"), True)],
        ),
        (
            "stg_raw_json",
            "chk_stg_payload_tipo",
            [("jsonb_typeof(payload)", ("object", "array"), False)],
        ),
        (
            "erro_registro_carga",
            "chk_erro_status",
            [("status_correcao", ("PENDENTE", "IGNORADO", "CORRIGIDO", "REPROCESSADO"), False)],
        ),
        (
            "erro_registro_carga",
            "chk_erro_correcao_data",
            [
                ("status_correcao", ("CORRIGIDO", "REPROCESSADO"), False),
                ("status_correcao", ("PENDENTE", "IGNORADO"), False),
            ],
        ),
        (
            "d_credor",
            "chk_credor_tipo",
            [("txt_tipo_natureza", ("F", "J", "E", "C"), False)],
        ),
        (
            "d_credor",
            "chk_credor_tipo_documento",
            [
                ("txt_tipo_natureza", ("J", "C"), False),
                ("length(num_cpf_cnpj)", (11, 14), False),
            ],
        ),
        (
            "f_dotacao_sof_snapshot",
            "chk_fds_origem",
            [("cod_origem_dado", ("PAINEL", "SOF_API"), False)],
        ),
        (
            "f_empenho_snapshot_mensal",
            "chk_fem_origem",
            [("cod_origem_dado", ("SOF_API", "PAINEL"), False)],
        ),
        (
            "f_contrato_evento",
            "chk_fce_tipo",
            [
                (
                    "tipo_evento",
                    ("EVENTO_SOF", "ADITAMENTO", "REAJUSTE", "ANULACAO", "HISTORICO", "OUTRO"),
                    False,
                )
            ],
        ),
    ],
)
def test_listas_check_in(
    catalogo: Catalogo,
    tabela: str,
    restricao: str,
    esperado: list[tuple[str, tuple[object, ...], bool]],
) -> None:
    assert _listas_in(catalogo, tabela, restricao) == esperado


def test_checks_sem_in_nao_geram_listas(catalogo: Catalogo) -> None:
    checks = {c.nome: c for c in catalogo.tabela("etl_requisicao").checks}
    assert checks["chk_requisicao_pagina"].listas_in == ()
    assert checks["chk_requisicao_pagina"].expressao == "num_pagina > 0"
    assert checks["chk_requisicao_ano"].listas_in == ()


def test_total_de_listas_in_extraidas(catalogo: Catalogo) -> None:
    total = sum(len(c.listas_in) for t in catalogo.tabelas for c in t.checks)
    assert total == 18


# ---------------------------------------------------------------------------
# CHECK ... ~ '<regex>' e dominios
# ---------------------------------------------------------------------------

PADROES_REGEX_ESPERADOS = [
    ("d_empresa", "chk_empresa_codigo", "cod_empresa", "^[0-9]{1,2}$"),
    ("d_orgao", "chk_orgao_codigo", "cod_orgao", "^[0-9]{1,2}$"),
    ("d_unidade", "chk_unidade_codigo", "cod_unidade", "^[0-9]{1,2}$"),
    ("d_funcao", "chk_funcao_codigo", "cod_funcao", "^[0-9]{1,2}$"),
    ("d_subfuncao", "chk_subfuncao_codigo", "cod_subfuncao", "^[0-9]{1,3}$"),
    ("d_programa", "chk_programa_codigo", "cod_programa", "^[0-9]{1,4}$"),
    ("d_projeto_atividade", "chk_projeto_codigo", "cod_projeto_atividade", "^[0-9]{1,4}$"),
    ("d_categoria_despesa", "chk_categoria_codigo", "cod_categoria", "^[0-9]{1,2}$"),
    ("d_grupo_despesa", "chk_grupo_codigo", "cod_grupo", "^[0-9]{1,2}$"),
    ("d_modalidade", "chk_modalidade_codigo", "cod_modalidade", "^[0-9]{1,2}$"),
    ("d_elemento", "chk_elemento_codigo", "cod_elemento", "^[0-9]{1,2}$"),
    ("d_subelemento", "chk_subelemento_codigo", "cod_subelemento", "^[0-9]{1,4}$"),
    ("d_item_despesa", "chk_item_codigo", "cod_item_despesa", "^[0-9]+$"),
    ("d_natureza_despesa", "chk_nat_codigo_sof", "cod_cta_desp_sof", "^[0-9]{6,8}$"),
    ("d_fonte_recurso", "chk_fonte_codigo", "cod_fonte_recurso", r"^[0-9]+(\.[0-9]+)*$"),
    ("d_credor", "chk_credor_documento", "num_cpf_cnpj", "^([0-9]{11}|[0-9]{14})$"),
    ("d_cartao_despesa", "chk_cartao_ultimos4", "ultimos_quatro_cartao", "^[0-9xX*]{4}$"),
    ("d_cartao_despesa", "chk_cartao_cnpj_estab", "cnpj_estabelecimento", "^[0-9]{14}$"),
    ("f_movimento_cartao", "chk_fmc_cnpj", "cnpj_estabelecimento", "^[0-9]{14}$"),
]


def test_padroes_regex_dos_checks(catalogo: Catalogo) -> None:
    padroes = [(t, c, p) for t in catalogo.tabelas for c in t.checks for p in c.padroes_regex]
    assert [(t.nome, c.nome, p.expressao, p.padrao) for t, c, p in padroes] == (
        PADROES_REGEX_ESPERADOS
    )
    assert not any(p.negada or p.ignora_caixa for _, _, p in padroes)


def test_padroes_regex_coincidem_com_o_texto_do_ddl(catalogo: Catalogo, ddl: str) -> None:
    """Todo ``<coluna> ~ '<padrao>'`` do texto vem de um CHECK de tabela ou de dominio."""
    no_texto = Counter(re.findall(r"(\w+) ~ '([^']*)'", ddl))
    padroes = [p for t in catalogo.tabelas for c in t.checks for p in c.padroes_regex]
    padroes += [p for d in catalogo.dominios for p in d.padroes_regex]
    assert Counter((p.expressao, p.padrao) for p in padroes) == no_texto
    assert sum(no_texto.values()) == 20


def test_padrao_regex_por_coluna(catalogo: Catalogo) -> None:
    fonte = catalogo.tabela("d_fonte_recurso")
    assert fonte.padrao_regex("cod_fonte_recurso") == r"^[0-9]+(\.[0-9]+)*$"
    assert fonte.coluna("cod_fonte_recurso").tipo == "VARCHAR(30)"
    natureza = catalogo.tabela("d_natureza_despesa")
    assert natureza.padrao_regex("cod_cta_desp_sof") == "^[0-9]{6,8}$"
    assert catalogo.tabela("d_item_despesa").padrao_regex("cod_item_despesa") == "^[0-9]+$"
    assert catalogo.tabela("d_subelemento").padrao_regex("cod_subelemento") == "^[0-9]{1,4}$"
    assert catalogo.tabela("d_empresa").padrao_regex("nom_empresa") is None
    with pytest.raises(KeyError):
        catalogo.tabela("d_empresa").padrao_regex("inexistente")


def test_checks_sem_regex_nao_geram_padroes(catalogo: Catalogo) -> None:
    checks = {c.nome: c for c in catalogo.tabela("d_empresa").checks}
    assert checks["chk_empresa_ano"].padroes_regex == ()
    assert checks["chk_empresa_codigo"].listas_in == ()


def test_padrao_regex_ambiguo_falha() -> None:
    coluna = Coluna("x", "TEXT", False, None, None, False, False, None, False, False)
    checks = tuple(
        RestricaoCheck(
            "t", f"chk_{k}", f"x ~ '{padrao}'", (), (PadraoRegex("x", padrao, False, False),)
        )
        for k, padrao in enumerate(["^a$", "^b$"])
    )
    tabela = Tabela("dw_smdhc", "t", (coluna,), (), (), checks)
    with pytest.raises(ValueError, match="mais de um padrao"):
        tabela.padrao_regex("x")


def test_dominios(catalogo: Catalogo, ddl: str) -> None:
    nomes = re.findall(r"^CREATE DOMAIN dw_smdhc\.(\w+)", ddl, re.MULTILINE)
    assert [d.nome for d in catalogo.dominios] == nomes == ["hash_sha512", "valor_monetario"]

    hash_sha512 = catalogo.dominio("hash_sha512")
    assert (hash_sha512.schema, hash_sha512.tipo) == ("dw_smdhc", "VARCHAR(128)")
    assert hash_sha512.padroes_regex == (PadraoRegex("VALUE", "^[0-9a-f]{128}$", False, False),)
    assert hash_sha512.listas_in == ()

    valor = catalogo.dominio("valor_monetario")
    assert valor.tipo == "NUMERIC(18,2)"
    assert valor.checks == ("VALUE IS NULL OR VALUE::TEXT NOT IN ('NaN', 'Infinity', '-Infinity')",)
    assert [(i.expressao, i.valores, i.negada) for i in valor.listas_in] == [
        ("VALUE::TEXT", ("NaN", "Infinity", "-Infinity"), True)
    ]
    assert valor.padroes_regex == ()
    with pytest.raises(KeyError):
        catalogo.dominio("inexistente")


# ---------------------------------------------------------------------------
# Views de api_smdhc
# ---------------------------------------------------------------------------

COLUNAS_VW_EMPENHO_MENSAL = (
    "sk_fato_empenho",
    "cod_origem_dado",
    "nk_empenho",
    "ano_empenho",
    "cod_empenho",
    "cod_idt_empenho_sof",
    "cod_tipo_empenho_sof",
    "cod_tipo_documento",
    "cod_modalidade_licitacao_sof",
    "desc_modalidade_licitacao",
    "data_emissao",
    "num_reserva",
    "ano_referencia",
    "mes_referencia",
    "data_competencia",
    "cod_orgao",
    "sigla_orgao",
    "desc_orgao",
    "cod_unidade",
    "desc_unidade",
    "cod_orgao_executor",
    "sigla_orgao_executor",
    "desc_orgao_executor",
    "cod_unidade_executora",
    "desc_unidade_executora",
    "cod_funcao",
    "desc_funcao",
    "cod_subfuncao",
    "desc_subfuncao",
    "cod_programa",
    "desc_programa",
    "cod_projeto_atividade",
    "desc_projeto_atividade",
    "cod_cta_desp_sof",
    "desc_natureza",
    "cod_categoria",
    "desc_categoria",
    "cod_grupo",
    "desc_grupo",
    "cod_modalidade",
    "desc_modalidade",
    "cod_elemento",
    "desc_elemento",
    "cod_subelemento",
    "desc_subelemento",
    "cod_item_despesa",
    "desc_item_despesa",
    "cod_fonte_recurso",
    "desc_fonte_recurso",
    "cod_vinculacao_pmsp",
    "cod_fonte_recurso_exec",
    "desc_fonte_recurso_exec",
    "cod_emenda",
    "desc_emenda",
    "nome_parlamentar",
    "is_emenda_parlamentar",
    "cod_coordenacao",
    "desc_coordenacao",
    "cod_politica",
    "desc_politica",
    "cod_dotacao_formatado",
    "dotacao_formatada_resumida",
    "dotacao_origem",
    "dotacao_resumida",
    "nk_dotacao_origem",
    "cod_processo",
    "processo_sof",
    "num_contrato",
    "ano_contrato",
    "objeto",
    "situacao",
    "fonte_relatorio",
    "eixo_tematico",
    "cnpj_credor",
    "credor_exibicao",
    "val_total_empenhado",
    "val_anulado_empenho",
    "val_empenhado_liquido",
    "val_liquidado",
    "val_liquidado_restos",
    "val_pago_exercicio",
    "val_pago_restos",
    "val_a_liquidar",
    "val_a_pagar",
)


def test_vw_empenho_mensal_colunas_exatas(catalogo: Catalogo) -> None:
    assert catalogo.view("vw_empenho_mensal").colunas == COLUNAS_VW_EMPENHO_MENSAL
    assert len(COLUNAS_VW_EMPENHO_MENSAL) == 84


def test_vw_empenho_atual_resolve_m_estrela(catalogo: Catalogo) -> None:
    """``SELECT m.*`` sobre vw_empenho_mensal herda as 84 colunas, na mesma ordem."""
    assert catalogo.view("vw_empenho_atual").colunas == COLUNAS_VW_EMPENHO_MENSAL


def test_vw_catalogo_programatico_union_all(catalogo: Catalogo, ddl: str) -> None:
    """As colunas de um UNION ALL sao as do primeiro SELECT; a CTE-less UNION tem 4 ramos."""
    assert catalogo.view("vw_catalogo_programatico").colunas == (
        "tipo_classificador",
        "ano_exercicio",
        "codigo",
        "descricao",
        "tipo_pa",
    )
    inicio = ddl.index("CREATE VIEW api_smdhc.vw_catalogo_programatico")
    fim = ddl.index("CREATE VIEW api_smdhc.vw_catalogo_natureza_despesa")
    definicao = ddl[inicio:fim]
    assert definicao.count("UNION ALL") == 3
    assert re.findall(r"'(\w+)'::VARCHAR\(30\)", definicao) == [
        "FUNCAO",
        "SUBFUNCAO",
        "PROGRAMA",
        "PROJETO_ATIVIDADE",
    ]


def test_views_com_aliases_e_agregacoes(catalogo: Catalogo) -> None:
    assert catalogo.view("vw_catalogo_orgao_unidade").colunas == (
        "ano_exercicio",
        "cod_empresa",
        "nom_empresa",
        "cod_orgao",
        "sigla_orgao",
        "desc_orgao",
        "cod_unidade",
        "desc_unidade",
    )
    assert catalogo.view("vw_execucao_orgao").colunas == (
        "ano_execucao",
        "mes_referencia",
        "data_competencia",
        "sigla_orgao",
        "desc_orgao",
        "vl_orcado_inicial",
        "vl_orcado_atualizado",
        "vl_congelado_liquido",
        "vl_disponivel",
        "vl_reservado_liquido",
        "vl_empenhado_liquido",
        "vl_liquidado",
        "vl_pago_exercicio",
        "vl_saldo_dotacao",
    )


def test_todas_as_views_tem_colunas_sem_duplicatas(catalogo: Catalogo) -> None:
    for view in catalogo.views_api:
        assert view.colunas, view.nome
        assert len(set(view.colunas)) == len(view.colunas), view.nome


# ---------------------------------------------------------------------------
# Triggers de fatos e validar_origem_requisicao()
# ---------------------------------------------------------------------------

TRIGGERS_FATO_ESPERADOS = [
    ("trg_fds_contexto", "f_dotacao_sof_snapshot", ("PAINEL_DOTACOES",)),
    ("trg_fres_contexto", "f_reserva_snapshot", ("PAINEL_RESERVAS",)),
    ("trg_fso_contexto", "f_despesa_sof_snapshot", ("despesas",)),
    ("trg_fdc_contexto", "f_despesa_credor_sof_snapshot", ("despesasCredor",)),
    ("trg_fem_contexto", "f_empenho_snapshot_mensal", ("empenhos", "PAINEL_EMPENHOS")),
    ("trg_liq_contexto", "f_liquidacao", ("liquidacoes", "PAINEL_LIQUIDACOES")),
    ("trg_fcps_contexto", "f_compromisso_pagar_snapshot", ("compromissosPagar",)),
    (
        "trg_fcs_contexto",
        "f_contrato_snapshot",
        ("contratos", "PAINEL_CONTRATOS", "CADASTRO_CONTRATOS"),
    ),
    ("trg_fcm_contexto", "f_contrato_mensal", ("PAINEL_CONTRATOS", "CADASTRO_CONTRATOS")),
    (
        "trg_fce_contexto",
        "f_contrato_evento",
        ("contratos", "PAINEL_CONTRATOS", "CADASTRO_CONTRATOS"),
    ),
    ("trg_fcia_contexto", "f_contrato_indice_anual", ("PAINEL_CONTRATOS", "CADASTRO_CONTRATOS")),
    ("trg_fmr_contexto", "f_movimento_receita_snapshot", ("movimentosReceita",)),
    ("trg_fmc_contexto", "f_movimento_cartao", ("movimentoCartoesDeDespesa",)),
    ("trg_fep_contexto", "f_execucao_painel_snapshot", ("PAINEL_EXECUCAO",)),
]


def test_argumentos_dos_triggers_de_fato(catalogo: Catalogo) -> None:
    obtidos = [(t.nome, t.tabela, t.argumentos) for t in catalogo.triggers_fato]
    assert obtidos == TRIGGERS_FATO_ESPERADOS
    assert {t.funcao for t in catalogo.triggers_fato} == {FUNCAO_CONTEXTO_FATO}


def test_triggers_de_fato_apontam_para_tabelas_e_endpoints_existentes(catalogo: Catalogo) -> None:
    tabelas = {t.nome for t in catalogo.tabelas}
    endpoints = {e["cod_endpoint"] for e in catalogo.endpoints}
    for trigger in catalogo.triggers_fato:
        assert trigger.tabela in tabelas
        assert trigger.argumentos
        assert set(trigger.argumentos) <= endpoints
    assert len({t.tabela for t in catalogo.triggers_fato}) == 14


def test_triggers_sem_argumentos_nao_sao_de_fato(catalogo: Catalogo) -> None:
    outros = [t for t in catalogo.triggers if t.funcao != FUNCAO_CONTEXTO_FATO]
    assert len(outros) == 30
    assert any(t.nome == "trg_fdc_hash_filtros" and t.argumentos == () for t in outros)


V_CHAVE_ANO_ESPERADA = {
    "anoReferencia": [
        "PAINEL_EXECUCAO",
        "PAINEL_DOTACOES",
        "PAINEL_RESERVAS",
        "PAINEL_EMPENHOS",
        "PAINEL_LIQUIDACOES",
        "PAINEL_CONTRATOS",
        "CADASTRO_CONTRATOS",
    ],
    "anoDotacao": ["despesas"],
    "anoEmpenho": ["empenhos", "liquidacoes", "compromissosPagar"],
    "anoContrato": ["contratos"],
    "anoExercicio": [
        "despesasCredor",
        "movimentosReceita",
        "modalidades",
        "contasReceita",
        "funcoes",
        "elementos",
        "grupos",
        "categorias",
        "credoresDeContrato",
        "subElementos",
        "programas",
        "fonteRecursos",
        "projetosAtividades",
        "empresas",
        "subFuncoes",
        "orgaos",
        "itensDespesa",
        "unidades",
    ],
}

V_CHAVE_MES_ESPERADA = {
    "mesReferencia": ["PAINEL_DOTACOES", "PAINEL_RESERVAS", "PAINEL_EMPENHOS"],
    "mesDotacao": ["despesas"],
    "mesEmpenho": ["empenhos", "despesasCredor"],
    "mesAteMovimento": ["movimentosReceita"],
}


def _invertido(mapa: dict[str, list[str]]) -> dict[str, str | None]:
    return {endpoint: chave for chave, endpoints in mapa.items() for endpoint in endpoints}


def test_mapeamento_v_chave_ano(catalogo: Catalogo) -> None:
    assert catalogo.chave_ano is not None
    assert catalogo.chave_ano.variavel == "v_chave_ano"
    assert catalogo.chave_ano.padrao is None
    assert catalogo.chave_ano.por_endpoint() == _invertido(V_CHAVE_ANO_ESPERADA)
    assert [e for e, _ in catalogo.chave_ano.pares] == [
        e for endpoints in V_CHAVE_ANO_ESPERADA.values() for e in endpoints
    ]


def test_mapeamento_v_chave_mes(catalogo: Catalogo) -> None:
    assert catalogo.chave_mes is not None
    assert catalogo.chave_mes.variavel == "v_chave_mes"
    assert catalogo.chave_mes.padrao is None
    assert catalogo.chave_mes.por_endpoint() == _invertido(V_CHAVE_MES_ESPERADA)


def test_mapeamentos_usam_endpoints_do_catalogo_e_ramo_else_nulo(catalogo: Catalogo) -> None:
    assert catalogo.chave_ano is not None
    assert catalogo.chave_mes is not None
    codigos = {e["cod_endpoint"] for e in catalogo.endpoints}
    assert set(catalogo.chave_ano.por_endpoint()) <= codigos
    assert set(catalogo.chave_mes.por_endpoint()) <= codigos
    assert set(catalogo.chave_mes.por_endpoint()) <= set(catalogo.chave_ano.por_endpoint())
    # Endpoints fora dos CASEs caem no ELSE NULL.
    assert catalogo.chave_ano.chave_para("credores") is None
    assert catalogo.chave_ano.chave_para("cartoesDeDespesas") is None
    assert catalogo.chave_mes.chave_para("contratos") is None
    assert catalogo.chave_mes.chave_para("despesas") == "mesDotacao"
    assert len(catalogo.chave_ano.pares) == 30
    assert len(catalogo.chave_mes.pares) == 7


# ---------------------------------------------------------------------------
# Tokenizador: ';' dentro de string, '' escapado, $$ e comentario nao dividem
# ---------------------------------------------------------------------------


def _split(sql: str) -> list[str]:
    return [_compacto(i.t) for i in _instrucoes(_normalizar(sql))]


def test_tokenizador_divide_instrucoes_simples() -> None:
    assert _split("SELECT 1; SELECT 2;\nSELECT 3") == ["SELECT 1", "SELECT 2", "SELECT 3"]


def test_tokenizador_ignora_ponto_e_virgula_em_string() -> None:
    assert _split("INSERT INTO t VALUES ('a;b'); SELECT 2;") == [
        "INSERT INTO t VALUES ('a;b')",
        "SELECT 2",
    ]


def test_tokenizador_ignora_aspas_escapadas() -> None:
    sql = "SELECT 'it''s; still one string'; SELECT 'x'''';y'; SELECT 3"
    assert _split(sql) == [
        "SELECT 'it''s; still one string'",
        "SELECT 'x'''';y'",
        "SELECT 3",
    ]


def test_tokenizador_ignora_ponto_e_virgula_em_bloco_dolar() -> None:
    sql = "CREATE FUNCTION f() RETURNS int AS $$ BEGIN x := 1; RETURN x; END; $$; SELECT 2"
    assert _split(sql) == [
        "CREATE FUNCTION f() RETURNS int AS $$ BEGIN x := 1; RETURN x; END; $$",
        "SELECT 2",
    ]


def test_tokenizador_bloco_dolar_com_tag_e_aspas_dentro() -> None:
    sql = "DO $fn$ BEGIN RAISE NOTICE 'a;b'; PERFORM $$;$$; END; $fn$; SELECT 2"
    assert _split(sql) == [
        "DO $fn$ BEGIN RAISE NOTICE 'a;b'; PERFORM $$;$$; END; $fn$",
        "SELECT 2",
    ]


def test_tokenizador_ignora_ponto_e_virgula_em_comentarios() -> None:
    sql = "SELECT 1 -- fim; nao e fim\n; /* a; b\n; c */ SELECT 2; -- ; ultimo\n"
    assert _split(sql) == ["SELECT 1", "SELECT 2"]


def test_tokenizador_comentario_nao_esconde_aspas_nem_dolar() -> None:
    sql = "-- it's $$ aqui\nSELECT 1; /* ' */ SELECT 2"
    assert _split(sql) == ["SELECT 1", "SELECT 2"]


def test_tokenizador_aspas_dentro_de_string_nao_iniciam_comentario() -> None:
    assert _split("SELECT '--; /*'; SELECT 2") == ["SELECT '--; /*'", "SELECT 2"]


@pytest.mark.parametrize(
    "sql",
    ["SELECT 'aberta", "SELECT $$ aberto", "SELECT 1 /* aberto"],
)
def test_tokenizador_rejeita_construcoes_nao_terminadas(sql: str) -> None:
    with pytest.raises(ValueError, match="nao terminad"):
        _normalizar(sql)


@given(texto=st.text(max_size=40))
def test_tokenizador_string_arbitraria_nunca_divide_instrucao(texto: str) -> None:
    """Qualquer conteudo de string literal (``'`` escapado como ``''``) fica em uma instrucao."""
    literal = texto.replace("'", "''")
    instrucoes = _split(f"SELECT '{literal}'; SELECT 2")
    assert len(instrucoes) == 2
    assert instrucoes[1] == "SELECT 2"
    assert _valor_literal(_normalizar(f"'{literal}'")) == texto


def test_valor_literal() -> None:
    def valor(sql: str) -> object:
        return _valor_literal(_normalizar(sql))

    assert valor("'a''b'") == "a'b"
    assert valor("-1") == -1
    assert valor("1.50") == Decimal("1.50")
    assert valor("NULL") is None
    assert valor("TRUE") is True
    assert valor("FALSE") is False
    assert valor("'{}'::JSONB") == "{}"
    assert valor("'x'::VARCHAR(30)") == "x"


# ---------------------------------------------------------------------------
# analisar_ddl com SQL sintetico (independe do DDL real)
# ---------------------------------------------------------------------------

DDL_SINTETICO = """
CREATE DOMAIN dw_smdhc.cod_curto AS VARCHAR(4)
    CHECK (VALUE ~ '^[0-9;]{1,4}$');
CREATE TABLE dw_smdhc.d_origem_dado (
    cod_origem_dado VARCHAR(20) PRIMARY KEY,
    desc_origem_dado VARCHAR(120) NOT NULL
);
INSERT INTO dw_smdhc.d_origem_dado (cod_origem_dado, desc_origem_dado) VALUES
    ('A', 'com; ponto e virgula'),
    ('B', 'com '' aspas; escapada');
CREATE TABLE dw_smdhc.t (
    id INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    a INT NOT NULL DEFAULT -1,
    b VARCHAR(5) UNIQUE,  -- comentario; com ponto e virgula
    c INT GENERATED ALWAYS AS (a * 2) STORED,
    CONSTRAINT uq_t UNIQUE NULLS NOT DISTINCT (a, b),
    CONSTRAINT chk_t CHECK (b IN ('x', 'y;z') AND a NOT IN (1, 2)),
    CONSTRAINT chk_t_regex CHECK (b IS NULL OR b ~ '^it''s;$' OR lower(b) !~* '^[a-z]+$')
);
INSERT INTO dw_smdhc.t (id, a, b) VALUES (-1, -1, 'Nao Informado');
CREATE VIEW dw_smdhc.v_base AS SELECT t.a, t.b AS bb, t.c FROM dw_smdhc.t AS t;
CREATE VIEW api_smdhc.v_estrela AS
SELECT m.* FROM dw_smdhc.v_base AS m JOIN dw_smdhc.t AS x ON x.a = m.a;
CREATE VIEW api_smdhc.v_cte AS
WITH u AS (SELECT a, MAX(c) AS mc FROM dw_smdhc.t GROUP BY a)
SELECT 'X'::VARCHAR(3) AS tipo, u.a, u.mc FROM u
UNION ALL
SELECT 'Y', t.a, t.c FROM dw_smdhc.t AS t;
CREATE OR REPLACE FUNCTION dw_smdhc.validar_origem_requisicao() RETURNS TRIGGER
    LANGUAGE plpgsql AS $$
BEGIN
    v_chave_ano := CASE
        WHEN NEW.cod_endpoint IN ('e1', 'e2') THEN 'anoX'
        WHEN NEW.cod_endpoint = 'e3' THEN 'anoY'
        ELSE NULL
    END;
    v_chave_mes := CASE WHEN NEW.cod_endpoint = 'e1' THEN 'mesX' ELSE NULL END;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_t_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.t FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('e1', 'e2');
"""


@pytest.fixture(scope="module")
def sintetico() -> Catalogo:
    return analisar_ddl(DDL_SINTETICO)


def test_sintetico_tabelas_e_seeds(sintetico: Catalogo) -> None:
    assert [t.nome for t in sintetico.tabelas] == ["d_origem_dado", "t"]
    assert [o["desc_origem_dado"] for o in sintetico.origens] == [
        "com; ponto e virgula",
        "com ' aspas; escapada",
    ]
    assert sintetico.dimensoes_nao_informado == ("t",)


def test_sintetico_colunas_unique_e_check(sintetico: Catalogo) -> None:
    tabela = sintetico.tabela("t")
    assert tabela.chave_primaria == ("id",)
    col_a = tabela.coluna("a")
    assert (col_a.tipo, col_a.nao_nulo, col_a.padrao) == ("INT", True, "-1")
    assert tabela.coluna("id").geracao == "BY DEFAULT"
    col_c = tabela.coluna("c")
    assert (col_c.geracao, col_c.armazenada, col_c.expressao_geracao) == ("ALWAYS", True, "a * 2")
    assert tabela.coluna("b").unica
    por_nome = {u.nome: u for u in tabela.uniques}
    assert por_nome["uq_t"].colunas == ("a", "b")
    assert por_nome["uq_t"].nulls_not_distinct
    assert not por_nome["t_b_key"].nulls_not_distinct
    check = tabela.checks[0]
    assert [(i.expressao, i.valores, i.negada) for i in check.listas_in] == [
        ("b", ("x", "y;z"), False),
        ("a", (1, 2), True),
    ]


def test_sintetico_padroes_regex_e_dominio(sintetico: Catalogo) -> None:
    tabela = sintetico.tabela("t")
    por_nome = {c.nome: c.padroes_regex for c in tabela.checks}
    assert por_nome["chk_t"] == ()
    assert por_nome["chk_t_regex"] == (
        PadraoRegex("b", "^it's;$", negada=False, ignora_caixa=False),
        PadraoRegex("lower(b)", "^[a-z]+$", negada=True, ignora_caixa=True),
    )
    assert tabela.padrao_regex("b") == "^it's;$"
    assert tabela.padrao_regex("a") is None

    dominio = sintetico.dominio("cod_curto")
    assert (dominio.schema, dominio.tipo, dominio.listas_in) == ("dw_smdhc", "VARCHAR(4)", ())
    assert dominio.padroes_regex == (PadraoRegex("VALUE", "^[0-9;]{1,4}$", False, False),)


def test_sintetico_views_estrela_cte_e_union(sintetico: Catalogo) -> None:
    assert sintetico.view("v_estrela").colunas == ("a", "bb", "c")
    assert sintetico.view("v_cte").colunas == ("tipo", "a", "mc")
    assert [v.nome for v in sintetico.views_api] == ["v_estrela", "v_cte"]


def test_sintetico_triggers_e_mapeamentos(sintetico: Catalogo) -> None:
    assert [(t.nome, t.tabela, t.argumentos) for t in sintetico.triggers_fato] == [
        ("trg_t_contexto", "t", ("e1", "e2"))
    ]
    assert sintetico.chave_ano is not None
    assert sintetico.chave_ano.pares == (("e1", "anoX"), ("e2", "anoX"), ("e3", "anoY"))
    assert sintetico.chave_mes is not None
    assert sintetico.chave_mes.por_endpoint() == {"e1": "mesX"}


def test_ddl_sem_funcao_validar_origem_requisicao_falha() -> None:
    with pytest.raises(ValueError, match="validar_origem_requisicao"):
        analisar_ddl("CREATE TABLE dw_smdhc.t (a INT);")


# ---------------------------------------------------------------------------
# Chaves estrangeiras
# ---------------------------------------------------------------------------


def test_chaves_estrangeiras_simples_e_compostas_de_f_dotacao_sof_snapshot(
    catalogo: Catalogo,
) -> None:
    por_nome = {fk.nome: fk for fk in catalogo.tabela("f_dotacao_sof_snapshot").chaves_estrangeiras}
    simples = por_nome["fk_fds_dotacao"]
    assert (simples.colunas, simples.tabela_referenciada, simples.colunas_referenciadas) == (
        ("sk_dotacao",),
        "d_dotacao",
        ("sk_dotacao",),
    )
    composta = por_nome["fk_fds_dotacao_ano"]
    assert composta.colunas == ("sk_dotacao", "ano_exercicio")
    assert composta.colunas_referenciadas == ("sk_dotacao", "ano_exercicio")
    assert por_nome["fk_fds_competencia"].colunas_referenciadas == ("data",)


def test_toda_references_do_ddl_virou_chave_estrangeira(catalogo: Catalogo, ddl: str) -> None:
    """Conta ``REFERENCES`` em ``CREATE``/``ALTER TABLE dw_smdhc`` (ignora os ``GRANT``)."""
    esperado = sum(
        len(re.findall(r"\bREFERENCES\b", instrucao.m, re.IGNORECASE))
        for instrucao in _instrucoes(_normalizar(ddl))
        if re.match(r"(?:CREATE|ALTER)\s+TABLE\s+dw_smdhc\.", instrucao.m, re.IGNORECASE)
    )
    assert esperado > 0
    assert sum(len(t.chaves_estrangeiras) for t in catalogo.tabelas) == esperado


def test_sintetico_chaves_estrangeiras_inline_nomeadas_sem_nome_e_por_alter_table() -> None:
    catalogo = analisar_ddl(
        DDL_SINTETICO
        + """
CREATE TABLE dw_smdhc.pai (id INT PRIMARY KEY, ano INT NOT NULL, UNIQUE (id, ano));
CREATE TABLE dw_smdhc.filho (
    id INT PRIMARY KEY,
    pai_id INT NOT NULL REFERENCES dw_smdhc.pai (id),
    ano INT NOT NULL,
    outro INT,
    CONSTRAINT fk_filho_pai_ano FOREIGN KEY (pai_id, ano)
        REFERENCES dw_smdhc.pai (id, ano) ON DELETE CASCADE,
    FOREIGN KEY (outro) REFERENCES dw_smdhc.pai (id)
);
ALTER TABLE dw_smdhc.filho
    ADD CONSTRAINT fk_extra FOREIGN KEY (outro, ano) REFERENCES dw_smdhc.pai (id, ano);
"""
    )
    obtido = {
        fk.nome: (fk.colunas, fk.tabela_referenciada, fk.colunas_referenciadas)
        for fk in catalogo.tabela("filho").chaves_estrangeiras
    }
    assert obtido == {
        "filho_pai_id_fkey": (("pai_id",), "pai", ("id",)),
        "fk_filho_pai_ano": (("pai_id", "ano"), "pai", ("id", "ano")),
        "filho_outro_fkey": (("outro",), "pai", ("id",)),
        "fk_extra": (("outro", "ano"), "pai", ("id", "ano")),
    }
    assert catalogo.tabela("pai").chaves_estrangeiras == ()
