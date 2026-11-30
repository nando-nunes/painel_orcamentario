"""DTOs e funções puras da Rota_Empenhos_Emendas. Sem I/O.

Filtra o mesmo snapshot das etapas 6 e 7 (``CatalogoProcessos``, com ``LinhaEmpenho``) por
``is_emenda_parlamentar`` verdadeiro, sem segunda carga de ``vw_empenho_atual`` e sem função
``consulta_*`` nova. Dinheiro sai como texto com 2 casas (``Dinheiro``, de
``services/dashboard.py``). Os textos (credor, órgão, PA, elemento, objeto) já vêm mascarados da
construção do catálogo (``construir_catalogo``, etapa 6); este módulo não aplica máscara própria.

Não importa de ``dashboard_fornecedores`` (módulo irmão, não camada-base): duas funções pequenas
e já existentes lá (chave de ordenação por data/ano/empenho decrescentes; validação de CNPJ de 14
dígitos) são repetidas aqui, deliberadamente, para os dois módulos de feature não dependerem um do
outro; os dois dependem só de ``dashboard_processos``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.services.dashboard import Dinheiro, _dinheiro
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoInfo,
    CatalogoProcessos,
    LinhaEmpenho,
    SituacaoEmpenho,
    empenhado_liquido_da_linha,
    liquidado_da_linha,
    pago_da_linha,
    situacao_empenho,
)

__all__ = [
    "ItemEmpenhoEmenda",
    "RespostaEmpenhosEmendas",
    "TotaisEmpenhosEmendas",
    "montar_resposta_empenhos_emendas",
    "recorte_emendas",
]

_DTO: Final = ConfigDict(strict=True, frozen=True, extra="forbid")
_ZERO: Final = Decimal(0)
_CNPJ_VALIDO: Final = re.compile(r"[0-9]{14}")
"""Repetida de ``dashboard_fornecedores._CNPJ_VALIDO`` (ver docstring do módulo)."""


class ItemEmpenhoEmenda(BaseModel):
    """Uma nota de empenho de emenda parlamentar."""

    model_config = _DTO

    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    cod_processo: str | None = Field(description="Nulo quando a linha é a Sentinela_Sem_Processo.")
    cod_orgao: str | None
    desc_orgao: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    credor_exibicao: str | None = Field(description="Já mascarado na construção do catálogo.")
    cnpj_credor: str | None = Field(description="Nulo quando não tem exatamente 14 dígitos.")
    objeto: str | None
    origem: str | None
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    situacao: SituacaoEmpenho


class TotaisEmpenhosEmendas(BaseModel):
    """Totais do Recorte_Emendas inteiro, independentes de ``limite``/``deslocamento``."""

    model_config = _DTO

    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class RespostaEmpenhosEmendas(BaseModel):
    """Resposta de ``GET /v1/dashboard/emendas/empenhos``."""

    model_config = _DTO

    ano_empenho: int | None = Field(description="Eco do filtro recebido; nulo quando ausente.")
    cod_projeto_atividade: str | None = Field(
        description="Eco do filtro recebido; nulo quando ausente."
    )
    itens: list[ItemEmpenhoEmenda]
    total: int = Field(description="Tamanho do Recorte_Emendas inteiro, não só da página.")
    limite: int
    deslocamento: int
    totais: TotaisEmpenhosEmendas
    catalogo: CatalogoInfo


def _cnpj_ou_nulo(cnpj: str | None) -> str | None:
    """``cnpj_credor`` só quando tem exatamente 14 dígitos numéricos; nulo nos demais casos.

    Mesma regra de ``dashboard_fornecedores.chave_credor``, repetida aqui sem a importar (ver
    docstring do módulo).
    """
    return cnpj if cnpj is not None and _CNPJ_VALIDO.fullmatch(cnpj) else None


def _chave_ordem(linha: LinhaEmpenho) -> tuple[bool, int, int, int]:
    """``data_emissao`` decrescente (nula por último), depois ``ano_empenho`` e ``cod_empenho``
    decrescentes. Repetida de ``dashboard_fornecedores._chave_ordem_empenho`` (ver docstring do
    módulo)."""
    # Todos os campos em ordem decrescente: o sinal negativo inverte a data, o ano e o código, e a
    # data nula (primeiro elemento verdadeiro) vai para o fim.
    data = linha.data_emissao
    return (
        data is None,
        0 if data is None else -data.toordinal(),
        -linha.ano_empenho,
        -linha.cod_empenho,
    )


def recorte_emendas(
    catalogo: CatalogoProcessos, *, ano_empenho: int | None, cod_projeto_atividade: str | None
) -> list[LinhaEmpenho]:
    """``Linha_Empenho`` com ``is_emenda_parlamentar`` verdadeiro, de ``linhas_por_processo`` e de
    ``linhas_sem_processo``, filtradas pela conjunção de ``ano_empenho`` e
    ``cod_projeto_atividade`` (ausente = sem filtro) e ordenadas por ``_chave_ordem``.

    Cada ``LinhaEmpenho`` do catálogo pertence a exatamente um dos dois conjuntos (por construção
    de ``construir_catalogo``), então nenhuma linha é contada duas vezes.
    """
    todas = [linha for linhas in catalogo.linhas_por_processo.values() for linha in linhas]
    todas.extend(catalogo.linhas_sem_processo)
    selecionadas = [
        linha
        for linha in todas
        if linha.is_emenda_parlamentar
        and (ano_empenho is None or linha.ano_empenho == ano_empenho)
        and (cod_projeto_atividade is None or linha.cod_projeto_atividade == cod_projeto_atividade)
    ]
    return sorted(selecionadas, key=_chave_ordem)


def _montar_item(linha: LinhaEmpenho) -> ItemEmpenhoEmenda:
    """Item da resposta para uma ``LinhaEmpenho``.

    Os textos saem como estão no catálogo (já mascarados em ``construir_catalogo``). O dinheiro vem
    das Regras_Dinheiro da linha, e a Sentinela_Sem_Processo vira ``cod_processo`` nulo.
    """
    return ItemEmpenhoEmenda(
        ano_empenho=linha.ano_empenho,
        cod_empenho=linha.cod_empenho,
        data_emissao=linha.data_emissao,
        cod_processo=None if linha.cod_processo == SEM_PROCESSO else linha.cod_processo,
        cod_orgao=linha.cod_orgao,
        desc_orgao=linha.desc_orgao,
        cod_projeto_atividade=linha.cod_projeto_atividade,
        desc_projeto_atividade=linha.desc_projeto_atividade,
        cod_elemento=linha.cod_elemento,
        desc_elemento=linha.desc_elemento,
        credor_exibicao=linha.credor_exibicao,
        cnpj_credor=_cnpj_ou_nulo(linha.cnpj_credor),
        objeto=linha.objeto,
        origem=linha.origem,
        empenhado=_dinheiro(empenhado_liquido_da_linha(linha)),
        liquidado=_dinheiro(liquidado_da_linha(linha)),
        pago=_dinheiro(pago_da_linha(linha)),
        situacao=situacao_empenho(linha),
    )


def _montar_totais(linhas: Sequence[LinhaEmpenho]) -> TotaisEmpenhosEmendas:
    """Soma, em ``Decimal``, as Regras_Dinheiro de todas as linhas do Recorte_Emendas."""
    empenhado = liquidado = pago = _ZERO
    for linha in linhas:
        empenhado += empenhado_liquido_da_linha(linha)
        liquidado += liquidado_da_linha(linha)
        pago += pago_da_linha(linha)
    return TotaisEmpenhosEmendas(
        empenhado=_dinheiro(empenhado),
        liquidado=_dinheiro(liquidado),
        pago=_dinheiro(pago),
        quantidade_empenhos=len(linhas),
    )


def montar_resposta_empenhos_emendas(
    catalogo: CatalogoProcessos,
    *,
    ano_empenho: int | None,
    cod_projeto_atividade: str | None,
    limite: int,
    deslocamento: int,
    ttl_s: float,
) -> RespostaEmpenhosEmendas:
    """Resposta de ``GET /v1/dashboard/emendas/empenhos`` a partir do snapshot, sem I/O.

    ``total`` e ``totais`` cobrem o Recorte_Emendas inteiro; ``itens`` é a fatia
    ``[deslocamento : deslocamento + limite]`` do Recorte ordenado. ``deslocamento`` maior ou igual
    a ``total`` (inclusive Recorte vazio) devolve ``itens`` vazio com ``total`` correto e ``totais``
    com ``"0.00"`` e ``quantidade_empenhos`` 0.
    """
    recorte = recorte_emendas(
        catalogo, ano_empenho=ano_empenho, cod_projeto_atividade=cod_projeto_atividade
    )
    pagina = recorte[deslocamento : deslocamento + limite]
    return RespostaEmpenhosEmendas(
        ano_empenho=ano_empenho,
        cod_projeto_atividade=cod_projeto_atividade,
        itens=[_montar_item(linha) for linha in pagina],
        total=len(recorte),
        limite=limite,
        deslocamento=deslocamento,
        totais=_montar_totais(recorte),
        catalogo=CatalogoInfo(
            total_processos=catalogo.total_processos,
            total_empenhos=catalogo.total_empenhos,
            empenhos_sem_processo=catalogo.empenhos_sem_processo,
            carregado_em=catalogo.carregado_em,
            ttl_s=ttl_s,
        ),
    )
