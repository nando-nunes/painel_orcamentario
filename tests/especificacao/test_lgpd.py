"""Especificação de ``utils.lgpd``: o CPF não sai da API.

Os CPFs dos testes são exemplos válidos publicados em documentação de validadores
(``529.982.247-25``, ``111.444.777-35`` e ``123.456.789-09``); nenhum é de pessoa real. Os dígitos
verificadores foram conferidos à mão, nunca pela implementação.
"""

import copy
from typing import Any

import pytest

from smdhc_etl.utils.lgpd import (
    CPF_PROTEGIDO,
    PESSOA_FISICA,
    cpf_valido,
    mascarar_json,
    mascarar_nome_credor,
    mascarar_texto,
)

CPF_A = "52998224725"
CPF_A_FORMATADO = "529.982.247-25"
CPF_B = "11144477735"
CPF_C = "12345678909"
CNPJ = "12345678000195"
CNPJ_FORMATADO = "12.345.678/0001-95"
# 11 dígitos que NÃO fecham a conta do CPF (o último dígito está errado).
ONZE_INVALIDO = "52998224726"

# --- cpf_valido --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "valor",
    [CPF_A, CPF_A_FORMATADO, CPF_B, "111.444.777-35", CPF_C, "123.456.789-09"],
)
def test_cpf_valido_aceita_cpf_com_e_sem_pontuacao(valor: str) -> None:
    assert cpf_valido(valor) is True


@pytest.mark.parametrize(
    ("valor", "motivo"),
    [
        (ONZE_INVALIDO, "dígito verificador errado"),
        ("11111111111", "sequência de um dígito só"),
        ("00000000000", "sequência de um dígito só"),
        ("5299822472", "10 dígitos"),
        ("529982247251", "12 dígitos"),
        ("5299822472A", "letra no lugar de dígito"),
        ("", "vazio"),
        (CNPJ, "CNPJ"),
        ("".join(chr(0xFF10 + int(d)) for d in CPF_A), "dígitos de largura total"),
    ],
)
def test_cpf_valido_recusa(valor: str, motivo: str) -> None:
    assert cpf_valido(valor) is False, motivo


# --- mascarar_texto ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (f"CPF {CPF_A_FORMATADO}", f"CPF {CPF_PROTEGIDO}"),
        ("CPF 529.982.247-26", f"CPF {CPF_PROTEGIDO}"),  # com pontuação, vale mesmo sem a conta
        (CPF_A, CPF_PROTEGIDO),
        (f"a {CPF_A}, b {CPF_B}.", f"a {CPF_PROTEGIDO}, b {CPF_PROTEGIDO}."),
        (f"{CPF_A};{CPF_B}", f"{CPF_PROTEGIDO};{CPF_PROTEGIDO}"),
        (f"CPF{CPF_A}", f"CPF{CPF_PROTEGIDO}"),
        (f"[{CPF_A}]", f"[{CPF_PROTEGIDO}]"),
    ],
)
def test_mascarar_texto_troca_cpf_por_marcador(texto: str, esperado: str) -> None:
    assert mascarar_texto(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "sem número nenhum",
        f"fatura {ONZE_INVALIDO}",
        f"CNPJ {CNPJ}",
        f"CNPJ {CNPJ_FORMATADO}",
        "processo 6074.2026/0000001-0",
        "dotação 34.00.14.122.3024.2100.33903900.00.1.500.0.0",
        f"{CPF_A}12",  # 13 dígitos: o CPF faz parte de um número maior
        f"9{CPF_A}",
        "1.234.567.890,50",
    ],
)
def test_mascarar_texto_nao_mexe_no_que_nao_e_cpf(texto: str) -> None:
    assert mascarar_texto(texto) == texto


def test_mascarar_texto_e_idempotente() -> None:
    texto = f"{CPF_A_FORMATADO} e {CPF_B} e {ONZE_INVALIDO}"
    uma_vez = mascarar_texto(texto)
    assert mascarar_texto(uma_vez) == uma_vez


# --- mascarar_nome_credor ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        (f"JOSE DA SILVA {CPF_A}", "JOSE DA SILVA"),
        (f"JOSE DA SILVA {CPF_A_FORMATADO}", "JOSE DA SILVA"),
        (f"JOSE DA SILVA  {CPF_A}  ", "JOSE DA SILVA"),
        (f"JOSE DA SILVA - {CPF_A}", "JOSE DA SILVA"),
        (f"JOSE DA SILVA{CPF_A}", "JOSE DA SILVA"),
        (f"ANA-MARIA SOUZA {CPF_A}", "ANA-MARIA SOUZA"),
        # No fim do nome o CPF sai mesmo sem dígito verificador válido.
        (f"JOSE DA SILVA {ONZE_INVALIDO}", "JOSE DA SILVA"),
        # Vários nomes (credores_pessoa_juridica): cada um é tratado e o separador fica.
        (f"ACME LTDA; MARIA SOUZA {CPF_A}", "ACME LTDA; MARIA SOUZA"),
        (f"MARIA SOUZA {CPF_A}; ACME LTDA; JOAO {CPF_B}", "MARIA SOUZA; ACME LTDA; JOAO"),
        # Só o CPF no lugar do nome.
        (CPF_A, PESSOA_FISICA),
        (f"ACME LTDA; {CPF_A}", f"ACME LTDA; {PESSOA_FISICA}"),
        # CPF válido no meio do nome.
        (f"JOSE {CPF_A} DA SILVA", f"JOSE {CPF_PROTEGIDO} DA SILVA"),
    ],
)
def test_mascarar_nome_credor_tira_o_cpf_do_titular(nome: str, esperado: str) -> None:
    assert mascarar_nome_credor(nome) == esperado


@pytest.mark.parametrize(
    "nome",
    [
        "ACME LTDA",
        "ASSOCIACAO DE AJUDA MUTUA JARDIM PAQUETA",
        PESSOA_FISICA,
        "Nao Informado",
        f"ACME {CNPJ}",  # CNPJ no nome não é CPF
        "",
        "ACME 2026 LTDA",
    ],
)
def test_mascarar_nome_credor_nao_mexe_em_nome_sem_cpf(nome: str) -> None:
    assert mascarar_nome_credor(nome) == nome


def test_mascarar_nome_credor_preserva_none() -> None:
    assert mascarar_nome_credor(None) is None


# --- mascarar_json -----------------------------------------------------------------------------


def test_mascarar_json_registro_da_api_sof_de_pessoa_fisica() -> None:
    registro = {
        "numCpfCnpj": CPF_A,
        "txtRazaoSocial": "JOSE DA SILVA",
        "txtNomeFantasia": "ZE",
        "nomEmpresa": "PREFEITURA DO MUNICIPIO",
        "valorEmpenhado": 10.5,
        "codEmpenho": 123,
    }
    assert mascarar_json(registro) == {
        "numCpfCnpj": CPF_PROTEGIDO,
        "txtRazaoSocial": PESSOA_FISICA,
        "txtNomeFantasia": PESSOA_FISICA,
        "nomEmpresa": "PREFEITURA DO MUNICIPIO",
        "valorEmpenhado": 10.5,
        "codEmpenho": 123,
    }


def test_mascarar_json_registro_do_painel_de_pessoa_fisica() -> None:
    registro = {
        "COD_CPF_CNPJ_SOF": CPF_A,
        "NOM_RZAO_SOCI_SOF": "JOSE DA SILVA",
        "NOM_EMP_SOF": "PREFEITURA DO MUNICIPIO",
        "COD_EPH": "1234",
    }
    assert mascarar_json(registro) == {
        "COD_CPF_CNPJ_SOF": CPF_PROTEGIDO,
        "NOM_RZAO_SOCI_SOF": PESSOA_FISICA,
        "NOM_EMP_SOF": "PREFEITURA DO MUNICIPIO",
        "COD_EPH": "1234",
    }


def test_mascarar_json_registro_de_credor_compromissos_a_pagar() -> None:
    registro = {
        "cpfCnpjCredor": CPF_A,
        "razaoSocialCredor": "MARIA SOUZA",
        "numeroDocumento": ONZE_INVALIDO,
    }
    assert mascarar_json(registro) == {
        "cpfCnpjCredor": CPF_PROTEGIDO,
        "razaoSocialCredor": PESSOA_FISICA,
        "numeroDocumento": ONZE_INVALIDO,  # número de fatura: não é CPF
    }


def test_mascarar_json_com_cnpj_mantem_o_documento_e_so_tira_o_cpf_do_mei() -> None:
    registro = {"numCpfCnpj": CNPJ, "txtRazaoSocial": f"JOSE DA SILVA {CPF_A}"}
    assert mascarar_json(registro) == {"numCpfCnpj": CNPJ, "txtRazaoSocial": "JOSE DA SILVA"}


@pytest.mark.parametrize(
    ("documento", "mascarado"),
    [
        (int(CPF_A), True),  # inteiro de 11 dígitos
        (int(CPF_A[2:]), True),  # CPF que perdeu zeros à esquerda como inteiro
        (CPF_A_FORMATADO, True),
        (ONZE_INVALIDO, True),  # CPF digitado errado continua sendo documento pessoal
        ("123", True),  # qualquer documento que não é CNPJ é tratado como pessoal
        (int(CNPJ), False),
        (CNPJ, False),
        (CNPJ_FORMATADO, False),
        ("", False),
        (None, False),
        (True, False),
        (float(CPF_A), True),
    ],
)
def test_mascarar_json_documento_so_fica_se_for_cnpj(documento: Any, mascarado: bool) -> None:
    resultado = mascarar_json({"numCpfCnpj": documento})
    assert isinstance(resultado, dict)
    assert (resultado["numCpfCnpj"] == CPF_PROTEGIDO) is mascarado
    if not mascarado:
        assert resultado["numCpfCnpj"] == documento


def test_mascarar_json_sem_documento_pessoal_nao_troca_o_nome() -> None:
    registro = {"numCpfCnpj": None, "txtRazaoSocial": "ACME LTDA"}
    assert mascarar_json(registro) == registro


def test_mascarar_json_nao_troca_nome_vazio() -> None:
    registro = {"numCpfCnpj": CPF_A, "txtRazaoSocial": ""}
    assert mascarar_json(registro) == {"numCpfCnpj": CPF_PROTEGIDO, "txtRazaoSocial": ""}


def test_mascarar_json_chave_de_documento_com_acento_ou_caixa_diferente() -> None:
    registro = {"CPF": CPF_A, "Razão Social": "JOSE DA SILVA"}
    assert mascarar_json(registro) == {"CPF": CPF_PROTEGIDO, "Razão Social": PESSOA_FISICA}


def test_mascarar_json_percorre_objetos_e_listas_aninhados() -> None:
    registro = {
        "lstEmpenhos": [
            {"numCpfCnpj": CPF_A, "txtRazaoSocial": "JOSE DA SILVA", "codEmpenho": 1},
            {"numCpfCnpj": CNPJ, "txtRazaoSocial": "ACME LTDA", "codEmpenho": 2},
        ],
        "metadados": {"obs": f"pago a {CPF_A_FORMATADO}", "paginas": [1, 2, None, True]},
    }
    assert mascarar_json(registro) == {
        "lstEmpenhos": [
            {"numCpfCnpj": CPF_PROTEGIDO, "txtRazaoSocial": PESSOA_FISICA, "codEmpenho": 1},
            {"numCpfCnpj": CNPJ, "txtRazaoSocial": "ACME LTDA", "codEmpenho": 2},
        ],
        "metadados": {"obs": f"pago a {CPF_PROTEGIDO}", "paginas": [1, 2, None, True]},
    }


def test_mascarar_json_cpf_em_texto_de_qualquer_chave_e_so_se_valido() -> None:
    assert mascarar_json({"observacao": f"cpf {CPF_A}", "outro": f"fatura {ONZE_INVALIDO}"}) == {
        "observacao": f"cpf {CPF_PROTEGIDO}",
        "outro": f"fatura {ONZE_INVALIDO}",
    }


@pytest.mark.parametrize("valor", [None, True, 3, 2.5, "sem cpf", [], {}])
def test_mascarar_json_devolve_escalares_e_vazios_sem_mudar(valor: Any) -> None:
    assert mascarar_json(valor) == valor


def test_mascarar_json_nao_altera_o_valor_recebido() -> None:
    registro = {"numCpfCnpj": CPF_A, "txtRazaoSocial": "JOSE", "itens": [{"x": CPF_B}]}
    copia = copy.deepcopy(registro)
    mascarar_json(registro)
    assert registro == copia


def test_mascarar_json_transforma_tupla_em_lista() -> None:
    assert mascarar_json((CPF_A, 1)) == [CPF_PROTEGIDO, 1]
