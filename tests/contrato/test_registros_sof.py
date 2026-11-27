"""Contratos estruturais dos modelos de item dos endpoints da API-SOF."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest
from pydantic import BaseModel, ValidationError

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import OrigemDado
from smdhc_etl.transformers.registros_sof import MODELOS_REGISTRO_SOF

_MANUAL = Path(__file__).parents[2] / "referencias" / "2024.09.16.MANUAL_SOF_API.md"
_ROTA_API = re.compile(r"https://gateway\.apilib\.prefeitura\.sp\.gov\.br/sf/sof/v4/([A-Za-z]+)")
_CABECALHO_RETORNO = re.compile(r"^### .*Dados de Retorno\s*$", re.MULTILINE)
_CABECALHO_CAMPOS = re.compile(r"^### .*\.1 Campos\s*$", re.MULTILINE)
_PROXIMO_CABECALHO = re.compile(r"^### ", re.MULTILINE)
# Na conversão do PDF do manual para Markdown, ``codFuncao`` (seção 5.2.4.1, ``empenhos``) ficou
# numa linha fora da tabela com ``|`` (``codFuncao Código da Função String(2)``).
_CAMPOS_FORA_DA_TABELA_NO_MANUAL: dict[Endpoint, frozenset[str]] = {
    Endpoint.EMPENHOS: frozenset({"codFuncao"}),
}


def _endpoints_sof_do_catalogo() -> set[Endpoint]:
    return {
        endpoint
        for endpoint, especificacao in ESPECIFICACOES.items()
        if especificacao.origem is OrigemDado.SOF_API
    }


def _aliases_por_endpoint_derivados_do_manual() -> dict[Endpoint, set[str]]:
    """Extrai os campos das tabelas de retorno, inclusive quando cruzam quebras de página.

    O Markdown convertido do manual chama algumas colunas de retorno de ``Parâmetro`` em vez de
    ``Campo``. A extração usa a posição da URL, o cabeçalho "Dados de Retorno" e a tabela "Campos",
    sem depender desse rótulo inconsistente nem manter uma segunda lista manual de aliases.
    """
    if not _MANUAL.is_file():
        pytest.skip("Pasta referencias/ não disponível neste ambiente")
    texto = _MANUAL.read_text(encoding="utf-8")
    aliases_por_endpoint: dict[Endpoint, set[str]] = {}

    for cabecalho_retorno in _CABECALHO_RETORNO.finditer(texto):
        rotas_anteriores = list(_ROTA_API.finditer(texto, 0, cabecalho_retorno.start()))
        assert rotas_anteriores, "seção de retorno sem URL de endpoint anterior"
        cod_rota = rotas_anteriores[-1].group(1)
        if cod_rota not in Endpoint._value2member_map_:
            continue
        endpoint = Endpoint(cod_rota)

        restante = texto[cabecalho_retorno.end() :]
        cabecalho_campos = _CABECALHO_CAMPOS.search(restante)
        assert cabecalho_campos is not None, f"{endpoint.value}: tabela de campos ausente"
        inicio = cabecalho_retorno.end() + cabecalho_campos.end()
        proximo_cabecalho = _PROXIMO_CABECALHO.search(texto, inicio)
        fim = proximo_cabecalho.start() if proximo_cabecalho is not None else len(texto)

        bloco_campos = texto[inicio:fim]
        aliases: set[str] = set()
        for linha in bloco_campos.splitlines():
            if not linha.startswith("|"):
                continue
            colunas = [coluna.strip() for coluna in linha.strip().strip("|").split("|")]
            primeira_coluna = colunas[0].strip("* ")
            if (
                len(colunas) >= 3
                and primeira_coluna not in {"Campo", "Parâmetro"}
                and not primeira_coluna.startswith("---")
            ):
                aliases.add(primeira_coluna)
        for campo_solto in _CAMPOS_FORA_DA_TABELA_NO_MANUAL.get(endpoint, ()):
            assert re.search(rf"^{re.escape(campo_solto)}\s+", bloco_campos, re.MULTILINE), (
                f"{endpoint.value}: campo {campo_solto!r} ausente da seção de campos do manual"
            )
            aliases.add(campo_solto)

        assert aliases, f"{endpoint.value}: tabela de retorno vazia"
        aliases_por_endpoint[endpoint] = aliases

    return aliases_por_endpoint


def test_mapeamento_cobre_exatamente_os_endpoints_sof_do_catalogo() -> None:
    endpoints_sof = _endpoints_sof_do_catalogo()

    assert len(endpoints_sof) == 24
    assert set(MODELOS_REGISTRO_SOF) == endpoints_sof


def test_aliases_dos_modelos_correspondem_as_tabelas_de_retorno_do_manual() -> None:
    aliases_do_manual = _aliases_por_endpoint_derivados_do_manual()

    assert set(aliases_do_manual) == _endpoints_sof_do_catalogo()
    for endpoint, modelo in MODELOS_REGISTRO_SOF.items():
        aliases_do_modelo = {campo.alias for campo in modelo.model_fields.values()}
        assert aliases_do_modelo == aliases_do_manual[endpoint], endpoint.value


@pytest.mark.parametrize(
    ("endpoint", "modelo"),
    MODELOS_REGISTRO_SOF.items(),
    ids=[endpoint.value for endpoint in MODELOS_REGISTRO_SOF],
)
def test_modelo_sof_ignora_extras_e_tem_campos_opcionais_com_alias(
    endpoint: Endpoint,
    modelo: type[BaseModel],
) -> None:
    assert modelo.model_config.get("extra") == "ignore", endpoint.value
    assert modelo.model_fields, endpoint.value

    for campo in modelo.model_fields.values():
        assert campo.alias is not None, endpoint.value
        assert not campo.is_required(), endpoint.value
        assert campo.default is None, endpoint.value
        assert type(None) in get_args(campo.annotation), endpoint.value

    registro = modelo.model_validate({"campoFuturoNaoDocumentado": "ignorado"})
    assert registro.model_dump() == {nome: None for nome in modelo.model_fields}


@pytest.mark.parametrize(
    ("endpoint", "modelo"),
    MODELOS_REGISTRO_SOF.items(),
    ids=[endpoint.value for endpoint in MODELOS_REGISTRO_SOF],
)
def test_modelo_sof_aplica_strictness_a_campos_documentados(
    endpoint: Endpoint,
    modelo: type[BaseModel],
) -> None:
    primeiro_campo = next(iter(modelo.model_fields.values()))
    assert primeiro_campo.alias is not None

    with pytest.raises(ValidationError):
        modelo.model_validate({primeiro_campo.alias: object()})

    assert modelo.model_config.get("strict") is True, endpoint.value
