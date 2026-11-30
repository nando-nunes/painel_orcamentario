"""Núcleo puro da tela Processo SEI: constantes, normalização de consulta e DTOs.

Este módulo não faz I/O. ``services/dashboard.py`` o usa para montar o catálogo em memória, buscar
processos e resumir o financeiro de um processo.

Dinheiro sai como texto com 2 casas (``"1234.50"``) ou ``null``, com os tipos ``Dinheiro`` e
``Percentual`` do serviço da Visão Executiva. O formato do número SEI é ``NNNN.NNNN/NNNNNNN-N`` (16
dígitos). O caminho da API só aceita os 16 dígitos (decisão D9): ``%2F`` é decodificado pelo
Starlette e quebraria a rota.

Organização (as tarefas 3.2 a 3.4 acrescentam nas seções marcadas, sem mudar as de cima):

1. Constantes e tipos literais.
2. Normalização e classificação de consulta.
3. DTOs de resposta.
4. Catálogo e índice (``LinhaEmpenho``, ``CatalogoProcessos``, ``construir_catalogo``): tarefa 3.2.
5. Busca (``buscar``): tarefa 3.3.
6. Financeiro, cabeçalho, página de empenhos, seções sob demanda e avisos: tarefa 3.4.
"""

from __future__ import annotations

import heapq
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Final, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.services.dashboard import (
    Dinheiro,
    ErroConsultaDashboard,
    ErroDadosDashboard,
    Percentual,
    _dinheiro,
    _percentual,
)
from smdhc_etl.utils.lgpd import mascarar_nome_credor, mascarar_texto

__all__ = [
    "ANO_PRIMEIRO_OBJETO",
    "LIMITE_BUSCA_MAXIMO",
    "LIMITE_BUSCA_PADRAO",
    "LIMITE_CONTRATOS",
    "LIMITE_EMPENHOS_MAXIMO",
    "LIMITE_EMPENHOS_PADRAO",
    "LIMITE_SECAO",
    "LIMITE_VALOR_CONTRATO_PLAUSIVEL",
    "MIN_CARACTERES_BUSCA",
    "MOTIVO_SECAO_INDISPONIVEL",
    "SEM_PROCESSO",
    "CabecalhoProcesso",
    "CatalogoInfo",
    "CatalogoProcessos",
    "CompromissoProcesso",
    "ConsultaClassificada",
    "ContratoProcesso",
    "Correspondencia",
    "CredorProcesso",
    "EmpenhoProcesso",
    "ItemBuscaProcesso",
    "LinhaEmpenho",
    "LiquidacaoProcesso",
    "OrgaoProcesso",
    "PaginaEmpenhos",
    "ProcessoIndexado",
    "ReservaProcesso",
    "RespostaBuscaProcessos",
    "RespostaProcessoSei",
    "ResumoAno",
    "ResumoFinanceiro",
    "RotuloCodigo",
    "SecaoBase",
    "SecaoCompromissos",
    "SecaoContratos",
    "SecaoLiquidacoes",
    "SecaoReservas",
    "SituacaoEmpenho",
    "TipoConsulta",
    "buscar",
    "classificar_consulta",
    "construir_catalogo",
    "empenhado_liquido_da_linha",
    "formatar_numero_sei",
    "liquidado_da_linha",
    "mapear_compromissos",
    "mapear_contratos",
    "mapear_liquidacoes",
    "mapear_reservas",
    "montar_avisos",
    "montar_cabecalho",
    "montar_empenho",
    "normalizar_busca",
    "normalizar_processo",
    "paginar_empenhos",
    "pago_da_linha",
    "resumir_financeiro",
    "secao_compromissos_indisponivel",
    "secao_contratos_indisponivel",
    "secao_liquidacoes_indisponivel",
    "secao_reservas_indisponivel",
    "situacao_empenho",
    "somar_valor_contratos",
    "valor_atual_contrato",
    "variantes_processo",
]

# --- 1. Constantes e tipos literais ---------------------------------------------------------

type Correspondencia = Literal["numero_exato", "numero_parcial", "credor", "objeto", "recentes"]
type SituacaoEmpenho = Literal["anulado", "pago", "pago_parcial", "liquidado", "empenhado"]
type TipoConsulta = Literal["vazia", "numero", "texto"]

SEM_PROCESSO: Final = "000000000000"
"""``cod_processo`` sentinela de "sem processo" (514 empenhos de um só credor, hoje)."""

LIMITE_VALOR_CONTRATO_PLAUSIVEL: Final = Decimal("1E10")
"""Teto de ``valor_atual`` de contrato (R$ 10 bi); acima disso o valor é suspeito."""

MIN_CARACTERES_BUSCA: Final = 3
"""Mínimo de dígitos (busca por número) ou de caracteres (busca por texto)."""

LIMITE_BUSCA_PADRAO: Final = 8
LIMITE_BUSCA_MAXIMO: Final = 50
LIMITE_EMPENHOS_PADRAO: Final = 200
LIMITE_EMPENHOS_MAXIMO: Final = 500
LIMITE_SECAO: Final = 200
"""Teto de linhas de liquidações e de compromissos a pagar por resposta."""
LIMITE_CONTRATOS: Final = 50

_TAMANHO_NUMERO_SEI: Final = 16
_SEPARADORES_NUMERO: Final = re.compile(r"[.\-/\s]")
_SO_DIGITOS_ASCII: Final = re.compile(r"[0-9]+")
_CONSULTA_NUMERICA: Final = re.compile(r"[0-9.\-/\s]+")

_DTO: Final = ConfigDict(strict=True, frozen=True, extra="forbid")


# --- 2. Normalização e classificação de consulta --------------------------------------------


def normalizar_processo(texto: str) -> str | None:
    """Os 16 dígitos do número SEI, ou ``None``.

    Aceita o número formatado (``6074.2026/0004731-7``) ou só dígitos, com ``. - /`` e espaços em
    qualquer posição. Qualquer outra coisa (letras, 12 dígitos, 17 dígitos) devolve ``None``.
    """
    digitos = _SEPARADORES_NUMERO.sub("", texto)
    if len(digitos) == _TAMANHO_NUMERO_SEI and _SO_DIGITOS_ASCII.fullmatch(digitos):
        return digitos
    return None


def formatar_numero_sei(cod16: str) -> str:
    """``NNNN.NNNN/NNNNNNN-N`` a partir dos 16 dígitos."""
    if len(cod16) != _TAMANHO_NUMERO_SEI or not _SO_DIGITOS_ASCII.fullmatch(cod16):
        raise ValueError(f"Número SEI precisa ter 16 dígitos: {cod16!r}")
    return f"{cod16[:4]}.{cod16[4:8]}/{cod16[8:15]}-{cod16[15]}"


def variantes_processo(cod16: str) -> tuple[str, str]:
    """``(dígitos, formatado)``: as duas formas que as views usam para o mesmo processo."""
    return cod16, formatar_numero_sei(cod16)


def normalizar_busca(texto: str) -> str:
    """Minúsculas, sem acento e com espaços colapsados, para comparar texto de busca."""
    decomposto = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


@dataclass(frozen=True, slots=True)
class ConsultaClassificada:
    """``q`` já classificada.

    ``digitos`` só vale em ``numero`` e ``texto_normalizado`` só em ``texto``; no outro caso, vêm
    vazios.
    """

    tipo: TipoConsulta
    digitos: str = ""
    texto_normalizado: str = ""


def _erro_consulta_curta(detalhe: str, tipo: str) -> ErroConsultaDashboard:
    return ErroConsultaDashboard(
        detalhe,
        [{"loc": ["query", "q"], "msg": detalhe, "type": f"value_error.{tipo}"}],
    )


def classificar_consulta(q: str | None) -> ConsultaClassificada:
    """Classifica o parâmetro ``q`` da busca.

    - ``None`` ou só espaços: ``vazia`` (devolve os processos mais recentes, decisão D8).
    - Só dígitos e separadores (``. - / `` e espaço): ``numero``, com 3 dígitos ou mais.
    - Qualquer outra coisa: ``texto``, com 3 caracteres ou mais depois de normalizado.

    Consulta mais curta que o mínimo levanta ``ErroConsultaDashboard`` (a API responde 422).
    """
    if q is None or not q.strip():
        return ConsultaClassificada("vazia")

    if _CONSULTA_NUMERICA.fullmatch(q):
        digitos = _SEPARADORES_NUMERO.sub("", q)
        if len(digitos) < MIN_CARACTERES_BUSCA:
            raise _erro_consulta_curta(
                f"A busca por número exige pelo menos {MIN_CARACTERES_BUSCA} dígitos.",
                "consulta_numero_curta",
            )
        return ConsultaClassificada("numero", digitos=digitos)

    texto = normalizar_busca(q)
    if len(texto) < MIN_CARACTERES_BUSCA:
        raise _erro_consulta_curta(
            f"A busca por texto exige pelo menos {MIN_CARACTERES_BUSCA} caracteres.",
            "consulta_texto_curta",
        )
    return ConsultaClassificada("texto", texto_normalizado=texto)


# --- 3. DTOs de resposta --------------------------------------------------------------------


class CatalogoInfo(BaseModel):
    """Estado do snapshot em memória que serve a busca e o resumo."""

    model_config = _DTO

    total_processos: int = Field(description="Processos de 16 dígitos (3.154 hoje).")
    total_empenhos: int = Field(description="Empenhos dos processos, sem os 'sem processo'.")
    empenhos_sem_processo: int = Field(
        description="Empenhos com cod_processo sem 16 dígitos (000000000000); fora das contas."
    )
    carregado_em: datetime
    ttl_s: float


class ItemBuscaProcesso(BaseModel):
    """Um processo na lista da busca."""

    model_config = _DTO

    cod_processo: str = Field(description="16 dígitos.")
    numero_sei: str = Field(description="NNNN.NNNN/NNNNNNN-N.")
    correspondencia: Correspondencia
    desc_orgao: str | None = Field(description="Órgão com maior empenhado.")
    quantidade_orgaos: int
    credor_exibicao: str | None = Field(description="Credor com maior empenhado.")
    cnpj_credor: str | None
    quantidade_credores: int
    objeto: str | None = Field(description="Objeto do empenho mais recente que tem objeto.")
    anos_empenho: list[int] = Field(description="Decrescente.")
    quantidade_empenhos: int
    empenhado_liquido: Dinheiro


class RespostaBuscaProcessos(BaseModel):
    """Resposta de ``GET /v1/dashboard/processos``."""

    model_config = _DTO

    consulta: str | None
    itens: list[ItemBuscaProcesso]
    total: int = Field(description="Processos que casam, não só os devolvidos.")
    limite: int
    catalogo: CatalogoInfo


class OrgaoProcesso(BaseModel):
    """Órgão de um processo, com o empenhado líquido dele."""

    model_config = _DTO

    cod_orgao: str | None
    desc_orgao: str | None
    empenhado_liquido: Dinheiro


class CredorProcesso(BaseModel):
    """Credor de um processo, com o empenhado líquido dele."""

    model_config = _DTO

    credor_exibicao: str | None
    cnpj_credor: str | None
    empenhado_liquido: Dinheiro


class RotuloCodigo(BaseModel):
    """Código e descrição (projeto/atividade, elemento de despesa)."""

    model_config = _DTO

    codigo: str | None
    descricao: str | None


class ResumoAno(BaseModel):
    """Totais de um ano de empenho do processo."""

    model_config = _DTO

    ano_empenho: int
    quantidade_empenhos: int
    total_empenhado: Dinheiro
    empenhado_liquido: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro


class CabecalhoProcesso(BaseModel):
    """Identificação do processo. Listas limitadas, com a contagem total ao lado."""

    model_config = _DTO

    cod_processo: str
    numero_sei: str
    orgaos: list[OrgaoProcesso] = Field(description="Até 5, por empenhado decrescente.")
    total_orgaos: int
    unidades: list[str] = Field(description="Até 5.")
    credores: list[CredorProcesso] = Field(description="Até 20.")
    total_credores: int
    objetos: list[str] = Field(description="Até 5; vazio antes de 2026 (a fonte não preenche).")
    projetos_atividades: list[RotuloCodigo] = Field(description="Até 20.")
    elementos: list[RotuloCodigo] = Field(description="Até 20.")
    politicas: list[str] = Field(description="Até 20.")
    anos_empenho: list[ResumoAno] = Field(description="Um item por ano, decrescente.")


class ResumoFinanceiro(BaseModel):
    """Financeiro do processo inteiro (todos os anos)."""

    model_config = _DTO

    valor_contrato: Dinheiro | None = Field(description="Null sem contrato plausível.")
    total_empenhado: Dinheiro
    anulado: Dinheiro
    empenhado_liquido: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    pressao: Dinheiro | None = Field(description="valor_contrato - empenhado_liquido.")
    saldo_a_pagar: Dinheiro = Field(description="empenhado_liquido - pago; pode ser negativo.")
    percentual_pago: Percentual | None = Field(description="pago / empenhado_liquido.")
    percentual_empenhado_contrato: Percentual | None
    percentual_liquidado_empenhado: Percentual | None
    percentual_anulado: Percentual | None = Field(description="anulado / total_empenhado.")
    regras: dict[str, str] = Field(description="Texto da fórmula de cada campo.")


class EmpenhoProcesso(BaseModel):
    """Uma nota de empenho do processo."""

    model_config = _DTO

    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    num_reserva: int | None
    credor_exibicao: str | None
    cnpj_credor: str | None
    origem: str
    total_empenhado: Dinheiro
    anulado: Dinheiro
    empenhado_liquido: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    liquidado_restos: Dinheiro | None
    pago_restos: Dinheiro | None
    situacao: SituacaoEmpenho


class PaginaEmpenhos(BaseModel):
    """Página de empenhos de um ano."""

    model_config = _DTO

    ano_empenho: int
    total: int
    limite: int
    deslocamento: int
    itens: list[EmpenhoProcesso]


class ReservaProcesso(BaseModel):
    """Reserva de dotação ligada ao processo (``vw_reserva_atual``)."""

    model_config = _DTO

    ano_reserva: int | None
    cod_reserva_sof: int | None
    data_efetivacao: date | None
    desc_projeto_atividade: str | None
    vl_reservado: Dinheiro | None
    vl_cancelado_reserva: Dinheiro | None
    vl_empenhado: Dinheiro | None
    vl_saldo_reserva: Dinheiro | None
    historico_reserva: str | None = Field(description="Texto da fonte, com CPF mascarado.")


class LiquidacaoProcesso(BaseModel):
    """Liquidação do ano selecionado (``vw_liquidacao``). Não é totalizada (decisão D7)."""

    model_config = _DTO

    ano_empenho: int | None
    cod_empenho: int | None
    cod_liquidacao: int | None
    data_movimento: date | None
    data_pagamento: date | None
    valor_movimento: Dinheiro | None = Field(description="val_transacao da fonte.")
    val_estorno_movimento: Dinheiro | None
    vl_liquido: Dinheiro | None = Field(description="Só a origem PAINEL preenche.")
    credor_exibicao: str | None
    cnpj_credor: str | None
    origem: str | None


class CompromissoProcesso(BaseModel):
    """Compromisso a pagar do ano selecionado (``vw_compromisso_pagar_atual``)."""

    model_config = _DTO

    ano_empenho: int | None
    cod_empenho: int | None
    numero_documento: str | None
    numero_sei: str | None = Field(
        description="Documento SEI do compromisso (5 a 10 dígitos); não é o número do processo."
    )
    tipo_documento: str | None
    data_emissao: date | None
    data_vencimento: date | None
    val_documento: Dinheiro | None
    val_cancelado: Dinheiro | None
    val_pago: Dinheiro | None
    val_em_aberto: Dinheiro | None
    credor_exibicao: str | None
    cnpj_credor: str | None


class ContratoProcesso(BaseModel):
    """Contrato do processo (``vw_contrato_atual``)."""

    model_config = _DTO

    nk_contrato: str
    numero_original_contrato: str | None
    ano_contrato: int | None
    desc_orgao: str | None
    objeto: str | None = Field(
        description="Texto da view, sem máscara de CPF (falso positivo com Renavam)."
    )
    data_assinatura: date | None
    data_inicio_vigencia: date | None
    data_fim_vigencia: date | None
    valor_principal: Dinheiro | None
    valor_aditamentos: Dinheiro | None
    valor_reajustes: Dinheiro | None
    valor_anulacao: Dinheiro | None
    valor_atual: Dinheiro | None = Field(
        description="principal + aditamentos + reajustes - anulação."
    )
    valor_suspeito: bool = Field(
        description="Verdadeiro quando valor_atual passa do teto de plausibilidade."
    )


class SecaoBase(BaseModel):
    """Campos comuns das seções lidas sob demanda.

    Se a consulta da seção falha, ``disponivel`` é falso e ``motivo_indisponivel`` traz um texto
    fixo (nunca a mensagem da exceção). O restante da resposta sai normal.
    """

    model_config = _DTO

    disponivel: bool
    motivo_indisponivel: str | None
    total: int
    truncado: bool = Field(description="Verdadeiro quando total > len(itens).")


class SecaoReservas(SecaoBase):
    itens: list[ReservaProcesso]


class SecaoLiquidacoes(SecaoBase):
    itens: list[LiquidacaoProcesso]


class SecaoCompromissos(SecaoBase):
    itens: list[CompromissoProcesso]
    soma_val_em_aberto: Dinheiro | None


class SecaoContratos(SecaoBase):
    itens: list[ContratoProcesso]
    quantidade_suspeitos: int


class RespostaProcessoSei(BaseModel):
    """Resposta de ``GET /v1/dashboard/processos/{cod_processo}``."""

    model_config = _DTO

    processo: CabecalhoProcesso
    ano_selecionado: int
    resumo: ResumoFinanceiro
    empenhos: PaginaEmpenhos
    reservas: SecaoReservas
    liquidacoes: SecaoLiquidacoes
    compromissos_a_pagar: SecaoCompromissos
    contratos: SecaoContratos
    avisos: list[str]
    catalogo: CatalogoInfo


# --- 4. Catálogo e índice (tarefa 3.2) -------------------------------------------------------

_ZERO: Final = Decimal(0)
_SEPARADOR_TEXTO_BUSCA: Final = "\n"
"""Separa os nomes dentro de ``texto_credor`` e ``texto_objeto``. ``normalizar_busca`` colapsa
``\\n`` em espaço, então uma consulta nunca casa através de dois nomes."""


class LinhaEmpenho(NamedTuple):
    """Uma linha de ``vw_empenho_atual`` guardada no catálogo (não sai pela API).

    Os campos são, na mesma ordem, as 25 colunas de ``COLUNAS_CATALOGO_EMPENHO``. Os textos já
    passaram pela máscara de CPF e as strings repetidas são internadas. ``NamedTuple`` pesa menos
    que um objeto com ``__dict__``: são 44 mil linhas por snapshot.

    ``is_emenda_parlamentar`` filtra o Recorte_Emendas da Rota_Empenhos_Emendas
    (``services/dashboard_emendas.recorte_emendas``); nenhum DTO de Processo SEI ou de Fornecedores
    a expõe. Nas linhas de ``linhas_sem_processo``, ``cod_processo`` mantém o
    valor bruto (``"000000000000"``).
    """

    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    num_reserva: int | None
    cod_processo: str
    cod_origem_dado: str | None
    cod_orgao: str | None
    desc_orgao: str | None
    desc_unidade: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    desc_politica: str | None
    is_emenda_parlamentar: bool
    cnpj_credor: str | None
    credor_exibicao: str | None
    objeto: str | None
    val_total_empenhado: Decimal
    val_anulado_empenho: Decimal
    val_empenhado_liquido: Decimal | None
    val_liquidado: Decimal
    val_liquidado_restos: Decimal | None
    val_pago_exercicio: Decimal
    val_pago_restos: Decimal | None

    @property
    def origem(self) -> str | None:
        """``"PAINEL"`` ou ``"SOF_API"`` (coluna ``cod_origem_dado``)."""
        return self.cod_origem_dado


def empenhado_liquido_da_linha(linha: LinhaEmpenho) -> Decimal:
    """Empenhado líquido de um empenho (decisão D6).

    Usa ``val_empenhado_liquido`` quando a view o traz. A coluna é nula nos empenhos do PAINEL, e
    nesse caso vale ``val_total_empenhado - val_anulado_empenho``.
    """
    if linha.val_empenhado_liquido is not None:
        return linha.val_empenhado_liquido
    return linha.val_total_empenhado - linha.val_anulado_empenho


@dataclass(frozen=True, slots=True)
class ProcessoIndexado:
    """Cabeçalho pré-calculado de um processo, mais os textos de busca.

    ``texto_credor`` e ``texto_objeto`` nascem da máscara de CPF e depois passam por
    ``normalizar_busca``, com um nome por linha (``\\n``). Por isso buscar os dígitos de um CPF não
    encontra nada. O órgão e o credor principais são os de maior empenhado líquido (empate pelo
    menor código, para a escolha não depender da ordem das linhas).
    """

    cod_processo: str
    anos_empenho: tuple[int, ...]
    quantidade_empenhos: int
    empenhado_liquido: Decimal
    ultima_emissao: date | None
    desc_orgao: str | None
    quantidade_orgaos: int
    credor_exibicao: str | None
    cnpj_credor: str | None
    quantidade_credores: int
    objeto: str | None
    texto_credor: str
    texto_objeto: str


@dataclass(frozen=True, slots=True)
class CatalogoProcessos:
    """Snapshot imutável da carga de ``vw_empenho_atual``.

    ``total_empenhos`` conta só os empenhos dos processos de 16 dígitos. As demais linhas ficam em
    ``linhas_sem_processo`` e nenhuma é descartada: ``total_empenhos`` mais o tamanho de
    ``linhas_sem_processo`` é o número de linhas lidas. O mapeamento é somente leitura.
    """

    linhas_por_processo: Mapping[str, tuple[LinhaEmpenho, ...]]
    linhas_sem_processo: tuple[LinhaEmpenho, ...]
    indice: tuple[ProcessoIndexado, ...]
    total_empenhos: int
    carregado_em: datetime

    @property
    def total_processos(self) -> int:
        return len(self.indice)

    @property
    def empenhos_sem_processo(self) -> int:
        return len(self.linhas_sem_processo)


def _internar(valor: object) -> str | None:
    return None if valor is None else sys.intern(str(valor))


def _decimal_opcional(valor: object) -> Decimal | None:
    """``Decimal`` finito do banco; ``NULL`` continua ``None``."""
    if valor is None:
        return None
    if isinstance(valor, Decimal):
        if not valor.is_finite():
            raise ErroDadosDashboard("Valor monetário não finito (NaN ou Infinity) na fonte.")
        return valor
    if isinstance(valor, int) and not isinstance(valor, bool):
        return Decimal(valor)
    raise ErroIntegridadeInterna(f"Valor monetário com tipo inesperado: {type(valor).__name__}.")


def _decimal_obrigatorio(valor: object) -> Decimal:
    """Como ``_decimal_opcional``, com ``NULL`` valendo zero."""
    resultado = _decimal_opcional(valor)
    return _ZERO if resultado is None else resultado


def _texto_sem_cpf(texto: str | None) -> str | None:
    """Máscara de CPF de texto livre da fonte (igual a ``mascarar_json`` sobre uma ``str``)."""
    return None if texto is None else mascarar_texto(texto)


class _Memos:
    """Memoriza máscara e normalização por valor de entrada.

    Os mesmos nomes de credor e as mesmas descrições se repetem em milhares de linhas, então cada
    texto distinto passa pela máscara (regex) uma vez só e as linhas compartilham a mesma ``str``.
    """

    def __init__(self) -> None:
        self._credor: dict[str | None, str | None] = {}
        self._texto: dict[str | None, str | None] = {}
        self._busca: dict[str, str] = {}

    @staticmethod
    def _memoizar(
        memo: dict[str | None, str | None],
        valor: object,
        funcao: Callable[[str | None], str | None],
    ) -> str | None:
        chave = None if valor is None else str(valor)
        if chave not in memo:
            memo[chave] = _internar(funcao(chave))
        return memo[chave]

    def credor(self, valor: object) -> str | None:
        return self._memoizar(self._credor, valor, mascarar_nome_credor)

    def texto(self, valor: object) -> str | None:
        return self._memoizar(self._texto, valor, _texto_sem_cpf)

    def busca(self, texto: str) -> str:
        if texto not in self._busca:
            self._busca[texto] = normalizar_busca(texto)
        return self._busca[texto]


def _montar_linha(bruta: Mapping[str, Any], memos: _Memos, cod_processo: str) -> LinhaEmpenho:
    num_reserva = bruta["num_reserva"]
    return LinhaEmpenho(
        ano_empenho=int(bruta["ano_empenho"]),
        cod_empenho=int(bruta["cod_empenho"]),
        data_emissao=bruta["data_emissao"],
        num_reserva=None if num_reserva is None else int(num_reserva),
        cod_processo=sys.intern(cod_processo),
        cod_origem_dado=_internar(bruta["cod_origem_dado"]),
        cod_orgao=_internar(bruta["cod_orgao"]),
        desc_orgao=memos.texto(bruta["desc_orgao"]),
        desc_unidade=memos.texto(bruta["desc_unidade"]),
        cod_projeto_atividade=_internar(bruta["cod_projeto_atividade"]),
        desc_projeto_atividade=memos.texto(bruta["desc_projeto_atividade"]),
        cod_elemento=_internar(bruta["cod_elemento"]),
        desc_elemento=memos.texto(bruta["desc_elemento"]),
        desc_politica=memos.texto(bruta["desc_politica"]),
        is_emenda_parlamentar=bruta["is_emenda_parlamentar"] is True,
        cnpj_credor=_internar(bruta["cnpj_credor"]),
        credor_exibicao=memos.credor(bruta["credor_exibicao"]),
        objeto=memos.texto(bruta["objeto"]),
        val_total_empenhado=_decimal_obrigatorio(bruta["val_total_empenhado"]),
        val_anulado_empenho=_decimal_obrigatorio(bruta["val_anulado_empenho"]),
        val_empenhado_liquido=_decimal_opcional(bruta["val_empenhado_liquido"]),
        val_liquidado=_decimal_obrigatorio(bruta["val_liquidado"]),
        val_liquidado_restos=_decimal_opcional(bruta["val_liquidado_restos"]),
        val_pago_exercicio=_decimal_obrigatorio(bruta["val_pago_exercicio"]),
        val_pago_restos=_decimal_opcional(bruta["val_pago_restos"]),
    )


def _principal(somas: Mapping[str, Decimal]) -> str | None:
    """Chave de maior soma; empate pelo menor texto (independe da ordem das linhas)."""
    if not somas:
        return None
    return min(somas, key=lambda chave: (-somas[chave], chave))


def _indexar(
    cod_processo: str, linhas: tuple[LinhaEmpenho, ...], memos: _Memos
) -> ProcessoIndexado:
    por_orgao: dict[str, Decimal] = defaultdict(Decimal)
    nome_orgao: dict[str, str] = {}
    por_credor: dict[str, Decimal] = defaultdict(Decimal)
    nome_credor: dict[str, str] = {}
    cnpj_credor: dict[str, str | None] = {}
    nomes_busca_credor: set[str] = set()
    nomes_busca_objeto: set[str] = set()
    anos: set[int] = set()
    total = _ZERO
    ultima_emissao: date | None = None
    ordem_objeto: tuple[date, int, int] | None = None
    objeto_recente: str | None = None

    for linha in linhas:
        liquido = empenhado_liquido_da_linha(linha)
        total += liquido
        anos.add(linha.ano_empenho)
        if linha.data_emissao is not None and (
            ultima_emissao is None or linha.data_emissao > ultima_emissao
        ):
            ultima_emissao = linha.data_emissao

        chave_orgao = linha.cod_orgao if linha.cod_orgao is not None else linha.desc_orgao
        if chave_orgao is not None:
            por_orgao[chave_orgao] += liquido
            if linha.desc_orgao is not None:
                atual = nome_orgao.get(chave_orgao)
                nome_orgao[chave_orgao] = (
                    linha.desc_orgao if atual is None else min(atual, linha.desc_orgao)
                )

        chave_credor = linha.cnpj_credor if linha.cnpj_credor is not None else linha.credor_exibicao
        if chave_credor is not None:
            por_credor[chave_credor] += liquido
            cnpj_credor.setdefault(chave_credor, linha.cnpj_credor)
            if linha.credor_exibicao is not None:
                atual = nome_credor.get(chave_credor)
                nome_credor[chave_credor] = (
                    linha.credor_exibicao if atual is None else min(atual, linha.credor_exibicao)
                )
        if linha.credor_exibicao:
            nomes_busca_credor.add(memos.busca(linha.credor_exibicao))

        if linha.objeto and linha.objeto.strip():
            nomes_busca_objeto.add(memos.busca(linha.objeto))
            ordem = (linha.data_emissao or date.min, linha.ano_empenho, linha.cod_empenho)
            if ordem_objeto is None or ordem > ordem_objeto:
                ordem_objeto = ordem
                objeto_recente = linha.objeto

    orgao = _principal(por_orgao)
    credor = _principal(por_credor)
    return ProcessoIndexado(
        cod_processo=cod_processo,
        anos_empenho=tuple(sorted(anos, reverse=True)),
        quantidade_empenhos=len(linhas),
        empenhado_liquido=total,
        ultima_emissao=ultima_emissao,
        desc_orgao=None if orgao is None else nome_orgao.get(orgao),
        quantidade_orgaos=len(por_orgao),
        credor_exibicao=None if credor is None else nome_credor.get(credor),
        cnpj_credor=None if credor is None else cnpj_credor.get(credor),
        quantidade_credores=len(por_credor),
        objeto=objeto_recente,
        texto_credor=_SEPARADOR_TEXTO_BUSCA.join(sorted(nomes_busca_credor)),
        texto_objeto=_SEPARADOR_TEXTO_BUSCA.join(sorted(nomes_busca_objeto)),
    )


def construir_catalogo(
    linhas: Iterable[Mapping[str, Any]], *, carregado_em: datetime
) -> CatalogoProcessos:
    """Monta o snapshot a partir das linhas de ``consulta_empenhos_catalogo``.

    - A máscara de CPF roda aqui, uma vez: ``mascarar_nome_credor`` em ``credor_exibicao`` e
      ``mascarar_texto`` em ``objeto`` do empenho e nas ``desc_*``. O índice de busca nasce das
      strings já mascaradas.
    - ``cod_processo`` com 16 dígitos (formatado ou não) agrupa em ``linhas_por_processo`` e entra
      no índice. Qualquer outro valor (hoje só ``000000000000``) vai para ``linhas_sem_processo``,
      que não entra na busca, no detalhe nem em ``total_processos`` (decisão D1).
    - Nenhuma linha é descartada.
    """
    memos = _Memos()
    por_processo: dict[str, list[LinhaEmpenho]] = defaultdict(list)
    sem_processo: list[LinhaEmpenho] = []

    for bruta in linhas:
        bruto = bruta["cod_processo"]
        cod = None if bruto is None else normalizar_processo(str(bruto))
        if cod is None:
            sem_processo.append(_montar_linha(bruta, memos, "" if bruto is None else str(bruto)))
        else:
            por_processo[cod].append(_montar_linha(bruta, memos, cod))

    agrupadas = {cod: tuple(ls) for cod, ls in sorted(por_processo.items())}
    indice = tuple(_indexar(cod, ls, memos) for cod, ls in agrupadas.items())
    return CatalogoProcessos(
        linhas_por_processo=MappingProxyType(agrupadas),
        linhas_sem_processo=tuple(sem_processo),
        indice=indice,
        total_empenhos=sum(len(ls) for ls in agrupadas.values()),
        carregado_em=carregado_em,
    )


# --- 5. Busca (tarefa 3.3) -------------------------------------------------------------------

_CAMADAS: Final[tuple[Correspondencia, ...]] = (
    "numero_exato",
    "numero_parcial",
    "credor",
    "objeto",
    "recentes",
)
_CAMADA_NUMERO_EXATO: Final = 0
_CAMADA_NUMERO_PARCIAL: Final = 1
_CAMADA_CREDOR: Final = 2
_CAMADA_OBJETO: Final = 3
_CAMADA_RECENTES: Final = 4

type _Candidato = tuple[int, int, str, ProcessoIndexado]
"""``(camada, -ordinal da última emissão, cod_processo, processo)``. Ordenar a tupla dá a ordem da
busca; ``cod_processo`` é único, então o processo nunca entra na comparação."""


def _ordem_emissao(processo: ProcessoIndexado) -> int:
    emissao = processo.ultima_emissao
    return -emissao.toordinal() if emissao else 0


def _candidatos(catalogo: CatalogoProcessos, consulta: ConsultaClassificada) -> list[_Candidato]:
    """Processos que casam, cada um na primeira camada que casa.

    Roda a cada requisição sobre ~3 mil processos, então só monta a tupla de ordenação de quem casa.
    """
    indice = catalogo.indice
    if consulta.tipo == "vazia":
        return [(_CAMADA_RECENTES, _ordem_emissao(p), p.cod_processo, p) for p in indice]

    candidatos: list[_Candidato] = []
    adicionar = candidatos.append
    if consulta.tipo == "numero":
        digitos = consulta.digitos
        for processo in indice:
            cod = processo.cod_processo
            if digitos in cod:
                camada = _CAMADA_NUMERO_EXATO if cod == digitos else _CAMADA_NUMERO_PARCIAL
                adicionar((camada, _ordem_emissao(processo), cod, processo))
    else:
        texto = consulta.texto_normalizado
        for processo in indice:
            if texto in processo.texto_credor:
                camada = _CAMADA_CREDOR
            elif texto in processo.texto_objeto:
                camada = _CAMADA_OBJETO
            else:
                continue
            adicionar((camada, _ordem_emissao(processo), processo.cod_processo, processo))
    return candidatos


def _montar_item(candidato: _Candidato) -> ItemBuscaProcesso:
    camada, _, cod, processo = candidato
    return ItemBuscaProcesso(
        cod_processo=cod,
        numero_sei=formatar_numero_sei(cod),
        correspondencia=_CAMADAS[camada],
        desc_orgao=processo.desc_orgao,
        quantidade_orgaos=processo.quantidade_orgaos,
        credor_exibicao=processo.credor_exibicao,
        cnpj_credor=processo.cnpj_credor,
        quantidade_credores=processo.quantidade_credores,
        objeto=processo.objeto,
        anos_empenho=list(processo.anos_empenho),
        quantidade_empenhos=processo.quantidade_empenhos,
        empenhado_liquido=_dinheiro(processo.empenhado_liquido),
    )


def buscar(
    catalogo: CatalogoProcessos, consulta: ConsultaClassificada, limite: int
) -> tuple[list[ItemBuscaProcesso], int]:
    """Busca processos no catálogo e devolve ``(itens, total)``.

    - ``vazia``: todos os processos, na camada ``recentes`` (decisão D8).
    - ``numero``: ``numero_exato`` (o código inteiro) e ``numero_parcial`` (os dígitos aparecem em
      qualquer posição do código).
    - ``texto``: ``credor`` e depois ``objeto``, por substring do texto normalizado. O objeto só
      existe nos empenhos de 2026 (decisão D10).

    Cada processo aparece uma vez, na primeira camada que casa. A ordem é: camada, emissão mais
    recente, ``cod_processo``. ``total`` conta todos os processos que casam, e ``itens`` tem no
    máximo ``limite``. Quem chama monta ``RespostaBuscaProcessos`` e ``CatalogoInfo`` (o ``ttl_s``
    é do serviço). A função não altera o catálogo.
    """
    if limite < 1:
        raise ValueError(f"limite precisa ser positivo: {limite}")
    candidatos = _candidatos(catalogo, consulta)
    # nsmallest evita ordenar tudo: com 3 mil processos e limite pequeno, é a parte mais barata.
    escolhidos = heapq.nsmallest(limite, candidatos)
    return [_montar_item(c) for c in escolhidos], len(candidatos)


# --- 6. Financeiro (tarefa 3.4) --------------------------------------------------------------

ANO_PRIMEIRO_OBJETO: Final = 2026
"""Primeiro ano em que a fonte (origem PAINEL) preenche ``objeto`` nos empenhos."""

MOTIVO_SECAO_INDISPONIVEL: Final = "Seção indisponível no momento. Tente novamente."
"""Texto fixo de ``motivo_indisponivel``: nunca a mensagem da exceção, que pode trazer SQL."""

_MAX_ORGAOS: Final = 5
_MAX_UNIDADES: Final = 5
_MAX_CREDORES: Final = 20
_MAX_OBJETOS: Final = 5
_MAX_ROTULOS: Final = 20

_REGRAS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "total_empenhado": "Soma de val_total_empenhado dos empenhos do processo (valor bruto).",
        "anulado": "Soma de val_anulado_empenho.",
        "empenhado_liquido": (
            "Soma, por empenho, de val_empenhado_liquido; quando a coluna é nula (empenhos do "
            "PAINEL), vale total empenhado menos anulado."
        ),
        "liquidado": "Soma de val_liquidado mais val_liquidado_restos (restos nulos valem zero).",
        "pago": "Soma de val_pago_exercicio mais val_pago_restos (restos nulos valem zero).",
        "valor_contrato": (
            "Soma do valor atual dos contratos do processo, em que valor atual é principal mais "
            "aditamentos mais reajustes menos anulação. Contratos acima de R$ 10 bilhões são "
            "dado inválido da fonte e ficam de fora."
        ),
        "pressao": "Valor do contrato menos empenhado líquido. Vazio quando não há contrato.",
        "saldo_a_pagar": (
            "Empenhado líquido menos pago. Pode ser negativo: na fonte SOF o pago pode passar do "
            "liquidado."
        ),
        "percentual_pago": "Pago dividido pelo empenhado líquido.",
        "percentual_empenhado_contrato": "Empenhado líquido dividido pelo valor do contrato.",
        "percentual_liquidado_empenhado": "Liquidado dividido pelo empenhado líquido.",
        "percentual_anulado": "Anulado dividido pelo total empenhado.",
    }
)

# --- 6.1 Totais por empenho e situação da nota ------------------------------------------------


def liquidado_da_linha(linha: LinhaEmpenho) -> Decimal:
    """``val_liquidado`` mais ``val_liquidado_restos`` (nulo vale zero)."""
    restos = linha.val_liquidado_restos
    return linha.val_liquidado + (_ZERO if restos is None else restos)


def pago_da_linha(linha: LinhaEmpenho) -> Decimal:
    """``val_pago_exercicio`` mais ``val_pago_restos`` (nulo vale zero)."""
    restos = linha.val_pago_restos
    return linha.val_pago_exercicio + (_ZERO if restos is None else restos)


class _Totais(NamedTuple):
    total: Decimal
    anulado: Decimal
    liquido: Decimal
    liquidado: Decimal
    pago: Decimal


def _totalizar(linhas: Iterable[LinhaEmpenho]) -> _Totais:
    total = anulado = liquido = liquidado = pago = _ZERO
    for linha in linhas:
        total += linha.val_total_empenhado
        anulado += linha.val_anulado_empenho
        liquido += empenhado_liquido_da_linha(linha)
        liquidado += liquidado_da_linha(linha)
        pago += pago_da_linha(linha)
    return _Totais(total, anulado, liquido, liquidado, pago)


def situacao_empenho(linha: LinhaEmpenho) -> SituacaoEmpenho:
    """Situação da nota; a coluna ``situacao`` da view é sempre nula.

    - ``anulado``: empenhado líquido zero ou negativo e total empenhado positivo.
    - ``pago``: pago maior ou igual ao empenhado líquido, que é positivo.
    - ``pago_parcial``: pago positivo e menor que o empenhado líquido.
    - ``liquidado``: nada pago e liquidado positivo.
    - ``empenhado``: o restante.
    """
    liquido = empenhado_liquido_da_linha(linha)
    pago = pago_da_linha(linha)
    if liquido <= _ZERO and linha.val_total_empenhado > _ZERO:
        return "anulado"
    if liquido > _ZERO and pago >= liquido:
        return "pago"
    if liquido > _ZERO and pago > _ZERO:
        return "pago_parcial"
    if pago == _ZERO and liquidado_da_linha(linha) > _ZERO:
        return "liquidado"
    return "empenhado"


# --- 6.2 Resumo financeiro --------------------------------------------------------------------


def resumir_financeiro(
    linhas: Sequence[LinhaEmpenho],
    contratos: SecaoContratos,
    *,
    soma_valor_contratos: Decimal | None = None,
) -> ResumoFinanceiro:
    """Resumo do processo inteiro (todos os anos), só com ``Decimal``.

    ``linhas`` são todos os empenhos do processo (não vazia). ``valor_contrato`` é a soma do valor
    atual dos contratos plausíveis e fica ``None`` sem contrato plausível ou com a seção
    indisponível. Quando o processo tem mais contratos que a página (``contratos.truncado``), quem
    chama passa em ``soma_valor_contratos`` a soma da consulta inteira (``soma_valor_contratos``
    de ``somar_valor_contratos``); sem ela, a soma sai dos itens da seção.
    """
    if not linhas:
        raise ValueError("resumir_financeiro exige ao menos um empenho.")
    t = _totalizar(linhas)

    valor_contrato: Decimal | None = None
    if contratos.disponivel:
        if soma_valor_contratos is not None:
            valor_contrato = soma_valor_contratos
        else:
            plausiveis = [
                Decimal(c.valor_atual)
                for c in contratos.itens
                if not c.valor_suspeito and c.valor_atual is not None
            ]
            if plausiveis:
                valor_contrato = sum(plausiveis, _ZERO)

    return ResumoFinanceiro(
        valor_contrato=None if valor_contrato is None else _dinheiro(valor_contrato),
        total_empenhado=_dinheiro(t.total),
        anulado=_dinheiro(t.anulado),
        empenhado_liquido=_dinheiro(t.liquido),
        liquidado=_dinheiro(t.liquidado),
        pago=_dinheiro(t.pago),
        pressao=None if valor_contrato is None else _dinheiro(valor_contrato - t.liquido),
        saldo_a_pagar=_dinheiro(t.liquido - t.pago),
        percentual_pago=_percentual(t.pago, t.liquido),
        percentual_empenhado_contrato=(
            None if valor_contrato is None else _percentual(t.liquido, valor_contrato)
        ),
        percentual_liquidado_empenhado=_percentual(t.liquidado, t.liquido),
        percentual_anulado=_percentual(t.anulado, t.total),
        regras=dict(_REGRAS),
    )


# --- 6.3 Cabeçalho, empenhos e página ---------------------------------------------------------


def _resumo_ano(ano: int, linhas: Sequence[LinhaEmpenho]) -> ResumoAno:
    t = _totalizar(linhas)
    return ResumoAno(
        ano_empenho=ano,
        quantidade_empenhos=len(linhas),
        total_empenhado=_dinheiro(t.total),
        empenhado_liquido=_dinheiro(t.liquido),
        liquidado=_dinheiro(t.liquidado),
        pago=_dinheiro(t.pago),
    )


def _rotulos(pares: Iterable[tuple[str | None, str | None]]) -> list[RotuloCodigo]:
    """Códigos distintos (ou a descrição, quando não há código), por código, até o teto."""
    descricao: dict[str, tuple[str | None, str | None]] = {}
    for codigo, texto in pares:
        chave = codigo if codigo is not None else texto
        if chave is None:
            continue
        atual = descricao.get(chave)
        if atual is None or (texto is not None and (atual[1] is None or texto < atual[1])):
            descricao[chave] = (codigo, texto)
    escolhidos = [descricao[chave] for chave in sorted(descricao)][:_MAX_ROTULOS]
    return [RotuloCodigo(codigo=cod, descricao=txt) for cod, txt in escolhidos]


def montar_cabecalho(cod_processo: str, linhas: Sequence[LinhaEmpenho]) -> CabecalhoProcesso:
    """Cabeçalho do processo com listas limitadas e a contagem total ao lado.

    Órgãos, unidades e credores saem por empenhado líquido decrescente (empate pelo menor texto).
    Objetos saem do empenho mais recente para o mais antigo. Projetos/atividades, elementos e
    políticas saem por código. ``linhas`` são todos os empenhos do processo.
    """
    por_orgao: dict[str, Decimal] = defaultdict(Decimal)
    orgao: dict[str, tuple[str | None, str | None]] = {}
    por_unidade: dict[str, Decimal] = defaultdict(Decimal)
    por_credor: dict[str, Decimal] = defaultdict(Decimal)
    credor: dict[str, tuple[str | None, str | None]] = {}
    por_ano: dict[int, list[LinhaEmpenho]] = defaultdict(list)

    for linha in linhas:
        liquido = empenhado_liquido_da_linha(linha)
        por_ano[linha.ano_empenho].append(linha)

        chave_orgao = linha.cod_orgao if linha.cod_orgao is not None else linha.desc_orgao
        if chave_orgao is not None:
            por_orgao[chave_orgao] += liquido
            anterior = orgao.get(chave_orgao)
            if anterior is None or (
                linha.desc_orgao is not None
                and (anterior[1] is None or linha.desc_orgao < anterior[1])
            ):
                orgao[chave_orgao] = (linha.cod_orgao, linha.desc_orgao)

        if linha.desc_unidade is not None:
            por_unidade[linha.desc_unidade] += liquido

        chave_credor = linha.cnpj_credor if linha.cnpj_credor is not None else linha.credor_exibicao
        if chave_credor is not None:
            por_credor[chave_credor] += liquido
            anterior_c = credor.get(chave_credor)
            if anterior_c is None or (
                linha.credor_exibicao is not None
                and (anterior_c[0] is None or linha.credor_exibicao < anterior_c[0])
            ):
                credor[chave_credor] = (linha.credor_exibicao, linha.cnpj_credor)

    def _por_valor(somas: Mapping[str, Decimal], maximo: int) -> list[str]:
        return sorted(somas, key=lambda chave: (-somas[chave], chave))[:maximo]

    com_objeto = sorted(
        (linha for linha in linhas if linha.objeto is not None and linha.objeto.strip()),
        key=lambda linha: (linha.data_emissao or date.min, linha.ano_empenho, linha.cod_empenho),
        reverse=True,
    )
    objetos: list[str] = []
    for linha in com_objeto:
        if linha.objeto is not None and linha.objeto not in objetos:
            objetos.append(linha.objeto)
        if len(objetos) == _MAX_OBJETOS:
            break

    return CabecalhoProcesso(
        cod_processo=cod_processo,
        numero_sei=formatar_numero_sei(cod_processo),
        orgaos=[
            OrgaoProcesso(
                cod_orgao=orgao[chave][0],
                desc_orgao=orgao[chave][1],
                empenhado_liquido=_dinheiro(por_orgao[chave]),
            )
            for chave in _por_valor(por_orgao, _MAX_ORGAOS)
        ],
        total_orgaos=len(por_orgao),
        unidades=_por_valor(por_unidade, _MAX_UNIDADES),
        credores=[
            CredorProcesso(
                credor_exibicao=credor[chave][0],
                cnpj_credor=credor[chave][1],
                empenhado_liquido=_dinheiro(por_credor[chave]),
            )
            for chave in _por_valor(por_credor, _MAX_CREDORES)
        ],
        total_credores=len(por_credor),
        objetos=objetos,
        projetos_atividades=_rotulos(
            (linha.cod_projeto_atividade, linha.desc_projeto_atividade) for linha in linhas
        ),
        elementos=_rotulos((linha.cod_elemento, linha.desc_elemento) for linha in linhas),
        politicas=sorted({linha.desc_politica for linha in linhas if linha.desc_politica})[
            :_MAX_ROTULOS
        ],
        anos_empenho=[_resumo_ano(ano, por_ano[ano]) for ano in sorted(por_ano, reverse=True)],
    )


def montar_empenho(linha: LinhaEmpenho) -> EmpenhoProcesso:
    """Uma nota de empenho no formato da resposta."""
    return EmpenhoProcesso(
        ano_empenho=linha.ano_empenho,
        cod_empenho=linha.cod_empenho,
        data_emissao=linha.data_emissao,
        cod_projeto_atividade=linha.cod_projeto_atividade,
        desc_projeto_atividade=linha.desc_projeto_atividade,
        cod_elemento=linha.cod_elemento,
        desc_elemento=linha.desc_elemento,
        num_reserva=linha.num_reserva,
        credor_exibicao=linha.credor_exibicao,
        cnpj_credor=linha.cnpj_credor,
        origem=linha.cod_origem_dado or "",
        total_empenhado=_dinheiro(linha.val_total_empenhado),
        anulado=_dinheiro(linha.val_anulado_empenho),
        empenhado_liquido=_dinheiro(empenhado_liquido_da_linha(linha)),
        liquidado=_dinheiro(liquidado_da_linha(linha)),
        pago=_dinheiro(pago_da_linha(linha)),
        liquidado_restos=(
            None if linha.val_liquidado_restos is None else _dinheiro(linha.val_liquidado_restos)
        ),
        pago_restos=None if linha.val_pago_restos is None else _dinheiro(linha.val_pago_restos),
        situacao=situacao_empenho(linha),
    )


def paginar_empenhos(
    linhas: Sequence[LinhaEmpenho], *, ano_empenho: int, limite: int, deslocamento: int
) -> PaginaEmpenhos:
    """Página dos empenhos de ``ano_empenho``, por ``data_emissao`` e ``cod_empenho`` decrescentes.

    Empenho sem data de emissão vai para o fim. ``total`` conta todos os empenhos do ano.
    """
    if limite < 1:
        raise ValueError(f"limite precisa ser positivo: {limite}")
    if deslocamento < 0:
        raise ValueError(f"deslocamento não pode ser negativo: {deslocamento}")
    do_ano = sorted(
        (linha for linha in linhas if linha.ano_empenho == ano_empenho),
        key=lambda linha: (linha.data_emissao or date.min, linha.cod_empenho),
        reverse=True,
    )
    return PaginaEmpenhos(
        ano_empenho=ano_empenho,
        total=len(do_ano),
        limite=limite,
        deslocamento=deslocamento,
        itens=[montar_empenho(linha) for linha in do_ano[deslocamento : deslocamento + limite]],
    )


# --- 6.4 Seções lidas sob demanda -------------------------------------------------------------


def _dinheiro_opcional(valor: object) -> str | None:
    numero = _decimal_opcional(valor)
    return None if numero is None else _dinheiro(numero)


def _inteiro_opcional(valor: object) -> int | None:
    return None if valor is None else int(str(valor))


def _texto_opcional(valor: object) -> str | None:
    return None if valor is None else str(valor)


def _total_janela(linhas: Sequence[Mapping[str, Any]], quantidade: int) -> int:
    """``total`` da coluna de janela (a consulta inteira); sem ela, o que veio."""
    if linhas and linhas[0].get("total") is not None:
        return max(int(linhas[0]["total"]), quantidade)
    return quantidade


def secao_reservas_indisponivel() -> SecaoReservas:
    return SecaoReservas(
        disponivel=False,
        motivo_indisponivel=MOTIVO_SECAO_INDISPONIVEL,
        total=0,
        truncado=False,
        itens=[],
    )


def secao_liquidacoes_indisponivel() -> SecaoLiquidacoes:
    return SecaoLiquidacoes(
        disponivel=False,
        motivo_indisponivel=MOTIVO_SECAO_INDISPONIVEL,
        total=0,
        truncado=False,
        itens=[],
    )


def secao_compromissos_indisponivel() -> SecaoCompromissos:
    return SecaoCompromissos(
        disponivel=False,
        motivo_indisponivel=MOTIVO_SECAO_INDISPONIVEL,
        total=0,
        truncado=False,
        itens=[],
        soma_val_em_aberto=None,
    )


def secao_contratos_indisponivel() -> SecaoContratos:
    return SecaoContratos(
        disponivel=False,
        motivo_indisponivel=MOTIVO_SECAO_INDISPONIVEL,
        total=0,
        truncado=False,
        itens=[],
        quantidade_suspeitos=0,
    )


def mapear_reservas(linhas: Sequence[Mapping[str, Any]]) -> SecaoReservas:
    """Reservas de ``vw_reserva_atual``. ``historico_reserva`` e a descrição do PA saem sem CPF."""
    itens = [
        ReservaProcesso(
            ano_reserva=_inteiro_opcional(linha["ano_reserva"]),
            cod_reserva_sof=_inteiro_opcional(linha["cod_reserva_sof"]),
            data_efetivacao=linha["data_efetivacao"],
            desc_projeto_atividade=_texto_sem_cpf(_texto_opcional(linha["desc_projeto_atividade"])),
            vl_reservado=_dinheiro_opcional(linha["vl_reservado"]),
            vl_cancelado_reserva=_dinheiro_opcional(linha["vl_cancelado_reserva"]),
            vl_empenhado=_dinheiro_opcional(linha["vl_empenhado"]),
            vl_saldo_reserva=_dinheiro_opcional(linha["vl_saldo_reserva"]),
            historico_reserva=_texto_sem_cpf(_texto_opcional(linha["historico_reserva"])),
        )
        for linha in linhas
    ]
    return SecaoReservas(
        disponivel=True,
        motivo_indisponivel=None,
        total=len(itens),
        truncado=False,
        itens=itens,
    )


def mapear_liquidacoes(linhas: Sequence[Mapping[str, Any]]) -> SecaoLiquidacoes:
    """Liquidações de ``vw_liquidacao``. Nada é somado (decisão D7)."""
    itens = [
        LiquidacaoProcesso(
            ano_empenho=_inteiro_opcional(linha["ano_empenho"]),
            cod_empenho=_inteiro_opcional(linha["cod_empenho"]),
            cod_liquidacao=_inteiro_opcional(linha["cod_liquidacao"]),
            data_movimento=linha["data_movimento"],
            data_pagamento=linha["data_pagamento"],
            valor_movimento=_dinheiro_opcional(linha["val_transacao"]),
            val_estorno_movimento=_dinheiro_opcional(linha["val_estorno_movimento"]),
            vl_liquido=_dinheiro_opcional(linha["vl_liquido"]),
            credor_exibicao=mascarar_nome_credor(_texto_opcional(linha["credor_exibicao"])),
            cnpj_credor=_texto_opcional(linha["cnpj_credor"]),
            origem=_texto_opcional(linha["cod_origem_dado"]),
        )
        for linha in linhas
    ]
    total = _total_janela(linhas, len(itens))
    return SecaoLiquidacoes(
        disponivel=True,
        motivo_indisponivel=None,
        total=total,
        truncado=total > len(itens),
        itens=itens,
    )


def mapear_compromissos(linhas: Sequence[Mapping[str, Any]]) -> SecaoCompromissos:
    """Compromissos a pagar de ``vw_compromisso_pagar_atual``.

    ``numero_documento`` e ``numero_sei`` (documento SEI do compromisso) saem como a fonte entrega.
    """
    itens = [
        CompromissoProcesso(
            ano_empenho=_inteiro_opcional(linha["ano_empenho"]),
            cod_empenho=_inteiro_opcional(linha["cod_empenho"]),
            numero_documento=_texto_opcional(linha["numero_documento"]),
            numero_sei=_texto_opcional(linha["numero_sei"]),
            tipo_documento=_texto_opcional(linha["tipo_documento"]),
            data_emissao=linha["data_emissao"],
            data_vencimento=linha["data_vencimento"],
            val_documento=_dinheiro_opcional(linha["val_documento"]),
            val_cancelado=_dinheiro_opcional(linha["val_cancelado"]),
            val_pago=_dinheiro_opcional(linha["val_pago"]),
            val_em_aberto=_dinheiro_opcional(linha["val_em_aberto"]),
            credor_exibicao=mascarar_nome_credor(_texto_opcional(linha["credor_exibicao"])),
            cnpj_credor=_texto_opcional(linha["cnpj_credor"]),
        )
        for linha in linhas
    ]
    total = _total_janela(linhas, len(itens))
    soma = linhas[0].get("soma_val_em_aberto") if linhas else None
    return SecaoCompromissos(
        disponivel=True,
        motivo_indisponivel=None,
        total=total,
        truncado=total > len(itens),
        itens=itens,
        soma_val_em_aberto=_dinheiro_opcional(soma),
    )


def valor_atual_contrato(linha: Mapping[str, Any]) -> Decimal:
    """``principal + aditamentos + reajustes - anulação`` (decisão D5), com nulo valendo zero."""
    return (
        _decimal_obrigatorio(linha["valor_principal"])
        + _decimal_obrigatorio(linha["valor_aditamentos"])
        + _decimal_obrigatorio(linha["valor_reajustes"])
        - _decimal_obrigatorio(linha["valor_anulacao"])
    )


def mapear_contratos(linhas: Sequence[Mapping[str, Any]]) -> SecaoContratos:
    """Contratos de ``vw_contrato_atual``.

    ``objeto`` sai exatamente como a view o entrega, sem máscara de CPF: o campo traz Renavam e
    número de processo de 11 dígitos, que passam na conta do CPF (ver design, Security
    Considerations). Os demais textos (``desc_orgao``) continuam mascarados. ``valor_suspeito`` vale
    quando ``valor_atual`` passa de ``LIMITE_VALOR_CONTRATO_PLAUSIVEL``.
    """
    itens: list[ContratoProcesso] = []
    for linha in linhas:
        valor_atual = valor_atual_contrato(linha)
        itens.append(
            ContratoProcesso(
                nk_contrato=str(linha["nk_contrato"]),
                numero_original_contrato=_texto_opcional(linha["numero_original_contrato"]),
                ano_contrato=_inteiro_opcional(linha["ano_contrato"]),
                desc_orgao=_texto_sem_cpf(_texto_opcional(linha["desc_orgao"])),
                objeto=_texto_opcional(linha["objeto"]),
                data_assinatura=linha["data_assinatura"],
                data_inicio_vigencia=linha["data_inicio_vigencia"],
                data_fim_vigencia=linha["data_fim_vigencia"],
                valor_principal=_dinheiro_opcional(linha["valor_principal"]),
                valor_aditamentos=_dinheiro_opcional(linha["valor_aditamentos"]),
                valor_reajustes=_dinheiro_opcional(linha["valor_reajustes"]),
                valor_anulacao=_dinheiro_opcional(linha["valor_anulacao"]),
                valor_atual=_dinheiro(valor_atual),
                valor_suspeito=valor_atual > LIMITE_VALOR_CONTRATO_PLAUSIVEL,
            )
        )
    total = _total_janela(linhas, len(itens))
    suspeitos = (
        int(linhas[0]["qtd_suspeitos"])
        if linhas and linhas[0].get("qtd_suspeitos") is not None
        else sum(1 for c in itens if c.valor_suspeito)
    )
    return SecaoContratos(
        disponivel=True,
        motivo_indisponivel=None,
        total=total,
        truncado=total > len(itens),
        itens=itens,
        quantidade_suspeitos=suspeitos,
    )


def somar_valor_contratos(linhas: Sequence[Mapping[str, Any]]) -> Decimal | None:
    """``soma_valor`` de janela da consulta de contratos: todos os contratos plausíveis do processo.

    ``None`` sem linhas ou quando nenhum contrato é plausível. Serve de ``soma_valor_contratos`` a
    ``resumir_financeiro`` quando a seção de contratos foi truncada.
    """
    if not linhas or linhas[0].get("soma_valor") is None:
        return None
    return _decimal_opcional(linhas[0]["soma_valor"])


# --- 6.5 Avisos -------------------------------------------------------------------------------


def montar_avisos(
    *,
    linhas: Sequence[LinhaEmpenho],
    ano_selecionado: int,
    resumo: ResumoFinanceiro,
    empenhos: PaginaEmpenhos,
    liquidacoes: SecaoLiquidacoes,
    compromissos: SecaoCompromissos,
    contratos: SecaoContratos,
) -> list[str]:
    """Avisos que a tela mostra junto da resposta.

    - Saldo a pagar negativo (decisão D11): o sinal é mantido e explicado.
    - Objeto ausente: a fonte só o preenche a partir de 2026.
    - Truncamento de empenhos, liquidações, compromissos e contratos.
    - Contratos com valor acima do teto de plausibilidade, que ficam fora do valor do contrato.
    """
    avisos: list[str] = []
    if Decimal(resumo.saldo_a_pagar) < _ZERO:
        avisos.append(
            "O saldo a pagar é negativo: o valor pago passa do empenhado líquido do processo. "
            "O sinal foi mantido como a fonte entrega."
        )
    if ano_selecionado < ANO_PRIMEIRO_OBJETO and any(
        linha.ano_empenho == ano_selecionado and not (linha.objeto and linha.objeto.strip())
        for linha in linhas
    ):
        avisos.append(
            f"Objeto não informado pela fonte nos empenhos anteriores a {ANO_PRIMEIRO_OBJETO}."
        )
    if empenhos.total > empenhos.deslocamento + len(empenhos.itens):
        avisos.append(
            f"Empenhos de {empenhos.ano_empenho}: {len(empenhos.itens)} exibidos de "
            f"{empenhos.total} (use a paginação)."
        )
    secoes: tuple[tuple[str, SecaoBase, int], ...] = (
        ("Liquidações", liquidacoes, len(liquidacoes.itens)),
        ("Compromissos a pagar", compromissos, len(compromissos.itens)),
        ("Contratos", contratos, len(contratos.itens)),
    )
    for nome, secao, exibidos in secoes:
        if secao.truncado:
            avisos.append(f"{nome}: {exibidos} exibidos de {secao.total}.")
    if contratos.quantidade_suspeitos > 0:
        avisos.append(
            f"{contratos.quantidade_suspeitos} contrato(s) com valor acima de R$ 10 bilhões "
            "(dado inválido da fonte) ficaram fora do valor do contrato."
        )
    return avisos
