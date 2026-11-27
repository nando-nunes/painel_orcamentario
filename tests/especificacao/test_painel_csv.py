"""Especificação de ``extractors.painel_csv``: leitura, endpoint e data de extração."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import MetodoRequisicao, StatusSof
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.errors import ErroCarga, ErroConfiguracao, ErroIntegridadeInterna
from smdhc_etl.extractors.painel_csv import (
    LeitorArquivoPainel,
    data_extracao,
    inferir_endpoint,
    ler_csv_painel,
)

_BOM = "\ufeff"


def _escrever(caminho: Path, texto: str, *, encoding: str = "utf-8") -> Path:
    caminho.write_bytes(texto.encode(encoding))
    return caminho


@pytest.fixture
def arquivo_dotacoes(tmp_path: Path) -> Path:
    """Cria um CSV mínimo do PAINEL com mtime conhecido, sem depender da máquina local."""
    caminho = _escrever(
        tmp_path / "gestao-orcamentaria-dotacoes (5).csv",
        f"{_BOM}COD_IDT_DOTA;TXT_ORG_EMP\r\n123;Secretaria\r\n",
    )
    instante = datetime(2026, 5, 8, 15, 30, tzinfo=UTC)
    os.utime(caminho, (instante.timestamp(), instante.timestamp()))
    return caminho


def _pedido(endpoint: Endpoint, arquivo: Path) -> PedidoExtracao:
    return PedidoExtracao(
        endpoint=endpoint,
        parametros={"anoReferencia": "2026", "mesReferencia": "5"},
        arquivo=arquivo,
    )


def test_extrair_arquivo_produz_uma_pagina_file(arquivo_dotacoes: Path) -> None:
    cfg = Configuracao(_env_file=None, painel_diretorio=arquivo_dotacoes.parent)
    pedido = _pedido(Endpoint.PAINEL_DOTACOES, arquivo_dotacoes)
    paginas = list(LeitorArquivoPainel(cfg).extrair(pedido))

    assert len(paginas) == 1
    assert paginas[0].pedido == pedido
    assert paginas[0].num_pagina == 1
    assert paginas[0].metodo is MetodoRequisicao.FILE
    assert paginas[0].status_sof is StatusSof.OK
    assert paginas[0].payload == [{"COD_IDT_DOTA": 123, "TXT_ORG_EMP": "Secretaria"}]
    assert paginas[0].registros == [{"COD_IDT_DOTA": 123, "TXT_ORG_EMP": "Secretaria"}]


def test_inferir_endpoint_aceita_hifens_e_sufixo_de_copia_do_navegador() -> None:
    assert (
        inferir_endpoint(Path("gestao-orcamentaria-dotacoes (5).csv")) is Endpoint.PAINEL_DOTACOES
    )
    assert (
        inferir_endpoint(Path("gestao_orcamentaria_dotacoes (6).csv")) is Endpoint.PAINEL_DOTACOES
    )


def test_data_extracao_usa_mtime_no_fuso_configurado(arquivo_dotacoes: Path) -> None:
    assert data_extracao(arquivo_dotacoes, "America/Sao_Paulo") == date(2026, 5, 8)


@pytest.mark.parametrize(
    ("nome_arquivo", "esperado"),
    [
        ("dotacoes.csv", Endpoint.PAINEL_DOTACOES),
        ("gestao-orcamentaria-reservas (12).csv", Endpoint.PAINEL_RESERVAS),
        ("gestao_orcamentaria_empenhos.csv", Endpoint.PAINEL_EMPENHOS),
        ("gestao-orcamentaria-liquidacoes (1).csv", Endpoint.PAINEL_LIQUIDACOES),
    ],
)
def test_inferir_endpoint_mapeia_os_quatro_arquivos_e_rejeita_desconhecido(
    nome_arquivo: str, esperado: Endpoint
) -> None:
    assert inferir_endpoint(Path(nome_arquivo)) is esperado
    with pytest.raises(ErroCarga):
        inferir_endpoint(Path("arquivo_desconhecido.csv"))


def test_data_extracao_converte_mtime_perto_da_meia_noite_utc(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path / "dotacoes.csv", "COD_IDT_DOTA\n")
    # 2026-05-01 01:30 UTC corresponde a 2026-04-30 22:30 em America/Sao_Paulo (-03:00).
    instante = datetime(2026, 5, 1, 1, 30, tzinfo=UTC)
    os.utime(caminho, (instante.timestamp(), instante.timestamp()))
    assert data_extracao(caminho, "America/Sao_Paulo") == date(2026, 4, 30)
    with pytest.raises(ErroConfiguracao):
        data_extracao(caminho, "Fuso/Inexistente")


def test_ler_csv_converte_celulas_para_os_tipos_do_painel(tmp_path: Path) -> None:
    caminho = _escrever(
        tmp_path / "liquidacoes.csv",
        f"{_BOM}COD_EPH;VL_LIQUIDO;ORGAOUNIDADE;COD_FONT_REC;COD_NRO_PCSS_SOF;"
        "COD_CPF_CNPJ_SOF;TXT_DCR_DOC_LQDD;DT_PGTO;VAL_ESTN_MVTO;PROCESSO_SOF\r\n"
        "25867;61511,59;78.1;00.1.500.9001;000000000000;"
        "50076064000144;123;;-5;6074202400006498\r\n",
    )
    [registro] = ler_csv_painel(caminho)
    assert registro == {
        "COD_EPH": 25867,
        "VL_LIQUIDO": "61511,59",
        "ORGAOUNIDADE": Decimal("78.1"),
        "COD_FONT_REC": "00.1.500.9001",
        "COD_NRO_PCSS_SOF": "000000000000",
        "COD_CPF_CNPJ_SOF": "50076064000144",
        "TXT_DCR_DOC_LQDD": "123",
        "DT_PGTO": "",
        "VAL_ESTN_MVTO": -5,
        "PROCESSO_SOF": 6074202400006498,
    }
    assert type(registro["ORGAOUNIDADE"]) is Decimal


def test_ler_csv_trata_aspas_duplicadas_e_quebra_de_linha_entre_aspas(tmp_path: Path) -> None:
    caminho = _escrever(
        tmp_path / "dotacoes.csv",
        'COD_IDT_DOTA;TXT_PROJ_ATVD\r\n193109;"E2897 - projeto ""Formação"". Org: CDCM; A"\r\n'
        '193110;"linha 1\nlinha 2"\r\n\r\n',
    )
    registros = ler_csv_painel(caminho)
    assert registros == [
        {"COD_IDT_DOTA": 193109, "TXT_PROJ_ATVD": 'E2897 - projeto "Formação". Org: CDCM; A'},
        {"COD_IDT_DOTA": 193110, "TXT_PROJ_ATVD": "linha 1\nlinha 2"},
    ]


def test_ler_csv_aceita_cp1252_quando_nao_e_utf8(tmp_path: Path) -> None:
    caminho = _escrever(
        tmp_path / "dotacoes.csv",
        "COD_IDT_DOTA;TXT_UNID_ORCM\n1;Gabinete do Secretário\n",
        encoding="cp1252",
    )
    assert ler_csv_painel(caminho) == [
        {"COD_IDT_DOTA": 1, "TXT_UNID_ORCM": "Gabinete do Secretário"}
    ]


def test_extrair_csv_so_com_cabecalho_devolve_sem_registros(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path / "gestao-orcamentaria-reservas.csv", "COD_RESV_DOTA_SOF\r\n")
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    (pagina,) = list(LeitorArquivoPainel(cfg).extrair(_pedido(Endpoint.PAINEL_RESERVAS, caminho)))
    assert pagina.status_sof is StatusSof.SEM_REGISTROS
    assert pagina.registros == []


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        ("", "cabeçalho"),
        ("A;;B\n1;2;3\n", "coluna vazia"),
        ("A;B;A\n1;2;3\n", "repete colunas: A"),
        ("A;B\n1;2;3\n", "linha 2"),
        ('A;B\n"1;2\n', "CSV inválido"),
    ],
)
def test_ler_csv_rejeita_estrutura_invalida(tmp_path: Path, conteudo: str, trecho: str) -> None:
    caminho = _escrever(tmp_path / "dotacoes.csv", conteudo)
    with pytest.raises(ErroCarga, match=trecho):
        ler_csv_painel(caminho)


def test_extrair_recusa_arquivo_que_nao_e_csv(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path / "gestao_orcamentaria_dotacoes.json", "[]")
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    with pytest.raises(ErroCarga, match=r"deve ser um CSV"):
        list(LeitorArquivoPainel(cfg).extrair(_pedido(Endpoint.PAINEL_DOTACOES, caminho)))


def test_extrair_recusa_arquivo_de_outro_endpoint(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path / "gestao-orcamentaria-empenhos.csv", "COD_EPH\n1\n")
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    with pytest.raises(ErroCarga, match="PAINEL_EMPENHOS"):
        list(LeitorArquivoPainel(cfg).extrair(_pedido(Endpoint.PAINEL_DOTACOES, caminho)))


def test_codigos_de_ir_das_liquidacoes_continuam_texto(tmp_path: Path) -> None:
    caminho = _escrever(
        tmp_path / "liquidacoes.csv",
        "ANO_LANCAMENTO_IR;CODIGO_RETENCAO_IR;NUMERO_LANCAMENTO_IR;CODIGO_MOTIVO_ISENCAO_IR;"
        "VL_IRRF\r\n2026;1708;4521;07;10\r\n",
    )
    [registro] = ler_csv_painel(caminho)
    assert registro == {
        "ANO_LANCAMENTO_IR": "2026",
        "CODIGO_RETENCAO_IR": "1708",
        "NUMERO_LANCAMENTO_IR": "4521",
        "CODIGO_MOTIVO_ISENCAO_IR": "07",
        "VL_IRRF": 10,
    }


def _csv_com_linhas(tmp_path: Path, quantidade: int, *, rodape: str = "") -> Path:
    corpo = "".join(f"{n};Unidade {n}\r\n" for n in range(1, quantidade + 1))
    return _escrever(
        tmp_path / "gestao_orcamentaria_dotacoes.csv",
        f"COD_IDT_DOTA;TXT_ORG_EMP\r\n{corpo}{rodape}",
    )


def test_extrair_divide_o_arquivo_em_paginas_numeradas(tmp_path: Path) -> None:
    caminho = _csv_com_linhas(tmp_path, 5)
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    leitor = LeitorArquivoPainel(cfg, linhas_por_pagina=2)

    paginas = list(leitor.extrair(_pedido(Endpoint.PAINEL_DOTACOES, caminho)))

    assert [p.num_pagina for p in paginas] == [1, 2, 3]
    assert {p.qtd_paginas for p in paginas} == {3}
    assert [[r["COD_IDT_DOTA"] for r in p.registros] for p in paginas] == [[1, 2], [3, 4], [5]]
    assert all(p.payload == p.registros for p in paginas)
    assert all(p.status_sof is StatusSof.OK for p in paginas)
    assert all(p.finalizado_em >= p.iniciado_em for p in paginas)


def test_extrair_valida_o_arquivo_inteiro_antes_da_primeira_pagina(tmp_path: Path) -> None:
    caminho = _csv_com_linhas(tmp_path, 5, rodape="9;linha;com coluna a mais\r\n")
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    paginas = LeitorArquivoPainel(cfg, linhas_por_pagina=2).extrair(
        _pedido(Endpoint.PAINEL_DOTACOES, caminho)
    )
    with pytest.raises(ErroCarga, match="colunas"):
        next(paginas)


def test_leitor_recusa_paginas_sem_linhas() -> None:
    with pytest.raises(ErroIntegridadeInterna):
        LeitorArquivoPainel(Configuracao(_env_file=None), linhas_por_pagina=0)
