"""``ServicoDashboard``: indicadores da Visão Executiva (``GET /v1/dashboard/*``).

Fonte por ano. A regra vem dos dados, não de um ano fixo no código:

- ``dotacao``: o ano tem linhas em ``api_smdhc.vw_dotacao_atual`` (dotação do PAINEL). A view
  guarda só a competência mais recente de cada ano, então não há filtro de mês. Os oito cartões
  têm a quebra Atividades, Folha e Emendas (``REGRA_CLASSIFICACAO``), e há árvore PA → natureza.
- ``despesa_sof``: o ano só tem linhas em ``api_smdhc.vw_despesa_sof`` (API-SOF, totais por órgão
  e mês). O mês é obrigatório; não há quebra, árvore nem filtro de PA, e congelado e saldo voltam
  ``null`` com o motivo.

Dinheiro sai como texto com 2 casas (``"1234.50"``) ou ``null``. Toda soma é feita em ``Decimal``
(no banco, com ``SUM`` sobre ``NUMERIC``, ou aqui). Textos de fonte (descrição de PA, natureza e
órgão) passam por ``mascarar_json``: há descrição de PA de emenda com o CPF do proponente.

Este módulo faz parte do caminho de leitura e não importa ``smdhc_etl.db.schema_dw``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Final, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.db.repositorios.dashboard import (
    COLUNAS_CHAVE_DESPESA_SOF,
    COLUNAS_VALOR_ARVORE,
    COLUNAS_VALOR_DESPESA_SOF,
    COLUNAS_VALOR_DOTACAO,
    RepositorioDashboard,
)
from smdhc_etl.errors import ErroIntegridadeInterna, ErroSmdhc
from smdhc_etl.utils.lgpd import mascarar_json

__all__ = [
    "COD_GRUPO_FOLHA",
    "METRICAS",
    "MOTIVO_CONGELADO_DESPESA_SOF",
    "MOTIVO_SALDO_DESPESA_SOF",
    "MOTIVO_SEM_ARVORE_DESPESA_SOF",
    "MOTIVO_SEM_QUEBRA_DESPESA_SOF",
    "REGRA_CLASSIFICACAO",
    "AnoDashboard",
    "CartaoKpi",
    "ChaveCartaoKpi",
    "CompetenciaDashboard",
    "ErroConsultaDashboard",
    "ErroDadosDashboard",
    "FiltrosDashboard",
    "FonteDashboard",
    "GrupoClassificacao",
    "MetricasOrgao",
    "NoNaturezaDespesa",
    "NoProjetoAtividade",
    "OrgaoDashboard",
    "ProjetoAtividadeDashboard",
    "QuebraClassificacao",
    "RespostaArvoreDotacoes",
    "RespostaFiltrosDashboard",
    "RespostaKpisDashboard",
    "ServicoDashboard",
    "ServicoDashboardPadrao",
    "classificar_dotacao",
    "confirmar_sem_sobreposicao",
]

type FonteDashboard = Literal["dotacao", "despesa_sof"]
type GrupoClassificacao = Literal["atividades", "folha", "emendas"]
type ChaveCartaoKpi = Literal[
    "orcamento_inicial",
    "congelado",
    "disponivel",
    "atualizado",
    "empenhado",
    "liquidado",
    "pago",
    "saldo",
]

_PADRAO_DUAS_CASAS: Final = r"^-?\d+\.\d{2}$"

Dinheiro = Annotated[
    str,
    Field(
        pattern=_PADRAO_DUAS_CASAS,
        description="Valor em reais como texto decimal com 2 casas.",
        examples=["1234.50"],
    ),
]
Percentual = Annotated[
    str,
    Field(
        pattern=_PADRAO_DUAS_CASAS,
        description="Percentual como texto decimal com 2 casas (93.41 = 93,41%).",
        examples=["93.41"],
    ),
]

COD_GRUPO_FOLHA: Final = "1"
"""``cod_grupo`` de Pessoal e Encargos Sociais, que define a Folha."""

REGRA_CLASSIFICACAO: Final = (
    "Cada dotação entra em um só grupo, nesta ordem: Emendas, se is_emenda_parlamentar é "
    "verdadeiro; senão Folha, se cod_grupo = '1' (Pessoal e Encargos Sociais); senão "
    "Atividades. Atividades + Folha + Emendas = total."
)

MOTIVO_CONGELADO_DESPESA_SOF: Final = (
    "Indisponível na fonte despesa_sof: na API-SOF, congelado e reservado têm outro "
    "significado e não se comparam aos valores do PAINEL."
)
MOTIVO_SALDO_DESPESA_SOF: Final = (
    "Indisponível na fonte despesa_sof: a API-SOF não publica saldo de dotação, e a conta "
    "atualizado - congelado - empenhado - reservado dá negativo com os valores dela."
)
MOTIVO_SEM_QUEBRA_DESPESA_SOF: Final = (
    "Sem quebra Atividades, Folha e Emendas: as linhas da API-SOF só têm o órgão."
)
MOTIVO_SEM_ARVORE_DESPESA_SOF: Final = (
    "A árvore de dotações só existe nos anos com dotação em vw_dotacao_atual. Na fonte "
    "despesa_sof (API-SOF), há só totais por órgão."
)

_CENTAVO: Final = Decimal("0.01")
_CEM: Final = Decimal(100)
_ZERO: Final = Decimal(0)

_DTO: Final = ConfigDict(strict=True, frozen=True, extra="forbid")


@dataclass(frozen=True, slots=True)
class _Metrica:
    """Um cartão: a coluna somada em cada fonte (``None`` quando a fonte não tem o valor)."""

    chave: ChaveCartaoKpi
    titulo: str
    coluna_dotacao: str
    coluna_despesa_sof: str | None
    motivo_despesa_sof: str | None = None


METRICAS: Final[tuple[_Metrica, ...]] = (
    _Metrica("orcamento_inicial", "Orçamento Inicial", "vl_orcado_ano", "val_orcado_inicial"),
    _Metrica(
        "congelado",
        "Congelado",
        "vl_congelado_liquido",
        None,
        MOTIVO_CONGELADO_DESPESA_SOF,
    ),
    _Metrica("disponivel", "Orçamento Disponível", "vl_disponivel", "val_disponivel"),
    _Metrica("atualizado", "Orçamento Atualizado", "vl_orcado_atualizado", "val_orcado_atualizado"),
    _Metrica("empenhado", "Empenhado", "vl_empenhado_liquido", "val_empenhado_liquido"),
    _Metrica("liquidado", "Liquidado", "vl_liquidado", "val_liquidado"),
    _Metrica("pago", "Pago", "vl_pago_exercicio", "val_pago_exercicio"),
    _Metrica("saldo", "Saldo de Dotação", "vl_saldo_dotacao", None, MOTIVO_SALDO_DESPESA_SOF),
)
"""Os oito cartões, na ordem da tela."""


# --- Erros ----------------------------------------------------------------------------------


class ErroConsultaDashboard(ErroSmdhc):
    """Filtro que não vale para a fonte do ano pedido (a API responde 422).

    ``erros`` segue o formato dos erros de validação da API: ``loc``, ``msg`` e ``type``.
    """

    def __init__(self, detalhe: str, erros: list[dict[str, Any]]) -> None:
        super().__init__(detalhe)
        self.detalhe = detalhe
        self.erros = erros


class ErroDadosDashboard(ErroSmdhc):
    """Os dados da fonte não permitem somar sem risco de contar duas vezes (a API responde 500)."""


# --- DTOs -----------------------------------------------------------------------------------


class FiltrosDashboard(BaseModel):
    """Filtros já validados de ``/kpis`` e ``/dotacoes-arvore``.

    Listas vazias significam "sem filtro"; valores repetidos viram ``IN``.
    """

    model_config = _DTO

    ano_execucao: int = Field(ge=2000, le=2100)
    mes_referencia: int | None = Field(default=None, ge=1, le=12)
    cod_orgao: tuple[str, ...] = ()
    cod_projeto_atividade: tuple[str, ...] = ()


class CompetenciaDashboard(BaseModel):
    """Competência usada no cálculo: ano, mês e, na fonte ``dotacao``, a data de extração."""

    model_config = _DTO

    ano_execucao: int
    mes_referencia: int
    data_extracao_fonte: date | None = Field(
        description="Data de extração do PAINEL (fonte dotacao); null na fonte despesa_sof."
    )


class OrgaoDashboard(BaseModel):
    """Órgão do ano. ``sigla_orgao`` é nula nas views, então o órgão é ``cod_orgao``."""

    model_config = _DTO

    cod_orgao: str
    desc_orgao: str | None


class ProjetoAtividadeDashboard(BaseModel):
    """Projeto/atividade com dotação no ano (só na fonte ``dotacao``)."""

    model_config = _DTO

    cod_projeto_atividade: str
    desc_projeto_atividade: str | None
    cod_orgaos: list[str] = Field(
        description="Órgãos em que o PA tem dotação no ano (cod_orgao), em ordem."
    )


class AnoDashboard(BaseModel):
    """Opções de filtro de um ano."""

    model_config = _DTO

    ano_execucao: int
    fonte: FonteDashboard
    meses_disponiveis: list[int] | None = Field(
        description="Meses com dados da API-SOF (fonte despesa_sof); null na fonte dotacao."
    )
    competencia: CompetenciaDashboard | None = Field(
        description="Competência carregada do PAINEL (fonte dotacao); null na fonte despesa_sof."
    )
    orgaos: list[OrgaoDashboard]
    projetos_atividades: list[ProjetoAtividadeDashboard] | None = Field(
        description="PAs com dotação no ano (fonte dotacao); null na fonte despesa_sof."
    )


class RespostaFiltrosDashboard(BaseModel):
    """Resposta de ``GET /v1/dashboard/filtros``: os anos, do mais recente ao mais antigo."""

    model_config = _DTO

    anos: list[AnoDashboard]


class QuebraClassificacao(BaseModel):
    """Quebra de um cartão pela ``REGRA_CLASSIFICACAO``; soma exatamente o total."""

    model_config = _DTO

    atividades: Dinheiro
    folha: Dinheiro
    emendas: Dinheiro


class CartaoKpi(BaseModel):
    """Um cartão da Visão Executiva."""

    model_config = _DTO

    chave: ChaveCartaoKpi
    titulo: str
    coluna_origem: str | None = Field(
        description="Coluna somada na view da fonte; null quando a fonte não tem o valor."
    )
    total: Dinheiro | None
    quebra: QuebraClassificacao | None = Field(
        description="Atividades, Folha e Emendas (fonte dotacao); null na fonte despesa_sof."
    )
    motivo_indisponivel: str | None = Field(
        description="Por que o total é null; null quando há valor."
    )


class MetricasOrgao(BaseModel):
    """As métricas dos cartões para um órgão ("Ver por órgão")."""

    model_config = _DTO

    cod_orgao: str | None
    desc_orgao: str | None
    quantidade_registros: int = Field(
        description="Dotações (fonte dotacao) ou linhas da API-SOF (fonte despesa_sof)."
    )
    orcamento_inicial: Dinheiro | None
    congelado: Dinheiro | None
    disponivel: Dinheiro | None
    atualizado: Dinheiro | None
    empenhado: Dinheiro | None
    liquidado: Dinheiro | None
    pago: Dinheiro | None
    saldo: Dinheiro | None


class RespostaKpisDashboard(BaseModel):
    """Resposta de ``GET /v1/dashboard/kpis``."""

    model_config = _DTO

    fonte: FonteDashboard
    competencia: CompetenciaDashboard
    regra_classificacao: str | None = Field(
        description="Regra da quebra Atividades, Folha e Emendas; null na fonte despesa_sof."
    )
    motivo_sem_quebra: str | None = Field(
        description="Por que não há quebra; null na fonte dotacao."
    )
    quantidade_registros: int = Field(
        description="Dotações (fonte dotacao) ou linhas da API-SOF (fonte despesa_sof) somadas."
    )
    cartoes: list[CartaoKpi]
    por_orgao: list[MetricasOrgao]


class NoNaturezaDespesa(BaseModel):
    """Natureza de despesa (``cod_cta_desp_sof``) dentro de um PA."""

    model_config = _DTO

    cod_cta_desp_sof: str | None
    desc_natureza: str | None
    quantidade_dotacoes: int
    orcado_atualizado: Dinheiro
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    saldo: Dinheiro
    percentual_execucao: Percentual | None = Field(
        description="Empenhado / orçado atualizado x 100; null quando o orçado é zero."
    )


class NoProjetoAtividade(BaseModel):
    """PA da árvore, com os totais das suas naturezas."""

    model_config = _DTO

    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    quantidade_dotacoes: int
    orcado_atualizado: Dinheiro
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    saldo: Dinheiro
    percentual_execucao: Percentual | None = Field(
        description="Empenhado / orçado atualizado x 100; null quando o orçado é zero."
    )
    naturezas: list[NoNaturezaDespesa]


class RespostaArvoreDotacoes(BaseModel):
    """Resposta de ``GET /v1/dashboard/dotacoes-arvore``."""

    model_config = _DTO

    fonte: FonteDashboard
    competencia: CompetenciaDashboard
    disponivel: bool = Field(description="false na fonte despesa_sof, que não tem dotações.")
    motivo: str | None = Field(description="Por que a árvore não está disponível.")
    projetos_atividades: list[NoProjetoAtividade]


# --- Regras puras ---------------------------------------------------------------------------


def classificar_dotacao(
    is_emenda_parlamentar: bool | None, cod_grupo: str | None
) -> GrupoClassificacao:
    """Classifica uma dotação pela ``REGRA_CLASSIFICACAO`` (Emendas, Folha ou Atividades).

    A emenda vem antes do grupo: uma emenda no grupo 1 é Emendas, não Folha.
    """
    if is_emenda_parlamentar is True:
        return "emendas"
    if cod_grupo is not None and cod_grupo.strip() == COD_GRUPO_FOLHA:
        return "folha"
    return "atividades"


def confirmar_sem_sobreposicao(linhas: Sequence[Mapping[str, Any]]) -> None:
    """Confirma que as linhas de ``vw_despesa_sof`` de cada órgão e mês podem ser somadas.

    Hoje há uma linha por órgão e mês, com a classificação toda nula. Se aparecer mais de uma,
    elas só são somadas quando têm o mesmo nível de detalhe (as mesmas colunas de
    ``COLUNAS_CHAVE_DESPESA_SOF`` preenchidas) e chaves diferentes. Linha repetida, ou total
    misturado com detalhe do mesmo órgão, contaria o valor duas vezes.

    Raises:
        ErroDadosDashboard: se duas linhas do mesmo órgão e mês podem se sobrepor.
    """
    grupos: dict[tuple[Any, Any, Any], list[Mapping[str, Any]]] = defaultdict(list)
    for linha in linhas:
        grupos[(linha.get("ano"), linha.get("mes"), linha.get("cod_orgao"))].append(linha)
    for (ano, mes, cod_orgao), grupo in grupos.items():
        if len(grupo) < 2:
            continue
        niveis = {
            frozenset(c for c in COLUNAS_CHAVE_DESPESA_SOF if linha.get(c) is not None)
            for linha in grupo
        }
        chaves = [tuple(linha.get(c) for c in COLUNAS_CHAVE_DESPESA_SOF) for linha in grupo]
        if len(niveis) > 1 or len(set(chaves)) < len(chaves):
            raise ErroDadosDashboard(
                f"vw_despesa_sof tem {len(grupo)} linhas do órgão {cod_orgao!r} em "
                f"{mes:02d}/{ano} que podem se sobrepor (linhas repetidas ou níveis de detalhe "
                "diferentes); a soma contaria valores duas vezes."
            )


def _decimal(valor: object) -> Decimal:
    """Valor monetário do banco como ``Decimal``; ``NULL`` (soma vazia) conta como zero."""
    if valor is None:
        return _ZERO
    if isinstance(valor, Decimal):
        if not valor.is_finite():
            raise ErroDadosDashboard("Valor monetário não finito (NaN ou Infinity) na fonte.")
        return valor
    if isinstance(valor, int) and not isinstance(valor, bool):
        return Decimal(valor)
    raise ErroIntegridadeInterna(f"Valor monetário com tipo inesperado: {type(valor).__name__}.")


def _dinheiro(valor: Decimal) -> str:
    """``Decimal`` como texto com 2 casas, sem notação científica e sem ``-0.00``."""
    arredondado = valor.quantize(_CENTAVO, rounding=ROUND_HALF_UP)
    if arredondado.is_zero():
        arredondado = abs(arredondado)
    return f"{arredondado:f}"


def _percentual(parte: Decimal, total: Decimal) -> str | None:
    if total.is_zero():
        return None
    return _dinheiro(parte / total * _CEM)


def _texto_publico(valor: object) -> str | None:
    """Texto de fonte sem CPF (``mascarar_json``), ou ``None``."""
    if valor is None:
        return None
    protegido = mascarar_json(str(valor))
    return protegido if isinstance(protegido, str) else str(protegido)


def _chave_ordem(codigo: str | None) -> tuple[bool, str]:
    """Ordena por código, com ``None`` no fim."""
    return (codigo is None, codigo or "")


@dataclass
class _Soma:
    """Somas em ``Decimal`` de um conjunto de colunas, e quantas linhas entraram."""

    colunas: tuple[str, ...]
    valores: dict[str, Decimal] = field(default_factory=dict)
    quantidade: int = 0

    def __post_init__(self) -> None:
        self.valores = {coluna: _ZERO for coluna in self.colunas}

    def somar(self, linha: Mapping[str, Any], quantidade: int) -> None:
        for coluna in self.colunas:
            self.valores[coluna] += _decimal(linha.get(coluna))
        self.quantidade += quantidade


@dataclass(frozen=True, slots=True)
class _FonteResolvida:
    fonte: FonteDashboard
    competencia: CompetenciaDashboard


def _quantidade(linha: Mapping[str, Any]) -> int:
    valor = linha.get("quantidade", 1)
    return int(valor) if isinstance(valor, int) and not isinstance(valor, bool) else 1


def _competencia_mais_recente(
    linhas: Iterable[Mapping[str, Any]],
) -> dict[int, CompetenciaDashboard]:
    """Por ano, a competência de ``vw_dotacao_atual`` (a de maior mês, se houver mais de uma)."""
    escolhidas: dict[int, Mapping[str, Any]] = {}
    for linha in linhas:
        ano = int(linha["ano_execucao"])
        atual = escolhidas.get(ano)
        if atual is None or int(linha["mes_referencia"]) > int(atual["mes_referencia"]):
            escolhidas[ano] = linha
    return {
        ano: CompetenciaDashboard(
            ano_execucao=ano,
            mes_referencia=int(linha["mes_referencia"]),
            data_extracao_fonte=linha.get("data_extracao_fonte"),
        )
        for ano, linha in escolhidas.items()
    }


def _meses_formatados(meses: Iterable[int]) -> str:
    return ", ".join(f"{mes:02d}" for mes in sorted(meses))


# --- Serviço --------------------------------------------------------------------------------


@runtime_checkable
class ServicoDashboard(Protocol):
    """Contrato do serviço da Visão Executiva consumido pelas rotas ``/v1/dashboard``."""

    def obter_filtros(self) -> RespostaFiltrosDashboard:
        """Anos, fonte de cada ano e as opções de filtro de cada um."""
        ...

    def obter_kpis(self, filtros: FiltrosDashboard) -> RespostaKpisDashboard:
        """Os oito cartões e as métricas por órgão para os filtros."""
        ...

    def obter_arvore_dotacoes(self, filtros: FiltrosDashboard) -> RespostaArvoreDotacoes:
        """A árvore PA → natureza (só na fonte ``dotacao``)."""
        ...


class ServicoDashboardPadrao:
    """Implementação de ``ServicoDashboard`` sobre ``RepositorioDashboard``."""

    def __init__(self, repositorio: RepositorioDashboard) -> None:
        """Guarda o repositório, sem realizar I/O."""
        self._repositorio = repositorio

    def __repr__(self) -> str:
        return f"{type(self).__name__}(repositorio={self._repositorio!r})"

    # --- /filtros --------------------------------------------------------------------------

    def obter_filtros(self) -> RespostaFiltrosDashboard:
        """Monta as opções de cada ano a partir dos dados de ``vw_dotacao_atual`` e da API-SOF."""
        competencias = _competencia_mais_recente(self._repositorio.competencias_dotacao())
        meses_sof: dict[int, set[int]] = defaultdict(set)
        for linha in self._repositorio.meses_despesa_sof():
            meses_sof[int(linha["ano"])].add(int(linha["mes"]))

        orgaos_dotacao: dict[int, list[OrgaoDashboard]] = defaultdict(list)
        for linha in self._repositorio.orgaos_dotacao():
            orgaos_dotacao[int(linha["ano_execucao"])].append(
                OrgaoDashboard(
                    cod_orgao=str(linha["cod_orgao"]),
                    desc_orgao=_texto_publico(linha.get("desc_orgao")),
                )
            )
        orgaos_sof: dict[int, list[OrgaoDashboard]] = defaultdict(list)
        for linha in self._repositorio.orgaos_despesa_sof():
            orgaos_sof[int(linha["ano"])].append(
                OrgaoDashboard(
                    cod_orgao=str(linha["cod_orgao"]),
                    desc_orgao=_texto_publico(linha.get("desc_orgao")),
                )
            )

        pas: dict[int, dict[str, tuple[str | None, set[str]]]] = defaultdict(dict)
        for linha in self._repositorio.projetos_atividades_dotacao():
            ano = int(linha["ano_execucao"])
            cod_pa = str(linha["cod_projeto_atividade"])
            desc_atual, orgaos = pas[ano].get(cod_pa, (None, set()))
            if linha.get("cod_orgao") is not None:
                orgaos.add(str(linha["cod_orgao"]))
            pas[ano][cod_pa] = (
                desc_atual or _texto_publico(linha.get("desc_projeto_atividade")),
                orgaos,
            )

        anos: list[AnoDashboard] = []
        for ano in sorted(set(competencias) | set(meses_sof), reverse=True):
            if ano in competencias:
                anos.append(
                    AnoDashboard(
                        ano_execucao=ano,
                        fonte="dotacao",
                        meses_disponiveis=None,
                        competencia=competencias[ano],
                        orgaos=sorted(orgaos_dotacao.get(ano, []), key=lambda o: o.cod_orgao),
                        projetos_atividades=[
                            ProjetoAtividadeDashboard(
                                cod_projeto_atividade=cod_pa,
                                desc_projeto_atividade=desc,
                                cod_orgaos=sorted(orgaos),
                            )
                            for cod_pa, (desc, orgaos) in sorted(pas.get(ano, {}).items())
                        ],
                    )
                )
            else:
                anos.append(
                    AnoDashboard(
                        ano_execucao=ano,
                        fonte="despesa_sof",
                        meses_disponiveis=sorted(meses_sof[ano]),
                        competencia=None,
                        orgaos=sorted(orgaos_sof.get(ano, []), key=lambda o: o.cod_orgao),
                        projetos_atividades=None,
                    )
                )
        return RespostaFiltrosDashboard(anos=anos)

    # --- Fonte do ano ----------------------------------------------------------------------

    def _resolver_fonte(self, filtros: FiltrosDashboard) -> _FonteResolvida:
        """Escolhe a fonte do ano pelos dados e confere os filtros que valem para ela.

        Raises:
            ErroConsultaDashboard: ano sem dados, mês na fonte ``dotacao``, mês ausente ou sem
                dados na fonte ``despesa_sof``, ou PA na fonte ``despesa_sof``.
        """
        ano = filtros.ano_execucao
        competencias = _competencia_mais_recente(self._repositorio.competencias_dotacao(ano))
        if ano in competencias:
            competencia = competencias[ano]
            if filtros.mes_referencia is not None:
                raise ErroConsultaDashboard(
                    f"O ano {ano} usa a fonte dotacao, que não aceita filtro de mês.",
                    [
                        {
                            "loc": ["query", "mes_referencia"],
                            "msg": (
                                f"Em {ano}, a dotação tem só a competência "
                                f"{competencia.mes_referencia:02d}/{ano}; retire "
                                "mes_referencia."
                            ),
                            "type": "value_error.mes_nao_aceito",
                        }
                    ],
                )
            return _FonteResolvida("dotacao", competencia)

        meses = {int(linha["mes"]) for linha in self._repositorio.meses_despesa_sof(ano)}
        if not meses:
            raise ErroConsultaDashboard(
                f"Não há dados para o ano {ano}.",
                [
                    {
                        "loc": ["query", "ano_execucao"],
                        "msg": (
                            f"O ano {ano} não tem linhas em vw_dotacao_atual nem em "
                            "vw_despesa_sof. Consulte /v1/dashboard/filtros."
                        ),
                        "type": "value_error.ano_sem_dados",
                    }
                ],
            )
        erros: list[dict[str, Any]] = []
        mes = filtros.mes_referencia
        if mes is None:
            erros.append(
                {
                    "loc": ["query", "mes_referencia"],
                    "msg": (
                        f"O ano {ano} usa a fonte despesa_sof, que exige o mês. Meses com "
                        f"dados: {_meses_formatados(meses)}."
                    ),
                    "type": "value_error.mes_obrigatorio",
                }
            )
        elif mes not in meses:
            erros.append(
                {
                    "loc": ["query", "mes_referencia"],
                    "msg": (
                        f"Não há dados da API-SOF em {mes:02d}/{ano}. Meses "
                        f"com dados: {_meses_formatados(meses)}."
                    ),
                    "type": "value_error.mes_sem_dados",
                }
            )
        if filtros.cod_projeto_atividade:
            erros.append(
                {
                    "loc": ["query", "cod_projeto_atividade"],
                    "msg": (
                        "A fonte despesa_sof não aceita filtro de projeto/atividade: as linhas "
                        "da API-SOF só têm o órgão."
                    ),
                    "type": "value_error.pa_nao_aceito",
                }
            )
        if erros or mes is None:
            raise ErroConsultaDashboard(
                f"Filtros inválidos para o ano {ano} (fonte despesa_sof).", erros
            )
        return _FonteResolvida(
            "despesa_sof",
            CompetenciaDashboard(
                ano_execucao=ano,
                mes_referencia=mes,
                data_extracao_fonte=None,
            ),
        )

    # --- /kpis -----------------------------------------------------------------------------

    def obter_kpis(self, filtros: FiltrosDashboard) -> RespostaKpisDashboard:
        """Calcula os cartões e o "Ver por órgão" na fonte do ano."""
        resolvida = self._resolver_fonte(filtros)
        if resolvida.fonte == "dotacao":
            return self._kpis_dotacao(filtros, resolvida.competencia)
        return self._kpis_despesa_sof(filtros, resolvida.competencia)

    def _kpis_dotacao(
        self, filtros: FiltrosDashboard, competencia: CompetenciaDashboard
    ) -> RespostaKpisDashboard:
        linhas = self._repositorio.totais_dotacao(
            ano_execucao=competencia.ano_execucao,
            mes_referencia=competencia.mes_referencia,
            cod_orgao=filtros.cod_orgao,
            cod_projeto_atividade=filtros.cod_projeto_atividade,
        )
        total = _Soma(COLUNAS_VALOR_DOTACAO)
        por_grupo: dict[GrupoClassificacao, _Soma] = {
            grupo: _Soma(COLUNAS_VALOR_DOTACAO) for grupo in ("atividades", "folha", "emendas")
        }
        por_orgao: dict[str | None, _Soma] = {}
        nomes: dict[str | None, str | None] = {}
        for linha in linhas:
            quantidade = _quantidade(linha)
            grupo = classificar_dotacao(linha.get("is_emenda_parlamentar"), linha.get("cod_grupo"))
            total.somar(linha, quantidade)
            por_grupo[grupo].somar(linha, quantidade)
            cod_orgao = linha.get("cod_orgao")
            por_orgao.setdefault(cod_orgao, _Soma(COLUNAS_VALOR_DOTACAO)).somar(linha, quantidade)
            nomes[cod_orgao] = nomes.get(cod_orgao) or _texto_publico(linha.get("desc_orgao"))

        cartoes = [
            CartaoKpi(
                chave=metrica.chave,
                titulo=metrica.titulo,
                coluna_origem=metrica.coluna_dotacao,
                total=_dinheiro(total.valores[metrica.coluna_dotacao]),
                quebra=QuebraClassificacao(
                    atividades=_dinheiro(por_grupo["atividades"].valores[metrica.coluna_dotacao]),
                    folha=_dinheiro(por_grupo["folha"].valores[metrica.coluna_dotacao]),
                    emendas=_dinheiro(por_grupo["emendas"].valores[metrica.coluna_dotacao]),
                ),
                motivo_indisponivel=None,
            )
            for metrica in METRICAS
        ]
        return RespostaKpisDashboard(
            fonte="dotacao",
            competencia=competencia,
            regra_classificacao=REGRA_CLASSIFICACAO,
            motivo_sem_quebra=None,
            quantidade_registros=total.quantidade,
            cartoes=cartoes,
            por_orgao=[
                MetricasOrgao.model_validate(
                    {
                        "cod_orgao": cod_orgao,
                        "desc_orgao": nomes.get(cod_orgao),
                        "quantidade_registros": soma.quantidade,
                        **{
                            metrica.chave: _dinheiro(soma.valores[metrica.coluna_dotacao])
                            for metrica in METRICAS
                        },
                    }
                )
                for cod_orgao, soma in sorted(por_orgao.items(), key=lambda i: _chave_ordem(i[0]))
            ],
        )

    def _kpis_despesa_sof(
        self, filtros: FiltrosDashboard, competencia: CompetenciaDashboard
    ) -> RespostaKpisDashboard:
        linhas = self._repositorio.linhas_despesa_sof(
            ano=competencia.ano_execucao,
            mes=competencia.mes_referencia,
            cod_orgao=filtros.cod_orgao,
        )
        confirmar_sem_sobreposicao(linhas)
        total = _Soma(COLUNAS_VALOR_DESPESA_SOF)
        por_orgao: dict[str | None, _Soma] = {}
        nomes: dict[str | None, str | None] = {}
        for linha in linhas:
            total.somar(linha, 1)
            cod_orgao = linha.get("cod_orgao")
            por_orgao.setdefault(cod_orgao, _Soma(COLUNAS_VALOR_DESPESA_SOF)).somar(linha, 1)
            nomes[cod_orgao] = nomes.get(cod_orgao) or _texto_publico(linha.get("desc_orgao"))

        def _valor(soma: _Soma, metrica: _Metrica) -> str | None:
            if metrica.coluna_despesa_sof is None:
                return None
            return _dinheiro(soma.valores[metrica.coluna_despesa_sof])

        cartoes = [
            CartaoKpi(
                chave=metrica.chave,
                titulo=metrica.titulo,
                coluna_origem=metrica.coluna_despesa_sof,
                total=_valor(total, metrica),
                quebra=None,
                motivo_indisponivel=(
                    metrica.motivo_despesa_sof if metrica.coluna_despesa_sof is None else None
                ),
            )
            for metrica in METRICAS
        ]
        return RespostaKpisDashboard(
            fonte="despesa_sof",
            competencia=competencia,
            regra_classificacao=None,
            motivo_sem_quebra=MOTIVO_SEM_QUEBRA_DESPESA_SOF,
            quantidade_registros=total.quantidade,
            cartoes=cartoes,
            por_orgao=[
                MetricasOrgao.model_validate(
                    {
                        "cod_orgao": cod_orgao,
                        "desc_orgao": nomes.get(cod_orgao),
                        "quantidade_registros": soma.quantidade,
                        **{metrica.chave: _valor(soma, metrica) for metrica in METRICAS},
                    }
                )
                for cod_orgao, soma in sorted(por_orgao.items(), key=lambda i: _chave_ordem(i[0]))
            ],
        )

    # --- /dotacoes-arvore ------------------------------------------------------------------

    def obter_arvore_dotacoes(self, filtros: FiltrosDashboard) -> RespostaArvoreDotacoes:
        """Monta a árvore PA → natureza; na fonte ``despesa_sof``, ``disponivel=false``."""
        resolvida = self._resolver_fonte(filtros)
        if resolvida.fonte == "despesa_sof":
            return RespostaArvoreDotacoes(
                fonte="despesa_sof",
                competencia=resolvida.competencia,
                disponivel=False,
                motivo=MOTIVO_SEM_ARVORE_DESPESA_SOF,
                projetos_atividades=[],
            )
        competencia = resolvida.competencia
        linhas = self._repositorio.arvore_dotacao(
            ano_execucao=competencia.ano_execucao,
            mes_referencia=competencia.mes_referencia,
            cod_orgao=filtros.cod_orgao,
            cod_projeto_atividade=filtros.cod_projeto_atividade,
        )
        somas_pa: dict[str | None, _Soma] = {}
        descricoes_pa: dict[str | None, str | None] = {}
        naturezas: dict[str | None, list[NoNaturezaDespesa]] = defaultdict(list)
        for linha in linhas:
            cod_pa = linha.get("cod_projeto_atividade")
            quantidade = _quantidade(linha)
            soma_natureza = _Soma(COLUNAS_VALOR_ARVORE)
            soma_natureza.somar(linha, quantidade)
            somas_pa.setdefault(cod_pa, _Soma(COLUNAS_VALOR_ARVORE)).somar(linha, quantidade)
            descricoes_pa[cod_pa] = descricoes_pa.get(cod_pa) or _texto_publico(
                linha.get("desc_projeto_atividade")
            )
            naturezas[cod_pa].append(
                NoNaturezaDespesa(
                    cod_cta_desp_sof=linha.get("cod_cta_desp_sof"),
                    desc_natureza=_texto_publico(linha.get("desc_natureza")),
                    quantidade_dotacoes=quantidade,
                    **_valores_arvore(soma_natureza),
                )
            )
        projetos = [
            NoProjetoAtividade(
                cod_projeto_atividade=cod_pa,
                desc_projeto_atividade=descricoes_pa.get(cod_pa),
                quantidade_dotacoes=soma.quantidade,
                naturezas=sorted(naturezas[cod_pa], key=lambda n: _chave_ordem(n.cod_cta_desp_sof)),
                **_valores_arvore(soma),
            )
            for cod_pa, soma in sorted(somas_pa.items(), key=lambda i: _chave_ordem(i[0]))
        ]
        return RespostaArvoreDotacoes(
            fonte="dotacao",
            competencia=competencia,
            disponivel=True,
            motivo=None,
            projetos_atividades=projetos,
        )


def _valores_arvore(soma: _Soma) -> dict[str, Any]:
    orcado = soma.valores["vl_orcado_atualizado"]
    empenhado = soma.valores["vl_empenhado_liquido"]
    return {
        "orcado_atualizado": _dinheiro(orcado),
        "empenhado": _dinheiro(empenhado),
        "liquidado": _dinheiro(soma.valores["vl_liquidado"]),
        "pago": _dinheiro(soma.valores["vl_pago_exercicio"]),
        "saldo": _dinheiro(soma.valores["vl_saldo_dotacao"]),
        "percentual_execucao": _percentual(empenhado, orcado),
    }
