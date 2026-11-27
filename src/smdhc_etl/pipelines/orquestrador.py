"""``PIPELINES``, ``DEPENDENCIAS`` e ``ORDEM_EXECUCAO`` entre os endpoints.

Os três mapeamentos cobrem exatamente os 28 endpoints com ``escopo_fase1=True`` em
``ESPECIFICACOES``; ``PAINEL_EXECUCAO``, ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS`` ficam de
fora. Todos são somente leitura e seguem a ordem de ``Endpoint`` (a das linhas de ``cfg_endpoint``).

- ``PIPELINES``: a classe que carrega cada endpoint (cada endpoint tem exatamente uma, a cujo
  ``endpoints`` ele pertence).
- ``DEPENDENCIAS``: os endpoints que precisam ter sido carregados antes de cada um.
- ``ORDEM_EXECUCAO``: as fases da execução completa de uma competência.

Ondas lógicas e fases
---------------------
O plano descreve quatro ondas. ``ORDEM_EXECUCAO`` é uma tupla de **fases**, e toda dependência de
um endpoint está numa fase **estritamente anterior** à dele. Endpoints da mesma fase são
independentes entre si: podem rodar em qualquer ordem (hoje a execução é sequencial). Como a
hierarquia dos catálogos e o encadeamento dos fatos criam dependências dentro de uma onda, a
onda é dividida em fases, e são 12 no total:

=====  ============================================  =====================================
Onda   Conteúdo                                      Fases de ``ORDEM_EXECUCAO``
=====  ============================================  =====================================
1      Catálogos do exercício                        0 a 5 (seis níveis de dependência)
2      CSVs do PAINEL                                6 a 8 (``PAINEL_DOTACOES`` sozinho na 6)
3      Fatos SOF                                     9 e 10
4      ``credores``                                  11
=====  ============================================  =====================================

Fases (índice: endpoints):

- 0: ``empresas``, ``funcoes``, ``subFuncoes``, ``programas``, ``projetosAtividades``,
  ``categorias``, ``fonteRecursos`` e ``contasReceita`` (raízes dos catálogos);
- 1: ``orgaos`` e ``grupos``;
- 2: ``unidades`` e ``modalidades``;
- 3: ``elementos``;
- 4: ``subElementos``;
- 5: ``itensDespesa``;
- 6: ``PAINEL_DOTACOES``, numa fase própria, antes dos demais CSVs;
- 7: ``PAINEL_RESERVAS`` e ``PAINEL_EMPENHOS``;
- 8: ``PAINEL_LIQUIDACOES``;
- 9: ``despesas``, ``empenhos``, ``contratos``, ``despesasCredor`` e ``movimentosReceita``;
- 10: ``liquidacoes``, ``compromissosPagar`` e ``credoresDeContrato``;
- 11: ``credores``.

Dependências e seus motivos
---------------------------
``DEPENDENCIAS`` lista só as dependências **diretas**; a ordem exigida é o fecho transitivo
(por exemplo, ``PAINEL_RESERVAS`` herda os catálogos de ``PAINEL_DOTACOES``). Há três motivos:

1. **Dados para planejar** (``planejamento``): o endpoint só pode ser planejado com dados que
   outro endpoint gravou.
2. **Membro de dimensão pai**: o endpoint grava um membro cujo pai (FK) o outro endpoint carrega
   com os atributos reais. Sem a ordem, o repositório cria um membro inferido (só a chave), que o
   endpoint do pai completaria depois; a ordem evita o retrabalho, mas não é obrigatória para a
   integridade.
3. **Membro inferido a completar**: o endpoint grava um membro inferido que outro completa.

Catálogos (onda 1):

- ``orgaos`` → ``empresas`` (motivo 2, ``d_orgao.sk_empresa``); ``unidades`` → ``orgaos`` (motivo
  2, ``d_unidade.sk_orgao``).
- ``grupos`` → ``categorias``, ``modalidades`` → ``grupos``, ``elementos`` → ``modalidades``,
  ``subElementos`` → ``elementos`` e ``itensDespesa`` → ``subElementos``: motivos 1 e 2. O
  planejador pede o caminho completo do pai (``codCategoria`` → ``codGrupo`` → ``codModalidade``
  → ``codElemento`` → ``codSubElemento``) e o lê dos níveis já gravados.
- ``funcoes``, ``subFuncoes``, ``programas``, ``projetosAtividades``, ``fonteRecursos``,
  ``contasReceita`` e ``categorias`` não dependem de nada (``anoExercicio`` é a competência).

CSVs do PAINEL (onda 2):

- ``PAINEL_DOTACOES`` → catálogos de estrutura (``empresas``, ``orgaos``, ``unidades``),
  funcionais (``funcoes``, ``subFuncoes``, ``programas``, ``projetosAtividades``), de natureza
  (``categorias`` a ``subElementos``) e ``fonteRecursos`` (motivo 3: o transformador grava essas
  dimensões com as descrições do arquivo, e as chaves aninham a hierarquia do mesmo ano).
- ``PAINEL_RESERVAS`` → ``PAINEL_DOTACOES`` e ``PAINEL_EMPENHOS`` → ``PAINEL_DOTACOES`` (motivo 2:
  o arquivo referencia a dotação, e ``PAINEL_DOTACOES`` vem primeiro por isso).
- ``PAINEL_LIQUIDACOES`` → ``PAINEL_EMPENHOS`` (motivo 3: a liquidação infere o empenho que o
  empenho real completa; ``PAINEL_DOTACOES`` vem por transitividade).

Fatos SOF (onda 3):

- ``despesas`` → ``PAINEL_DOTACOES`` (motivo 1: as dotações da competência dão as combinações
  distintas de filtros; ver ``planejamento``).
- ``despesasCredor`` → ``PAINEL_DOTACOES`` (motivo 1, o mesmo refino) e ``itensDespesa`` (motivo
  2: o endpoint grava ``sk_item_despesa``, que as dotações não cobrem).
- ``empenhos`` → catálogos de estrutura, funcionais, de natureza e ``fonteRecursos`` (motivo 2: o
  transformador infere essas dimensões a partir do item).
- ``liquidacoes`` e ``compromissosPagar`` → ``empenhos`` (motivo 1, Ajuste 2 do plano: uma
  chamada por empenho, a partir dos empenhos carregados; o ``d_empenho`` que o ``PAINEL_EMPENHOS``
  grava, numa fase anterior, também conta).
- ``contratos`` → ``empresas`` e ``orgaos`` (motivo 2: ``d_contrato.sk_empresa`` e ``sk_orgao``);
  ``credoresDeContrato`` → ``contratos`` (motivos 1 e 3: uma chamada por contrato carregado, e o
  ``d_contrato`` que ele infere é completado por ``contratos``).
- ``movimentosReceita`` → ``empresas`` e ``contasReceita`` (motivo 3: infere as duas dimensões).

Enriquecimento (onda 4):

- ``credores`` → ``PAINEL_EMPENHOS``, ``PAINEL_LIQUIDACOES``, ``empenhos``, ``despesasCredor``,
  ``compromissosPagar`` e ``credoresDeContrato`` (motivos 1 e 3: consulta só os CNPJ dos credores
  inferidos pelos endpoints que gravam ``d_credor``, nunca CPF, e completa esses membros).

``liquidacoes`` não grava credor (o item não o traz) e fica fora desta lista.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import FinalidadeRequisicao, MetodoRequisicao
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.errors import ErroCarga, ErroIntegridadeInterna
from smdhc_etl.extractors.painel_csv import EXTENSAO_PAINEL, inferir_endpoint
from smdhc_etl.pipelines.base import PedidoCarga, Pipeline
from smdhc_etl.pipelines.catalogos import PipelineCatalogos
from smdhc_etl.pipelines.compromissos import PipelineCompromissos
from smdhc_etl.pipelines.contratos import PipelineContratos
from smdhc_etl.pipelines.dotacoes import PipelineDotacoes
from smdhc_etl.pipelines.empenhos import PipelineEmpenhos
from smdhc_etl.pipelines.liquidacoes import PipelineLiquidacoes
from smdhc_etl.pipelines.receitas import PipelineReceitas
from smdhc_etl.pipelines.reservas import PipelineReservas

__all__ = [
    "DEPENDENCIAS",
    "ORDEM_EXECUCAO",
    "PIPELINES",
    "executar_competencia",
    "localizar_arquivos_painel",
]

_LOG: Final = logging.getLogger(__name__)

_CLASSES: Final[tuple[type[Pipeline], ...]] = (
    PipelineCatalogos,
    PipelineDotacoes,
    PipelineReservas,
    PipelineEmpenhos,
    PipelineLiquidacoes,
    PipelineCompromissos,
    PipelineContratos,
    PipelineReceitas,
)


def _mapear_pipelines(classes: Iterable[type[Pipeline]]) -> Mapping[Endpoint, type[Pipeline]]:
    """Liga cada endpoint à classe que o declara, na ordem de ``Endpoint``.

    Levanta ``ErroIntegridadeInterna`` se dois pipelines declaram o mesmo endpoint, se algum
    endpoint de ``escopo_fase1`` fica sem pipeline ou se um fora do escopo é declarado.
    """
    mapa: dict[Endpoint, type[Pipeline]] = {}
    for classe in classes:
        for endpoint in classe.endpoints:
            if endpoint in mapa:
                raise ErroIntegridadeInterna(
                    f"o endpoint {endpoint.value} é declarado por dois pipelines"
                )
            mapa[endpoint] = classe
    em_escopo = [ep for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1]
    if set(mapa) != set(em_escopo):
        raise ErroIntegridadeInterna("PIPELINES não cobre exatamente os endpoints em escopo")
    return MappingProxyType({ep: mapa[ep] for ep in em_escopo})


PIPELINES: Final[Mapping[Endpoint, type[Pipeline]]] = _mapear_pipelines(_CLASSES)
"""Pipeline de cada endpoint em escopo (28), somente leitura, na ordem de ``Endpoint``."""

# Grupos de catálogos que os fatos compartilham (ver "Dependências e seus motivos").
_CATALOGOS_ESTRUTURA: Final = frozenset({Endpoint.EMPRESAS, Endpoint.ORGAOS, Endpoint.UNIDADES})
_CATALOGOS_FUNCIONAIS: Final = frozenset(
    {
        Endpoint.FUNCOES,
        Endpoint.SUB_FUNCOES,
        Endpoint.PROGRAMAS,
        Endpoint.PROJETOS_ATIVIDADES,
    }
)
_CATALOGOS_NATUREZA: Final = frozenset(
    {
        Endpoint.CATEGORIAS,
        Endpoint.GRUPOS,
        Endpoint.MODALIDADES,
        Endpoint.ELEMENTOS,
        Endpoint.SUB_ELEMENTOS,
    }
)
_CATALOGOS_DESPESA: Final = (
    _CATALOGOS_ESTRUTURA
    | _CATALOGOS_FUNCIONAIS
    | _CATALOGOS_NATUREZA
    | frozenset({Endpoint.FONTE_RECURSOS})
)

_DEPENDENCIAS_DIRETAS: Final[Mapping[Endpoint, frozenset[Endpoint]]] = {
    # Onda 1: catálogos do exercício.
    Endpoint.EMPRESAS: frozenset(),
    Endpoint.ORGAOS: frozenset({Endpoint.EMPRESAS}),
    Endpoint.UNIDADES: frozenset({Endpoint.ORGAOS}),
    Endpoint.FUNCOES: frozenset(),
    Endpoint.SUB_FUNCOES: frozenset(),
    Endpoint.PROGRAMAS: frozenset(),
    Endpoint.PROJETOS_ATIVIDADES: frozenset(),
    Endpoint.CATEGORIAS: frozenset(),
    Endpoint.GRUPOS: frozenset({Endpoint.CATEGORIAS}),
    Endpoint.MODALIDADES: frozenset({Endpoint.GRUPOS}),
    Endpoint.ELEMENTOS: frozenset({Endpoint.MODALIDADES}),
    Endpoint.SUB_ELEMENTOS: frozenset({Endpoint.ELEMENTOS}),
    Endpoint.ITENS_DESPESA: frozenset({Endpoint.SUB_ELEMENTOS}),
    Endpoint.FONTE_RECURSOS: frozenset(),
    Endpoint.CONTAS_RECEITA: frozenset(),
    # Onda 2: CSVs do PAINEL.
    Endpoint.PAINEL_DOTACOES: _CATALOGOS_DESPESA,
    Endpoint.PAINEL_RESERVAS: frozenset({Endpoint.PAINEL_DOTACOES}),
    Endpoint.PAINEL_EMPENHOS: frozenset({Endpoint.PAINEL_DOTACOES}),
    Endpoint.PAINEL_LIQUIDACOES: frozenset({Endpoint.PAINEL_EMPENHOS}),
    # Onda 3: fatos SOF.
    Endpoint.DESPESAS: frozenset({Endpoint.PAINEL_DOTACOES}),
    Endpoint.DESPESAS_CREDOR: frozenset({Endpoint.PAINEL_DOTACOES, Endpoint.ITENS_DESPESA}),
    Endpoint.EMPENHOS: _CATALOGOS_DESPESA,
    Endpoint.LIQUIDACOES: frozenset({Endpoint.EMPENHOS}),
    Endpoint.COMPROMISSOS_PAGAR: frozenset({Endpoint.EMPENHOS}),
    Endpoint.CONTRATOS: frozenset({Endpoint.EMPRESAS, Endpoint.ORGAOS}),
    Endpoint.CREDORES_DE_CONTRATO: frozenset({Endpoint.CONTRATOS}),
    Endpoint.MOVIMENTOS_RECEITA: frozenset({Endpoint.EMPRESAS, Endpoint.CONTAS_RECEITA}),
    # Onda 4: enriquecimento dos credores inferidos.
    Endpoint.CREDORES: frozenset(
        {
            Endpoint.PAINEL_EMPENHOS,
            Endpoint.PAINEL_LIQUIDACOES,
            Endpoint.EMPENHOS,
            Endpoint.DESPESAS_CREDOR,
            Endpoint.COMPROMISSOS_PAGAR,
            Endpoint.CREDORES_DE_CONTRATO,
        }
    ),
}

DEPENDENCIAS: Final[Mapping[Endpoint, frozenset[Endpoint]]] = MappingProxyType(
    {ep: _DEPENDENCIAS_DIRETAS[ep] for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1}
)
"""Dependências diretas de cada endpoint em escopo (28 entradas, algumas ``frozenset()``).

Todo endpoint citado está em escopo, e a ordem de ``ORDEM_EXECUCAO`` respeita o fecho transitivo.
Os motivos estão na docstring do módulo.
"""

ORDEM_EXECUCAO: Final[tuple[tuple[Endpoint, ...], ...]] = (
    # Onda 1: catálogos do exercício (fases 0 a 5).
    (
        Endpoint.EMPRESAS,
        Endpoint.FUNCOES,
        Endpoint.SUB_FUNCOES,
        Endpoint.PROGRAMAS,
        Endpoint.PROJETOS_ATIVIDADES,
        Endpoint.CATEGORIAS,
        Endpoint.FONTE_RECURSOS,
        Endpoint.CONTAS_RECEITA,
    ),
    (Endpoint.ORGAOS, Endpoint.GRUPOS),
    (Endpoint.UNIDADES, Endpoint.MODALIDADES),
    (Endpoint.ELEMENTOS,),
    (Endpoint.SUB_ELEMENTOS,),
    (Endpoint.ITENS_DESPESA,),
    # Onda 2: CSVs do PAINEL (fases 6 a 8), com as dotações sozinhas na primeira.
    (Endpoint.PAINEL_DOTACOES,),
    (Endpoint.PAINEL_RESERVAS, Endpoint.PAINEL_EMPENHOS),
    (Endpoint.PAINEL_LIQUIDACOES,),
    # Onda 3: fatos SOF (fases 9 e 10).
    (
        Endpoint.DESPESAS,
        Endpoint.EMPENHOS,
        Endpoint.CONTRATOS,
        Endpoint.DESPESAS_CREDOR,
        Endpoint.MOVIMENTOS_RECEITA,
    ),
    (
        Endpoint.LIQUIDACOES,
        Endpoint.CREDORES_DE_CONTRATO,
        Endpoint.COMPROMISSOS_PAGAR,
    ),
    # Onda 4: enriquecimento de credores (fase 11).
    (Endpoint.CREDORES,),
)
"""Fases da execução completa de uma competência; cada endpoint em escopo aparece uma vez.

Toda dependência de ``DEPENDENCIAS`` está numa fase estritamente anterior. Endpoints da mesma
fase são independentes e podem rodar em qualquer ordem (hoje, sequencialmente). A divisão em
ondas e fases está na docstring do módulo.
"""


def localizar_arquivos_painel(diretorio: Path) -> dict[Endpoint, Path]:
    """Acha, em ``diretorio``, o CSV de cada endpoint do PAINEL em escopo.

    O endpoint vem do nome do arquivo (``inferir_endpoint``, que aceita cópias do navegador como
    ``gestao-orcamentaria-dotacoes (5).csv``). Se houver mais de um arquivo para o mesmo
    endpoint, vale o modificado por último. Endpoints fora do escopo da fase 1 são ignorados.

    Args:
        diretorio: diretório com os CSVs do PAINEL.

    Returns:
        ``Endpoint`` → caminho do arquivo, só para os endpoints encontrados.

    Raises:
        ErroCarga: se ``diretorio`` não é um diretório legível.
    """
    if not diretorio.is_dir():
        raise ErroCarga(f"O diretório do PAINEL não existe: {diretorio}.")
    encontrados: dict[Endpoint, Path] = {}
    for caminho in sorted(diretorio.iterdir()):
        if not caminho.is_file() or caminho.suffix.lower() != EXTENSAO_PAINEL:
            continue
        try:
            endpoint = inferir_endpoint(caminho)
        except ErroCarga:
            continue
        if not ESPECIFICACOES[endpoint].escopo_fase1:
            continue
        atual = encontrados.get(endpoint)
        if atual is None or caminho.stat().st_mtime > atual.stat().st_mtime:
            encontrados[endpoint] = caminho
    return encontrados


def executar_competencia(
    pipelines: Mapping[Endpoint, Pipeline],
    competencia: Competencia,
    *,
    arquivos_painel: Mapping[Endpoint, Path],
    finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO,
) -> list[ResumoCarga]:
    """Carrega a competência inteira, fase a fase, na ordem de ``ORDEM_EXECUCAO``.

    Cada endpoint vira um ``PedidoCarga`` executado pelo pipeline de ``pipelines``. Um CSV do
    PAINEL sem arquivo em ``arquivos_painel`` é pulado (fica registrado no log). A execução
    segue mesmo quando uma carga termina ``ERRO``: cada carga é independente, e as views
    canônicas só usam ``SUCESSO`` e ``PARCIAL``.

    Args:
        pipelines: pipeline de cada endpoint em escopo (por exemplo, ``ContextoEtl.pipelines``).
        competencia: competência da carga.
        arquivos_painel: arquivo de cada endpoint do PAINEL (ver ``localizar_arquivos_painel``).
        finalidade: finalidade das requisições de todas as cargas.

    Returns:
        Os resumos das cargas executadas, na ordem de execução.

    Raises:
        ErroIntegridadeInterna: se falta pipeline para algum endpoint de ``ORDEM_EXECUCAO``.
    """
    resumos: list[ResumoCarga] = []
    for fase in ORDEM_EXECUCAO:
        for endpoint in fase:
            pipeline = pipelines.get(endpoint)
            if pipeline is None:
                raise ErroIntegridadeInterna(f"Sem pipeline para {endpoint.value}.")
            if ESPECIFICACOES[endpoint].metodo is MetodoRequisicao.FILE:
                arquivo = arquivos_painel.get(endpoint)
                if arquivo is None:
                    _LOG.warning("Sem arquivo do PAINEL para %s; carga pulada.", endpoint.value)
                    continue
                pedido = PedidoCarga(
                    endpoint=endpoint,
                    competencia=competencia,
                    arquivo=arquivo,
                    finalidade=finalidade,
                )
            else:
                pedido = PedidoCarga(
                    endpoint=endpoint, competencia=competencia, finalidade=finalidade
                )
            resumos.append(pipeline.executar(pedido))
    return resumos
