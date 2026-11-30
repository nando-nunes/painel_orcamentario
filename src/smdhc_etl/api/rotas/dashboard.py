"""Rotas ``GET /v1/dashboard/*`` da Visão Executiva (somente leitura).

- ``/filtros``: anos, a fonte de cada um e as opções de filtro.
- ``/kpis``: os oito cartões e as métricas por órgão.
- ``/dotacoes-arvore``: a árvore PA → natureza (só na fonte ``dotacao``).
- ``/processos``: busca de processos SEI por número, credor ou objeto.
- ``/processos/{cod_processo}``: resumo financeiro, empenhos e seções de um processo.
- ``/fornecedores``: credores agregados, tags por elemento de despesa, totais e anos disponíveis.
- ``/fornecedores/{cnpj}``: distribuição por órgão, contratos e empenhos de um CNPJ de 14 dígitos.
- ``/emendas/empenhos``: notas de empenho de emenda parlamentar, com totais, filtradas do catálogo.

Parâmetro desconhecido, valor repetido em parâmetro de valor único e filtro que não vale para a
fonte do ano respondem 422 ``application/problem+json``. Não importa ``smdhc_etl.db``,
``psycopg`` nem ``sqlalchemy`` diretamente (contrato do ``import-linter``).
"""

from collections import Counter
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import Field

from smdhc_etl.api.dependencias import obter_operador, obter_servico_dashboard
from smdhc_etl.api.esquemas import ErroParametroConsulta, ProblemaDetalhe
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import (
    ConsultaDetalheFornecedor,
    ConsultaDetalheProcesso,
    ConsultaEmpenhosEmendas,
    ConsultaFornecedores,
    ConsultaProcessos,
    ErroConsultaDashboard,
    FiltrosDashboard,
    RespostaArvoreDotacoes,
    RespostaFiltrosDashboard,
    RespostaKpisDashboard,
    ServicoDashboard,
)
from smdhc_etl.services.dashboard_emendas import RespostaEmpenhosEmendas
from smdhc_etl.services.dashboard_fornecedores import (
    RespostaDetalheFornecedor,
    RespostaListaFornecedores,
)
from smdhc_etl.services.dashboard_processos import RespostaBuscaProcessos, RespostaProcessoSei

__all__ = ["router"]

router = APIRouter(
    prefix="/v1/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(obter_operador)],
)

CodigoFiltro = Annotated[str, Field(pattern=r"^[0-9A-Za-z]{1,20}$")]
"""Código de órgão ou de PA: letras e dígitos, até 20 caracteres."""

_PARAMETROS_CONSULTA: Final = frozenset(
    {"ano_execucao", "mes_referencia", "cod_orgao", "cod_projeto_atividade"}
)
_PARAMETROS_REPETIVEIS: Final = frozenset({"cod_orgao", "cod_projeto_atividade"})
_PARAMETROS_BUSCA_PROCESSOS: Final = frozenset({"q", "limite"})
_PARAMETROS_DETALHE_PROCESSO: Final = frozenset(
    {"ano_empenho", "limite_empenhos", "deslocamento_empenhos"}
)
_PARAMETROS_LISTA_FORNECEDORES: Final = frozenset(
    {"q", "cod_elemento", "apenas_pagos", "ano_empenho", "limite", "deslocamento"}
)
_PARAMETROS_REPETIVEIS_FORNECEDORES: Final = frozenset({"cod_elemento"})
_PARAMETROS_DETALHE_FORNECEDOR: Final = frozenset(
    {"ano_empenho", "limite_empenhos", "deslocamento_empenhos"}
)
_PARAMETROS_EMPENHOS_EMENDAS: Final = frozenset(
    {"ano_empenho", "cod_projeto_atividade", "limite", "deslocamento"}
)

_PROBLEMA: Final[dict[str, Any]] = {
    "model": ProblemaDetalhe,
    "content": {"application/problem+json": {}},
}
_RESPOSTAS_CONSULTA: Final[dict[int | str, dict[str, Any]]] = {
    422: {
        **_PROBLEMA,
        "description": (
            "Parâmetro desconhecido ou repetido, ano sem dados, ou filtro que não vale para a "
            "fonte do ano (mês na fonte dotacao; mês ausente ou PA na fonte despesa_sof)."
        ),
    },
    500: {
        **_PROBLEMA,
        "description": "Linhas da API-SOF do mesmo órgão e mês que podem se sobrepor.",
    },
    503: {
        **_PROBLEMA,
        "description": "Banco de dados indisponível ou sem credencial de leitura.",
    },
}

_RESPOSTAS_BUSCA_PROCESSOS: Final[dict[int | str, dict[str, Any]]] = {
    422: {
        **_PROBLEMA,
        "description": (
            "Parâmetro desconhecido ou repetido, ou ``q`` com menos de 3 dígitos (busca por "
            "número) ou menos de 3 caracteres (busca por texto)."
        ),
    },
    503: {
        **_PROBLEMA,
        "description": (
            "Banco de dados indisponível, sem credencial de leitura, ou catálogo de processos "
            "que não pôde ser carregado."
        ),
    },
}
_RESPOSTAS_DETALHE_PROCESSO: Final[dict[int | str, dict[str, Any]]] = {
    404: {
        **_PROBLEMA,
        "description": "Processo ausente do catálogo (inclui o valor-sentinela 000000000000).",
    },
    422: {
        **_PROBLEMA,
        "description": (
            "``cod_processo`` fora de 16 dígitos, parâmetro desconhecido ou repetido, ou "
            "``ano_empenho`` que o processo não tem (a resposta lista os anos válidos)."
        ),
    },
    503: _RESPOSTAS_BUSCA_PROCESSOS[503],
}

_RESPOSTAS_LISTA_FORNECEDORES: Final[dict[int | str, dict[str, Any]]] = {
    422: {
        **_PROBLEMA,
        "description": (
            "Parâmetro desconhecido ou repetido (só ``cod_elemento`` repete), valor fora do "
            "intervalo, ``apenas_pagos`` não booleano, ou ``q`` com mais de 100 caracteres, com "
            "menos de 3 dígitos (busca por CNPJ) ou menos de 3 caracteres (busca por nome)."
        ),
    },
    503: _RESPOSTAS_BUSCA_PROCESSOS[503],
}
_RESPOSTAS_DETALHE_FORNECEDOR: Final[dict[int | str, dict[str, Any]]] = {
    404: {
        **_PROBLEMA,
        "description": (
            "CNPJ de 14 dígitos ausente dos empenhos. Também responde 404 um CNPJ pontuado com "
            "barra, que vira dois segmentos de caminho e não casa com esta rota."
        ),
    },
    422: {
        **_PROBLEMA,
        "description": (
            "``cnpj`` fora de 14 dígitos num único segmento (inclusive CPF, com ou sem pontuação, "
            "pontuação sem barra ou letras), parâmetro desconhecido ou repetido, ou valor fora "
            "do intervalo. O documento recebido não é ecoado na resposta."
        ),
    },
    503: _RESPOSTAS_BUSCA_PROCESSOS[503],
}
_RESPOSTAS_EMPENHOS_EMENDAS: Final[dict[int | str, dict[str, Any]]] = {
    422: {
        **_PROBLEMA,
        "description": (
            "Parâmetro desconhecido ou repetido, ``limite`` fora de 1 a 500, ``deslocamento`` "
            "negativo, ``ano_empenho`` fora de 2000 a 2100 ou ``cod_projeto_atividade`` fora do "
            "padrão (letras e dígitos, de 1 a 20 caracteres)."
        ),
    },
    503: _RESPOSTAS_BUSCA_PROCESSOS[503],
}

AnoExecucao = Annotated[
    int,
    Query(
        ge=2000,
        le=2100,
        description=(
            "Ano de execução. Define a fonte: dotacao se o ano tem dotação em vw_dotacao_atual, "
            "senão despesa_sof (vw_despesa_sof)."
        ),
    ),
]
MesReferencia = Annotated[
    int | None,
    Query(
        ge=1,
        le=12,
        description="Mês (1 a 12). Obrigatório na fonte despesa_sof; recusado na fonte dotacao.",
    ),
]
CodOrgao = Annotated[
    list[CodigoFiltro] | None,
    Query(max_length=100, description="Órgão (cod_orgao). Repita o parâmetro para vários (IN)."),
]
CodProjetoAtividade = Annotated[
    list[CodigoFiltro] | None,
    Query(
        max_length=500,
        description=(
            "Projeto/atividade (cod_projeto_atividade), só na fonte dotacao. Repita o parâmetro "
            "para vários (IN)."
        ),
    ),
]


def _conferir_parametros(
    request: Request, permitidos: frozenset[str], repetiveis: frozenset[str]
) -> None:
    """Recusa parâmetro desconhecido e valor repetido em parâmetro de valor único (422)."""
    erros: list[dict[str, Any]] = []
    contagem = Counter(chave for chave, _ in request.query_params.multi_items())
    for chave, quantidade in contagem.items():
        if chave not in permitidos:
            erros.append(
                {
                    "loc": ["query", chave],
                    "msg": f"O parâmetro {chave!r} não existe nesta rota.",
                    "type": "value_error.parametro_desconhecido",
                }
            )
        elif quantidade > 1 and chave not in repetiveis:
            erros.append(
                {
                    "loc": ["query", chave],
                    "msg": f"O parâmetro {chave!r} aceita um único valor.",
                    "type": "value_error.parametro_repetido",
                }
            )
    if erros:
        raise ErroParametroConsulta(
            "Parâmetros de consulta inválidos para o dashboard.", erros=erros
        )


def _filtros(
    ano_execucao: int,
    mes_referencia: int | None,
    cod_orgao: list[str] | None,
    cod_projeto_atividade: list[str] | None,
) -> FiltrosDashboard:
    return FiltrosDashboard(
        ano_execucao=ano_execucao,
        mes_referencia=mes_referencia,
        cod_orgao=tuple(sorted(set(cod_orgao or ()))),
        cod_projeto_atividade=tuple(sorted(set(cod_projeto_atividade or ()))),
    )


@router.get(
    "/filtros",
    response_model=RespostaFiltrosDashboard,
    responses={422: _RESPOSTAS_CONSULTA[422], 503: _RESPOSTAS_CONSULTA[503]},
    summary="Anos, fonte de cada ano e opções de filtro da Visão Executiva",
)
def obter_filtros(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
) -> RespostaFiltrosDashboard:
    """Para cada ano: a fonte, os meses (despesa_sof) ou a competência (dotacao), os órgãos e,
    na fonte dotacao, os projetos/atividades."""
    _conferir_parametros(request, frozenset(), frozenset())
    return servico.obter_filtros()


@router.get(
    "/kpis",
    response_model=RespostaKpisDashboard,
    responses=_RESPOSTAS_CONSULTA,
    summary="Cartões da Visão Executiva e métricas por órgão",
)
def obter_kpis(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    ano_execucao: AnoExecucao,
    mes_referencia: MesReferencia = None,
    cod_orgao: CodOrgao = None,
    cod_projeto_atividade: CodProjetoAtividade = None,
) -> RespostaKpisDashboard:
    """Os oito cartões (com a quebra Atividades, Folha e Emendas na fonte dotacao) e
    ``por_orgao``, com as mesmas métricas por órgão."""
    _conferir_parametros(request, _PARAMETROS_CONSULTA, _PARAMETROS_REPETIVEIS)
    filtros = _filtros(ano_execucao, mes_referencia, cod_orgao, cod_projeto_atividade)
    try:
        return servico.obter_kpis(filtros)
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/dotacoes-arvore",
    response_model=RespostaArvoreDotacoes,
    responses=_RESPOSTAS_CONSULTA,
    summary="Árvore de dotações por projeto/atividade e natureza de despesa",
)
def obter_arvore_dotacoes(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    ano_execucao: AnoExecucao,
    mes_referencia: MesReferencia = None,
    cod_orgao: CodOrgao = None,
    cod_projeto_atividade: CodProjetoAtividade = None,
) -> RespostaArvoreDotacoes:
    """PA → natureza (``cod_cta_desp_sof``) com orçado atualizado, empenhado, liquidado, pago,
    saldo e % de execução. Na fonte despesa_sof, ``disponivel=false`` e o motivo."""
    _conferir_parametros(request, _PARAMETROS_CONSULTA, _PARAMETROS_REPETIVEIS)
    filtros = _filtros(ano_execucao, mes_referencia, cod_orgao, cod_projeto_atividade)
    try:
        return servico.obter_arvore_dotacoes(filtros)
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/processos",
    response_model=RespostaBuscaProcessos,
    responses=_RESPOSTAS_BUSCA_PROCESSOS,
    summary="Busca de processos SEI por número, credor ou objeto",
)
def buscar_processos(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    q: Annotated[
        str | None,
        Query(
            max_length=100,
            description=(
                "Número SEI (formatado ou só dígitos, 3 ou mais dígitos) ou texto de credor ou "
                "objeto (3 ou mais caracteres). Vazio devolve os processos mais recentes. O "
                "objeto só existe nos empenhos de 2026."
            ),
        ),
    ] = None,
    limite: Annotated[int, Query(ge=1, le=50, description="Máximo de processos devolvidos.")] = 8,
) -> RespostaBuscaProcessos:
    """Busca no catálogo em memória (uma carga de ``vw_empenho_atual`` por TTL). ``total`` conta
    todos os processos que casam, não só os ``limite`` devolvidos."""
    _conferir_parametros(request, _PARAMETROS_BUSCA_PROCESSOS, frozenset())
    try:
        return servico.buscar_processos(ConsultaProcessos(q=q, limite=limite))
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/processos/{cod_processo}",
    response_model=RespostaProcessoSei,
    responses=_RESPOSTAS_DETALHE_PROCESSO,
    summary="Resumo financeiro, empenhos e seções de um processo SEI",
)
def obter_processo(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    cod_processo: Annotated[
        str,
        Path(
            pattern=r"^[0-9]{16}$",
            description="Número do processo com 16 dígitos, sem pontuação.",
        ),
    ],
    ano_empenho: Annotated[
        int | None,
        Query(
            ge=2000,
            le=2100,
            description=(
                "Ano dos empenhos, liquidações e compromissos. Sem o parâmetro, vale o ano mais "
                "recente do processo."
            ),
        ),
    ] = None,
    limite_empenhos: Annotated[int, Query(ge=1, le=500, description="Empenhos por página.")] = 200,
    deslocamento_empenhos: Annotated[
        int, Query(ge=0, description="Empenhos a pular (paginação).")
    ] = 0,
) -> RespostaProcessoSei:
    """O resumo cobre o processo inteiro; a tabela de empenhos, as liquidações e os compromissos
    são do ``ano_selecionado``. Uma seção sob demanda que falha sai com ``disponivel=false``."""
    _conferir_parametros(request, _PARAMETROS_DETALHE_PROCESSO, frozenset())
    try:
        return servico.obter_processo(
            ConsultaDetalheProcesso(
                cod_processo=cod_processo,
                ano_empenho=ano_empenho,
                limite_empenhos=limite_empenhos,
                deslocamento_empenhos=deslocamento_empenhos,
            )
        )
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/fornecedores",
    response_model=RespostaListaFornecedores,
    responses=_RESPOSTAS_LISTA_FORNECEDORES,
    summary="Fornecedores agregados por CNPJ, com tags de elemento de despesa e totais",
)
def listar_fornecedores(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    q: Annotated[
        str | None,
        Query(
            max_length=100,
            description=(
                "Nome do credor (3 ou mais caracteres) ou CNPJ, com ou sem pontuação (3 ou mais "
                "dígitos). Um documento de 11 dígitos ou de mais de 14 dígitos devolve a lista "
                "vazia."
            ),
        ),
    ] = None,
    cod_elemento: Annotated[
        list[str] | None,
        Query(
            description=(
                "Elemento de despesa (cod_elemento); ``-1`` para empenhos sem elemento. Repita o "
                "parâmetro para vários."
            ),
        ),
    ] = None,
    apenas_pagos: Annotated[
        bool, Query(description="Mantém só os fornecedores com valor pago no recorte.")
    ] = False,
    ano_empenho: Annotated[
        int | None,
        Query(
            ge=2000, le=2100, description="Ano dos empenhos. Sem o parâmetro, vale todo o cache."
        ),
    ] = None,
    limite: Annotated[int, Query(ge=1, le=100, description="Fornecedores por página.")] = 20,
    deslocamento: Annotated[int, Query(ge=0, description="Fornecedores a pular (paginação).")] = 0,
) -> RespostaListaFornecedores:
    """Agrupa os empenhos do catálogo em memória por CNPJ (o mesmo snapshot de ``/processos``).
    Empenhos sem CNPJ de 14 dígitos formam um único grupo de pessoa física. ``tags`` e
    ``anos_disponiveis`` não dependem de ``q``, ``cod_elemento`` nem ``apenas_pagos``; ``total`` e
    ``totais`` cobrem a lista inteira, não só a página."""
    _conferir_parametros(
        request, _PARAMETROS_LISTA_FORNECEDORES, _PARAMETROS_REPETIVEIS_FORNECEDORES
    )
    try:
        return servico.listar_fornecedores(
            ConsultaFornecedores(
                q=q,
                cod_elemento=tuple(cod_elemento or ()),
                apenas_pagos=apenas_pagos,
                ano_empenho=ano_empenho,
                limite=limite,
                deslocamento=deslocamento,
            )
        )
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/fornecedores/{cnpj}",
    response_model=RespostaDetalheFornecedor,
    responses=_RESPOSTAS_DETALHE_FORNECEDOR,
    summary="Distribuição por órgão, contratos e empenhos de um fornecedor",
)
def obter_fornecedor(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    cnpj: Annotated[
        str,
        Path(
            pattern=r"^[0-9]{14}$",
            description="CNPJ com 14 dígitos, sem pontuação.",
        ),
    ],
    ano_empenho: Annotated[
        int | None,
        Query(
            ge=2000,
            le=2100,
            description=(
                "Ano dos empenhos do resumo, da distribuição por órgão e da tabela de empenhos. "
                "Sem o parâmetro, vale todo o cache. Um ano sem empenho do fornecedor devolve o "
                "resumo zerado."
            ),
        ),
    ] = None,
    limite_empenhos: Annotated[int, Query(ge=1, le=500, description="Empenhos por página.")] = 50,
    deslocamento_empenhos: Annotated[
        int, Query(ge=0, description="Empenhos a pular (paginação).")
    ] = 0,
) -> RespostaDetalheFornecedor:
    """O ``cnpj`` é validado antes do corpo da rota, então o catálogo não é carregado para um
    documento inválido. Os contratos vêm de ``vw_contrato_atual`` e não dependem de
    ``ano_empenho``; se a consulta falha, ``contratos`` sai com ``disponivel=false`` e o restante
    segue 200."""
    _conferir_parametros(request, _PARAMETROS_DETALHE_FORNECEDOR, frozenset())
    try:
        return servico.obter_fornecedor(
            ConsultaDetalheFornecedor(
                cnpj=cnpj,
                ano_empenho=ano_empenho,
                limite_empenhos=limite_empenhos,
                deslocamento_empenhos=deslocamento_empenhos,
            )
        )
    except ErroConsultaDashboard as exc:
        raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc


@router.get(
    "/emendas/empenhos",
    response_model=RespostaEmpenhosEmendas,
    responses=_RESPOSTAS_EMPENHOS_EMENDAS,
    summary="Notas de empenho de emenda parlamentar, filtradas do catálogo em memória",
)
def obter_empenhos_emendas(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    ano_empenho: Annotated[
        int | None,
        Query(
            ge=2000,
            le=2100,
            description="Ano dos empenhos. Sem o parâmetro, vale todo o cache.",
        ),
    ] = None,
    cod_projeto_atividade: Annotated[
        str | None,
        Query(
            pattern=r"^[0-9A-Za-z]{1,20}$",
            description="PA único; o Detalhe da emenda pede só as notas desse PA.",
        ),
    ] = None,
    limite: Annotated[int, Query(ge=1, le=500, description="Notas por página.")] = 200,
    deslocamento: Annotated[int, Query(ge=0, description="Notas a pular (paginação).")] = 0,
) -> RespostaEmpenhosEmendas:
    """Filtra ``is_emenda_parlamentar`` no catálogo em memória das etapas 6 e 7 (sem nova carga
    de ``vw_empenho_atual`` e sem consulta SQL própria). ``total`` e ``totais`` cobrem o recorte
    inteiro, não só a página."""
    _conferir_parametros(request, _PARAMETROS_EMPENHOS_EMENDAS, frozenset())
    return servico.obter_empenhos_emendas(
        ConsultaEmpenhosEmendas(
            ano_empenho=ano_empenho,
            cod_projeto_atividade=cod_projeto_atividade,
            limite=limite,
            deslocamento=deslocamento,
        )
    )
