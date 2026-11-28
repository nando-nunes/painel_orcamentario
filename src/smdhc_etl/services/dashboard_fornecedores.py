"""Núcleo puro da tela Fornecedores: constantes, tipos literais e DTOs.

Este módulo não faz I/O. Ele reaproveita o snapshot da etapa 6 (``CatalogoProcessos``, com
``LinhaEmpenho``) em vez de carregar ``vw_empenho_atual`` uma segunda vez: a lista agrupa as mesmas
linhas por ``cnpj_credor`` em vez de por ``cod_processo``. Dinheiro sai como texto com 2 casas
(``"1234.50"``), com o tipo ``Dinheiro`` do serviço da Visão Executiva. Nomes de credor vêm só de
``LinhaEmpenho.credor_exibicao``, que já passou pela máscara de CPF na construção do catálogo.

``services/dashboard.py`` só importa este módulo sob ``TYPE_CHECKING`` e, em execução, dentro dos
métodos que o usam, como já faz com ``dashboard_processos``. Este módulo importa os dois no nível do
módulo; um import de ``dashboard.py`` aqui, fora de ``TYPE_CHECKING``, criaria um ciclo.

Organização:
1. Constantes e tipos literais.
2. DTOs da lista de fornecedores.
3. DTOs do detalhe de um fornecedor.
4. Chaves de agrupamento, selo da folha e classificação da busca.
5. Agregação por credor e montagem do ``ItemFornecedor``.
6. Recorte, filtros, tags, anos, totais, paginação e montagem da resposta da lista.
7. Detalhe do fornecedor: cabeçalho, resumo, distribuição por órgão e empenhos.
8. Contratos do fornecedor: vigência, valor e seção.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.services.dashboard import Dinheiro, ErroConsultaDashboard, _dinheiro
from smdhc_etl.services.dashboard_processos import (
    LIMITE_VALOR_CONTRATO_PLAUSIVEL,
    MIN_CARACTERES_BUSCA,
    MOTIVO_SECAO_INDISPONIVEL,
    CatalogoInfo,
    CatalogoProcessos,
    LinhaEmpenho,
    SecaoBase,
    _inteiro_opcional,
    _texto_opcional,
    _total_janela,
    empenhado_liquido_da_linha,
    liquidado_da_linha,
    normalizar_busca,
    pago_da_linha,
    valor_atual_contrato,
)
from smdhc_etl.utils.lgpd import mascarar_texto

__all__ = [
    "CNPJ_FOLHA_PAGAMENTO",
    "COD_ELEMENTO_NAO_INFORMADO",
    "DESC_ELEMENTO_NAO_INFORMADO",
    "DESC_ORGAO_NAO_INFORMADO",
    "LIMITE_CONTRATOS_FORNECEDOR",
    "LIMITE_EMPENHOS_FORNECEDOR_MAXIMO",
    "LIMITE_EMPENHOS_FORNECEDOR_PADRAO",
    "LIMITE_LISTA_MAXIMO",
    "LIMITE_LISTA_PADRAO",
    "LIMITE_VALOR_CONTRATO_PLAUSIVEL",
    "MIN_CARACTERES_BUSCA",
    "MOTIVO_SECAO_INDISPONIVEL",
    "NOME_GRUPO_PESSOA_FISICA",
    "PREFIXO_FOLHA_PAGAMENTO",
    "CabecalhoFornecedor",
    "CatalogoInfo",
    "CatalogoProcessos",
    "ConsultaClassificadaFornecedor",
    "ContratoFornecedor",
    "EmpenhoFornecedor",
    "ErroConsultaDashboard",
    "ItemFornecedor",
    "LinhaEmpenho",
    "OrgaoFornecedor",
    "PaginaEmpenhosFornecedor",
    "RespostaDetalheFornecedor",
    "RespostaListaFornecedores",
    "ResumoFornecedor",
    "SecaoBase",
    "SecaoContratosFornecedor",
    "SituacaoVigencia",
    "TagElemento",
    "TipoConsultaFornecedor",
    "TotaisLista",
    "agregar_fornecedores",
    "anos_disponiveis",
    "aplicar_busca",
    "chave_credor",
    "chave_elemento",
    "classificar_busca_fornecedor",
    "dias_restantes_contrato",
    "eh_folha_pagamento",
    "empenhado_liquido_da_linha",
    "filtrar_por_ano",
    "filtrar_por_elemento",
    "linhas_do_cnpj",
    "liquidado_da_linha",
    "manter_apenas_pagos",
    "mapear_contratos_fornecedor",
    "montar_cabecalho_fornecedor",
    "montar_empenho_fornecedor",
    "montar_item",
    "montar_lista_fornecedores",
    "montar_por_orgao",
    "montar_resumo_fornecedor",
    "montar_tags",
    "montar_totais",
    "normalizar_busca",
    "ordenar_empenhos_fornecedor",
    "ordenar_fornecedores",
    "paginar_empenhos_fornecedor",
    "pago_da_linha",
    "secao_contratos_fornecedor_indisponivel",
    "situacao_vigencia_contrato",
    "todas_as_linhas",
    "valor_atual_contrato",
]

# --- 1. Constantes e tipos literais ---------------------------------------------------------

type TipoConsultaFornecedor = Literal["nenhuma", "nome", "cnpj", "cnpj_vazio"]
"""Classificação de ``q``. ``cnpj_vazio``: 11 dígitos ou mais de 14, que responde 200 vazio."""
type SituacaoVigencia = Literal["vigente", "encerrado", "sem_data"]

CNPJ_FOLHA_PAGAMENTO: Final = "00000000999962"
"""CNPJ que a base usa para a folha de pagamento."""
PREFIXO_FOLHA_PAGAMENTO: Final = "folha de pagamento"
"""Início do nome da folha, já na forma de ``normalizar_busca`` (minúsculas, sem acento)."""
NOME_GRUPO_PESSOA_FISICA: Final = "Pessoa física (CPF protegido)"
"""``nome`` do único item que reúne os empenhos sem CNPJ de 14 dígitos."""
COD_ELEMENTO_NAO_INFORMADO: Final = "-1"
"""``cod_elemento`` da tag das linhas sem elemento de despesa."""
DESC_ELEMENTO_NAO_INFORMADO: Final = "Elemento não informado"
"""``desc_elemento`` da tag ``"-1"`` quando nenhuma linha dela traz descrição."""
DESC_ORGAO_NAO_INFORMADO: Final = "Órgão não informado"
"""``desc_orgao`` do único elemento de ``por_orgao`` que reúne as linhas sem ``cod_orgao``."""

LIMITE_LISTA_PADRAO: Final = 20
LIMITE_LISTA_MAXIMO: Final = 100
LIMITE_EMPENHOS_FORNECEDOR_PADRAO: Final = 50
LIMITE_EMPENHOS_FORNECEDOR_MAXIMO: Final = 500
LIMITE_CONTRATOS_FORNECEDOR: Final = 100
"""Teto de contratos por resposta de detalhe."""

_ZERO: Final = Decimal(0)
_DIGITOS_CNPJ: Final = 14
_DIGITOS_CPF: Final = 11
_CNPJ_VALIDO: Final = re.compile(r"[0-9]{14}")
_SEPARADORES_NUMERO: Final = re.compile(r"[.\-/\s]")
_CONSULTA_NUMERICA: Final = re.compile(r"[0-9.\-/\s]+")
"""``q`` só com dígitos, ponto, hífen, barra e espaço: busca por CNPJ (o resto é busca por nome)."""

_DTO: Final = ConfigDict(strict=True, frozen=True, extra="forbid")


# --- 2. DTOs da lista de fornecedores -------------------------------------------------------


class TagElemento(BaseModel):
    """Um elemento de despesa do Recorte_Ano, com a contagem de empenhos."""

    model_config = _DTO

    cod_elemento: str = Field(description='"-1" quando a linha não tem cod_elemento.')
    desc_elemento: str
    quantidade_empenhos: int = Field(description="Número de linhas do Recorte_Ano.")


class TotaisLista(BaseModel):
    """Totais da Lista_Filtrada inteira, sem efeito de ``limite`` e ``deslocamento``."""

    model_config = _DTO

    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int
    quantidade_credores: int = Field(description="Igual ao total da resposta.")


class ItemFornecedor(BaseModel):
    """Um credor agregado (ou o grupo de pessoa física) na lista."""

    model_config = _DTO

    cnpj: str | None = Field(description="Nulo só no grupo de pessoa física.")
    nome: str
    pessoa_fisica: bool
    folha_pagamento: bool
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int
    orgao_principal: str | None = Field(description="Órgão da linha de maior empenhado líquido.")
    quantidade_orgaos: int
    politica_principal: str | None
    projeto_atividade_principal: str | None
    objeto_principal: str | None


class RespostaListaFornecedores(BaseModel):
    """Resposta de ``GET /v1/dashboard/fornecedores``."""

    model_config = _DTO

    itens: list[ItemFornecedor]
    total: int = Field(description="Itens da Lista_Filtrada inteira, não só da página.")
    limite: int
    deslocamento: int
    tags: list[TagElemento] = Field(description="Só do Recorte_Ano; ignora q, elemento e pagos.")
    totais: TotaisLista
    anos_disponiveis: list[int] = Field(description="Decrescente; independe dos filtros.")
    catalogo: CatalogoInfo = Field(description="Idêntico ao de /v1/dashboard/processos.")


# --- 3. DTOs do detalhe de um fornecedor ----------------------------------------------------


class CabecalhoFornecedor(BaseModel):
    """Identificação do fornecedor no detalhe."""

    model_config = _DTO

    cnpj: str
    nome: str
    folha_pagamento: bool
    ano_empenho: int | None = Field(description="Nulo quando o filtro não é informado.")


class ResumoFornecedor(BaseModel):
    """Financeiro do fornecedor no Recorte_Ano."""

    model_config = _DTO

    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class OrgaoFornecedor(BaseModel):
    """Parte do financeiro do fornecedor empenhada por um órgão."""

    model_config = _DTO

    cod_orgao: str | None
    desc_orgao: str = Field(description='"Órgão não informado" quando cod_orgao é nulo.')
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class EmpenhoFornecedor(BaseModel):
    """Uma nota de empenho do fornecedor."""

    model_config = _DTO

    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    cod_processo: str
    desc_orgao: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    objeto: str | None
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro


class PaginaEmpenhosFornecedor(BaseModel):
    """Página de empenhos do fornecedor, com paginação independente da lista."""

    model_config = _DTO

    itens: list[EmpenhoFornecedor]
    total: int = Field(description="Igual a resumo.quantidade_empenhos.")
    limite: int
    deslocamento: int


class ContratoFornecedor(BaseModel):
    """Contrato em que o CNPJ aparece (``vw_contrato_atual``).

    Sem ``cnpjs_credores`` nem ``credores_pessoa_juridica``: a coluna só filtra a consulta.
    """

    model_config = _DTO

    nk_contrato: str
    numero_original_contrato: str | None
    ano_contrato: int | None
    cod_processo: str | None
    desc_orgao: str | None = Field(description="Mascarado por mascarar_texto.")
    objeto: str | None = Field(description="Sem máscara, igual à etapa 6.")
    data_assinatura: date | None
    data_inicio_vigencia: date | None
    data_fim_vigencia: date | None
    valor_atual: Dinheiro | None = Field(
        description="principal + aditamentos + reajustes - anulação."
    )
    valor_suspeito: bool = Field(
        description="Verdadeiro quando valor_atual passa do teto de plausibilidade."
    )
    situacao_vigencia: SituacaoVigencia
    dias_restantes: int | None = Field(
        description="Dias até data_fim_vigencia; negativo se encerrado; nulo sem data."
    )


class SecaoContratosFornecedor(SecaoBase):
    """Contratos do fornecedor, lidos sob demanda e independentes de ``ano_empenho``."""

    data_referencia: date = Field(description="Data corrente em America/Sao_Paulo.")
    quantidade_suspeitos: int
    itens: list[ContratoFornecedor]


class RespostaDetalheFornecedor(BaseModel):
    """Resposta de ``GET /v1/dashboard/fornecedores/{cnpj}``."""

    model_config = _DTO

    cabecalho: CabecalhoFornecedor
    resumo: ResumoFornecedor
    por_orgao: list[OrgaoFornecedor]
    contratos: SecaoContratosFornecedor
    empenhos: PaginaEmpenhosFornecedor
    catalogo: CatalogoInfo


# --- 4. Chaves de agrupamento, selo da folha e classificação da busca -----------------------


def chave_credor(linha: LinhaEmpenho) -> str | None:
    """CNPJ da linha quando tem exatamente 14 dígitos numéricos; senão ``None``.

    ``None`` (``cnpj_credor`` nulo, vazio ou com outro tamanho) manda a linha para o
    Grupo_Pessoa_Fisica.
    """
    cnpj = linha.cnpj_credor
    if cnpj is not None and _CNPJ_VALIDO.fullmatch(cnpj):
        return cnpj
    return None


def chave_elemento(linha: LinhaEmpenho) -> str:
    """``cod_elemento`` da linha, ou ``"-1"`` (``COD_ELEMENTO_NAO_INFORMADO``) quando é nulo."""
    if linha.cod_elemento is None:
        return COD_ELEMENTO_NAO_INFORMADO
    return linha.cod_elemento


def todas_as_linhas(catalogo: CatalogoProcessos) -> Iterator[LinhaEmpenho]:
    """Todas as linhas do snapshot: as dos processos de 16 dígitos e as ``sem_processo``."""
    for linhas in catalogo.linhas_por_processo.values():
        yield from linhas
    yield from catalogo.linhas_sem_processo


def eh_folha_pagamento(cnpj: str | None, nome: str) -> bool:
    """Selo da folha: CNPJ ``00000000999962`` ou nome que começa com "folha de pagamento".

    O nome passa por ``normalizar_busca`` (minúsculas, sem acento, espaços colapsados) antes da
    comparação. O selo é só apresentação e não altera valores, ordem nem contagens.
    """
    if cnpj == CNPJ_FOLHA_PAGAMENTO:
        return True
    return normalizar_busca(nome).startswith(PREFIXO_FOLHA_PAGAMENTO)


@dataclass(frozen=True, slots=True)
class ConsultaClassificadaFornecedor:
    """``q`` já classificada.

    ``digitos`` só vale em ``cnpj`` e ``texto_normalizado`` só vale em ``nome``; nos demais tipos
    vêm vazios. Em ``cnpj_vazio`` os dígitos não são guardados: a busca nunca casa, e o valor
    pode ser um CPF.
    """

    tipo: TipoConsultaFornecedor
    digitos: str = ""
    texto_normalizado: str = ""


def _erro_consulta_curta(detalhe: str, tipo: str) -> ErroConsultaDashboard:
    return ErroConsultaDashboard(
        detalhe,
        [{"loc": ["query", "q"], "msg": detalhe, "type": f"value_error.{tipo}"}],
    )


def classificar_busca_fornecedor(q: str | None) -> ConsultaClassificadaFornecedor:
    """Classifica o parâmetro ``q`` da lista de fornecedores.

    - ``None`` ou só espaços: ``nenhuma`` (sem filtro de busca).
    - Só dígitos, ponto, hífen, barra e espaço: busca por CNPJ. Com 11 dígitos exatos ou mais de
      14, é ``cnpj_vazio`` (a API responde 200 com lista vazia, sem tocar no cache); nos demais
      casos, ``cnpj``, com os dígitos de ``q``.
    - Qualquer outra coisa: ``nome``, com 3 caracteres ou mais depois de normalizado.

    Consulta mais curta que o mínimo (menos de 3 dígitos, ou menos de 3 caracteres normalizados)
    levanta ``ErroConsultaDashboard`` (a API responde 422). A classificação não lê o cache.
    """
    if q is None or not q.strip():
        return ConsultaClassificadaFornecedor("nenhuma")

    if _CONSULTA_NUMERICA.fullmatch(q):
        digitos = _SEPARADORES_NUMERO.sub("", q)
        if len(digitos) < MIN_CARACTERES_BUSCA:
            raise _erro_consulta_curta(
                f"A busca por CNPJ exige pelo menos {MIN_CARACTERES_BUSCA} dígitos.",
                "consulta_cnpj_curta",
            )
        if len(digitos) == _DIGITOS_CPF or len(digitos) > _DIGITOS_CNPJ:
            return ConsultaClassificadaFornecedor("cnpj_vazio")
        return ConsultaClassificadaFornecedor("cnpj", digitos=digitos)

    texto = normalizar_busca(q)
    if len(texto) < MIN_CARACTERES_BUSCA:
        raise _erro_consulta_curta(
            f"A busca por nome exige pelo menos {MIN_CARACTERES_BUSCA} caracteres.",
            "consulta_nome_curta",
        )
    return ConsultaClassificadaFornecedor("nome", texto_normalizado=texto)


# --- 5. Agregação por credor e montagem do ItemFornecedor -----------------------------------

type _NuloPorUltimo = tuple[bool, str]
type _ChaveDesempate = tuple[
    _NuloPorUltimo, _NuloPorUltimo, _NuloPorUltimo, _NuloPorUltimo, int, int
]
type _ChaveOrdem = tuple[Decimal, str, bool, str]


def _nulo_por_ultimo(texto: str | None) -> _NuloPorUltimo:
    """Chave que ordena os textos em ordem crescente e põe o nulo depois de todos."""
    return (texto is None, "" if texto is None else texto)


def _chave_desempate(linha: LinhaEmpenho) -> _ChaveDesempate:
    """Desempate da linha principal: menor ``cod_orgao``, ``cod_projeto_atividade``,
    ``cod_elemento``, ``objeto``, ``ano_empenho`` e ``cod_empenho``, nesta ordem e com nulos por
    último."""
    return (
        _nulo_por_ultimo(linha.cod_orgao),
        _nulo_por_ultimo(linha.cod_projeto_atividade),
        _nulo_por_ultimo(linha.cod_elemento),
        _nulo_por_ultimo(linha.objeto),
        linha.ano_empenho,
        linha.cod_empenho,
    )


def _chave_orgao(linha: LinhaEmpenho) -> str | None:
    """``cod_orgao``, ou ``desc_orgao`` quando o código é nulo (``None`` se os dois são nulos)."""
    return linha.cod_orgao if linha.cod_orgao is not None else linha.desc_orgao


@dataclass(slots=True)
class _AgregadorFornecedor:
    """Acumula as linhas de um credor (ou do Grupo_Pessoa_Fisica). Não sai pela API.

    - ``liquido``, ``liquidado`` e ``pago``: somas em ``Decimal`` das Regras_Dinheiro.
    - ``por_nome``: soma do empenhado líquido por ``credor_exibicao`` (nomes nulos ou em branco
      ficam de fora).
    - ``orgaos``: chaves distintas de órgão (``_chave_orgao``). Linhas sem código nem descrição
      de órgão contam como uma chave (``None``), a do órgão "não informado".
    - ``linha_principal``: linha de maior empenhado líquido, com desempate por
      ``_chave_desempate``. O resultado independe da ordem em que as linhas chegam.
    """

    quantidade: int = 0
    liquido: Decimal = _ZERO
    liquidado: Decimal = _ZERO
    pago: Decimal = _ZERO
    por_nome: dict[str, Decimal] = field(default_factory=dict)
    orgaos: set[str | None] = field(default_factory=set)
    linha_principal: LinhaEmpenho | None = None
    liquido_principal: Decimal = _ZERO

    def somar(self, linha: LinhaEmpenho) -> None:
        liquido = empenhado_liquido_da_linha(linha)
        self.quantidade += 1
        self.liquido += liquido
        self.liquidado += liquidado_da_linha(linha)
        self.pago += pago_da_linha(linha)

        nome = linha.credor_exibicao
        if nome is not None and nome.strip():
            self.por_nome[nome] = self.por_nome.get(nome, _ZERO) + liquido
        self.orgaos.add(_chave_orgao(linha))

        principal = self.linha_principal
        # A chave de desempate só é calculada em empate de valor, que é o caso raro.
        if (
            principal is None
            or liquido > self.liquido_principal
            or (
                liquido == self.liquido_principal
                and _chave_desempate(linha) < _chave_desempate(principal)
            )
        ):
            self.linha_principal = linha
            self.liquido_principal = liquido


def agregar_fornecedores(
    linhas: Iterable[LinhaEmpenho],
) -> dict[str | None, _AgregadorFornecedor]:
    """Agrupa as linhas por credor.

    A chave é o CNPJ de 14 dígitos (``chave_credor``). ``None`` reúne, num só agregador, as linhas
    com ``cnpj_credor`` nulo, vazio ou de outro tamanho: o Grupo_Pessoa_Fisica. A chave ``None``
    só existe quando alguma linha cai nesse grupo, então um Recorte sem essas linhas não o tem.
    """
    agregadores: dict[str | None, _AgregadorFornecedor] = {}
    for linha in linhas:
        chave = chave_credor(linha)
        agregador = agregadores.get(chave)
        if agregador is None:
            agregador = agregadores[chave] = _AgregadorFornecedor()
        agregador.somar(linha)
    return agregadores


def _nome_do_credor(por_nome: dict[str, Decimal]) -> str | None:
    """Nome de maior soma de empenhado líquido; empate pelo menor texto."""
    if not por_nome:
        return None
    return min(por_nome, key=lambda nome: (-por_nome[nome], nome))


def montar_item(cnpj: str | None, agregado: _AgregadorFornecedor) -> ItemFornecedor:
    """``ItemFornecedor`` de um agregador.

    ``cnpj`` ``None`` é o Grupo_Pessoa_Fisica: ``nome`` fixo e ``pessoa_fisica`` verdadeiro. Num
    credor, ``nome`` é o ``credor_exibicao`` de maior empenhado líquido (empate pelo menor texto),
    ou o próprio CNPJ no caso, que não ocorre na base, de nenhuma linha ter nome. Os quatro campos
    ``*_principal`` saem todos da ``linha_principal``. O selo ``folha_pagamento`` é só
    apresentação: não muda valores, ordem nem contagens.
    """
    nome = (
        NOME_GRUPO_PESSOA_FISICA if cnpj is None else (_nome_do_credor(agregado.por_nome) or cnpj)
    )
    principal = agregado.linha_principal
    return ItemFornecedor(
        cnpj=cnpj,
        nome=nome,
        pessoa_fisica=cnpj is None,
        folha_pagamento=eh_folha_pagamento(cnpj, nome),
        empenhado=_dinheiro(agregado.liquido),
        liquidado=_dinheiro(agregado.liquidado),
        pago=_dinheiro(agregado.pago),
        quantidade_empenhos=agregado.quantidade,
        orgao_principal=None if principal is None else principal.desc_orgao,
        quantidade_orgaos=len(agregado.orgaos),
        politica_principal=None if principal is None else principal.desc_politica,
        projeto_atividade_principal=(
            None if principal is None else principal.desc_projeto_atividade
        ),
        objeto_principal=None if principal is None else principal.objeto,
    )


def _chave_ordem(item: ItemFornecedor) -> _ChaveOrdem:
    # ``empenhado`` é texto: a ordem sai do ``Decimal`` do valor que a API devolve, para a lista
    # nunca contradizer o que o cliente lê. O grupo (``cnpj`` nulo) fica depois dos credores que
    # empatam em valor e em nome.
    return (
        -Decimal(item.empenhado),
        normalizar_busca(item.nome),
        item.cnpj is None,
        "" if item.cnpj is None else item.cnpj,
    )


def ordenar_fornecedores(itens: Iterable[ItemFornecedor]) -> list[ItemFornecedor]:
    """Ordena por ``empenhado`` decrescente, depois ``nome`` sem acento e em minúsculas, depois
    ``cnpj`` (o ``None`` do Grupo_Pessoa_Fisica por último)."""
    return sorted(itens, key=_chave_ordem)


# --- 6. Recorte, filtros, tags, anos, totais, paginação e montagem da lista -----------------


def filtrar_por_ano(
    linhas: Sequence[LinhaEmpenho], ano_empenho: int | None
) -> Sequence[LinhaEmpenho]:
    """Recorte_Ano: as linhas de ``ano_empenho``, ou todas quando o filtro não vem."""
    if ano_empenho is None:
        return linhas
    return [linha for linha in linhas if linha.ano_empenho == ano_empenho]


def filtrar_por_elemento(
    linhas: Sequence[LinhaEmpenho], cod_elemento: Iterable[str]
) -> Sequence[LinhaEmpenho]:
    """Recorte: as linhas cujo elemento de despesa está entre os ``cod_elemento`` informados.

    O filtro é por pertencimento a um conjunto, então valores repetidos valem como um só. Sem
    nenhum valor, não há filtro. A linha sem ``cod_elemento`` conta como ``"-1"``
    (``chave_elemento``), o mesmo código da tag que a representa, para clicar nessa tag selecionar
    essas linhas.
    """
    codigos = frozenset(cod_elemento)
    if not codigos:
        return linhas
    return [linha for linha in linhas if chave_elemento(linha) in codigos]


def anos_disponiveis(linhas: Iterable[LinhaEmpenho]) -> list[int]:
    """Anos de empenho distintos, em ordem decrescente.

    A montagem da lista passa todas as linhas do snapshot: o resultado independe dos filtros.
    """
    return sorted({linha.ano_empenho for linha in linhas}, reverse=True)


def _descricao_do_elemento(cod_elemento: str, descricoes: Counter[str] | None) -> str:
    """Descrição mais frequente do elemento; empate pelo menor texto.

    Sem nenhuma descrição, a tag ``"-1"`` leva ``DESC_ELEMENTO_NAO_INFORMADO`` e as demais levam
    o próprio código, para a tag nunca sair com texto vazio.
    """
    if descricoes:
        return min(descricoes, key=lambda texto: (-descricoes[texto], texto))
    if cod_elemento == COD_ELEMENTO_NAO_INFORMADO:
        return DESC_ELEMENTO_NAO_INFORMADO
    return cod_elemento


def montar_tags(recorte_ano: Iterable[LinhaEmpenho]) -> list[TagElemento]:
    """Uma tag por ``cod_elemento`` do Recorte_Ano, com o número de linhas (empenhos) dele.

    Só o Recorte_Ano entra: a lista não aplica ``q``, ``cod_elemento`` nem ``apenas_pagos`` aqui.
    ``cod_elemento`` nulo vai para a tag ``"-1"``, então a soma de ``quantidade_empenhos`` é o
    número de linhas do Recorte_Ano. Descrição nula ou em branco não entra na contagem de
    frequência. Ordem: ``quantidade_empenhos`` decrescente e ``cod_elemento`` crescente (texto).
    """
    quantidades: Counter[str] = Counter()
    descricoes: dict[str, Counter[str]] = {}
    for linha in recorte_ano:
        cod_elemento = chave_elemento(linha)
        quantidades[cod_elemento] += 1
        texto = linha.desc_elemento
        if texto is not None and texto.strip():
            descricoes.setdefault(cod_elemento, Counter())[texto] += 1
    tags = [
        TagElemento(
            cod_elemento=cod_elemento,
            desc_elemento=_descricao_do_elemento(cod_elemento, descricoes.get(cod_elemento)),
            quantidade_empenhos=quantidade,
        )
        for cod_elemento, quantidade in quantidades.items()
    ]
    return sorted(tags, key=lambda tag: (-tag.quantidade_empenhos, tag.cod_elemento))


def manter_apenas_pagos(itens: Iterable[ItemFornecedor]) -> list[ItemFornecedor]:
    """Itens com ``pago`` maior que zero.

    Os itens já foram agregados sobre o Recorte, então o ``pago`` é o do Recorte. A comparação usa
    o valor que a API devolve (texto com 2 casas), como ``ordenar_fornecedores``, para um item com
    ``pago`` ``"0.00"`` nunca sobreviver ao filtro.
    """
    return [item for item in itens if Decimal(item.pago) > _ZERO]


def aplicar_busca(
    itens: Iterable[ItemFornecedor], consulta: ConsultaClassificadaFornecedor
) -> list[ItemFornecedor]:
    """Itens que atendem à ``q`` já classificada.

    - ``nenhuma``: todos.
    - ``nome``: o ``nome`` normalizado contém ``q`` normalizado. Vale também para o nome fixo do
      Grupo_Pessoa_Fisica.
    - ``cnpj``: o ``cnpj`` contém os dígitos de ``q``. O Grupo_Pessoa_Fisica (``cnpj`` nulo) nunca
      casa.
    - ``cnpj_vazio``: nenhum (11 dígitos exatos ou mais de 14 nunca casam).
    """
    if consulta.tipo == "cnpj_vazio":
        return []
    if consulta.tipo == "nome":
        texto = consulta.texto_normalizado
        return [item for item in itens if texto in normalizar_busca(item.nome)]
    if consulta.tipo == "cnpj":
        digitos = consulta.digitos
        return [item for item in itens if item.cnpj is not None and digitos in item.cnpj]
    return list(itens)


def montar_totais(itens: Sequence[ItemFornecedor]) -> TotaisLista:
    """Totais de todos os itens recebidos (a Lista_Filtrada inteira, antes da paginação).

    ``quantidade_credores`` é o número de itens, igual ao ``total`` da resposta, e inclui o
    Grupo_Pessoa_Fisica quando ele está na lista. Sem itens, os valores são ``"0.00"`` e as
    contagens, 0.
    """
    empenhado = _ZERO
    liquidado = _ZERO
    pago = _ZERO
    quantidade_empenhos = 0
    for item in itens:
        empenhado += Decimal(item.empenhado)
        liquidado += Decimal(item.liquidado)
        pago += Decimal(item.pago)
        quantidade_empenhos += item.quantidade_empenhos
    return TotaisLista(
        empenhado=_dinheiro(empenhado),
        liquidado=_dinheiro(liquidado),
        pago=_dinheiro(pago),
        quantidade_empenhos=quantidade_empenhos,
        quantidade_credores=len(itens),
    )


def montar_lista_fornecedores(
    catalogo: CatalogoProcessos,
    *,
    q: str | None = None,
    cod_elemento: Iterable[str] = (),
    apenas_pagos: bool = False,
    ano_empenho: int | None = None,
    limite: int = LIMITE_LISTA_PADRAO,
    deslocamento: int = 0,
    ttl_s: float,
) -> RespostaListaFornecedores:
    """Resposta de ``GET /v1/dashboard/fornecedores`` a partir do snapshot, sem I/O.

    Passos: todas as linhas do snapshot (processos e ``sem_processo``); ``anos_disponiveis`` sobre
    elas; Recorte_Ano (``ano_empenho``), do qual saem as ``tags``; Recorte (``cod_elemento``);
    agregação por credor; ``apenas_pagos`` e ``q``; ordenação; ``totais`` sobre a Lista_Filtrada
    inteira; fatia ``[deslocamento : deslocamento + limite]``. ``deslocamento`` maior ou igual a
    ``total`` devolve ``itens`` vazio com ``total`` correto.

    ``q`` é classificada aqui, e ``ErroConsultaDashboard`` (422) sai antes de qualquer cálculo. O
    serviço classifica ``q`` antes de obter o catálogo para não pagar a carga com uma consulta
    curta; repetir a classificação é barato e deixa esta função correta mesmo sozinha.

    ``catalogo`` da resposta é o ``CatalogoInfo`` de ``buscar_processos``, com ``ttl_s`` da
    validade do cache.
    """
    consulta = classificar_busca_fornecedor(q)

    linhas = list(todas_as_linhas(catalogo))
    recorte_ano = filtrar_por_ano(linhas, ano_empenho)
    recorte = filtrar_por_elemento(recorte_ano, cod_elemento)

    itens = [
        montar_item(cnpj, agregado) for cnpj, agregado in agregar_fornecedores(recorte).items()
    ]
    if apenas_pagos:
        itens = manter_apenas_pagos(itens)
    filtrados = ordenar_fornecedores(aplicar_busca(itens, consulta))

    return RespostaListaFornecedores(
        itens=filtrados[deslocamento : deslocamento + limite],
        total=len(filtrados),
        limite=limite,
        deslocamento=deslocamento,
        tags=montar_tags(recorte_ano),
        totais=montar_totais(filtrados),
        anos_disponiveis=anos_disponiveis(linhas),
        catalogo=CatalogoInfo(
            total_processos=catalogo.total_processos,
            total_empenhos=catalogo.total_empenhos,
            empenhos_sem_processo=catalogo.empenhos_sem_processo,
            carregado_em=catalogo.carregado_em,
            ttl_s=ttl_s,
        ),
    )


# --- 7. Detalhe do fornecedor: cabeçalho, resumo, distribuição por órgão e empenhos ---------

type _ChaveOrdemOrgao = tuple[Decimal, bool, str]
type _ChaveOrdemEmpenho = tuple[bool, int, int, int]


def linhas_do_cnpj(linhas: Iterable[LinhaEmpenho], cnpj: str) -> list[LinhaEmpenho]:
    """Linhas do credor ``cnpj``, pelo mesmo critério de agrupamento da lista (``chave_credor``).

    Passar todas as linhas do snapshot (``todas_as_linhas``) separa o credor no cache inteiro; uma
    lista vazia significa que o CNPJ não existe no cache.
    """
    return [linha for linha in linhas if chave_credor(linha) == cnpj]


def _item_do_cnpj(cnpj: str, linhas: Iterable[LinhaEmpenho]) -> ItemFornecedor | None:
    """``ItemFornecedor`` que a lista montaria para ``cnpj`` com estas linhas (``None`` sem linha).

    O cabeçalho e o resumo do detalhe saem daqui para coincidir sempre com o item da lista
    (``agregar_fornecedores`` e ``montar_item``), sem repetir a regra de dinheiro, de nome nem do
    selo da folha.
    """
    agregado = agregar_fornecedores(linhas).get(cnpj)
    return None if agregado is None else montar_item(cnpj, agregado)


def montar_cabecalho_fornecedor(
    cnpj: str, linhas_cnpj: Sequence[LinhaEmpenho], *, ano_empenho: int | None
) -> CabecalhoFornecedor:
    """Cabeçalho do detalhe: ``cnpj``, ``nome``, ``folha_pagamento`` e ``ano_empenho``.

    ``linhas_cnpj`` são todas as linhas do CNPJ no cache, sem filtro de ano. O ``nome`` segue a
    regra do item da lista (``credor_exibicao`` de maior empenhado líquido, empate pelo menor
    texto) sobre as linhas do Recorte_Ano, então coincide com o da lista chamada com o mesmo
    ``ano_empenho``. Quando o CNPJ não tem linha nesse ano, o nome sai das linhas dele em todos os
    anos, para o cabeçalho não ficar só com o número. Sem nenhuma linha, o ``nome`` é o próprio
    CNPJ. ``folha_pagamento`` usa ``eh_folha_pagamento`` com o CNPJ e o nome do cabeçalho.
    ``ano_empenho`` é nulo quando o filtro não é informado.
    """
    item = _item_do_cnpj(cnpj, filtrar_por_ano(linhas_cnpj, ano_empenho))
    if item is None:
        item = _item_do_cnpj(cnpj, linhas_cnpj)
    nome = cnpj if item is None else item.nome
    return CabecalhoFornecedor(
        cnpj=cnpj,
        nome=nome,
        folha_pagamento=eh_folha_pagamento(cnpj, nome),
        ano_empenho=ano_empenho,
    )


def montar_resumo_fornecedor(cnpj: str, linhas: Iterable[LinhaEmpenho]) -> ResumoFornecedor:
    """Resumo financeiro do CNPJ sobre ``linhas``, as dele no Recorte_Ano.

    Os valores saem do mesmo ``ItemFornecedor`` que a lista monta, então coincidem com o item do
    CNPJ na lista chamada com o mesmo ``ano_empenho``, sem ``cod_elemento`` nem ``apenas_pagos``.
    Sem nenhuma linha (CNPJ do cache sem empenho no ano pedido), o resumo é zerado.
    """
    item = _item_do_cnpj(cnpj, linhas)
    if item is None:
        zero = _dinheiro(_ZERO)
        return ResumoFornecedor(empenhado=zero, liquidado=zero, pago=zero, quantidade_empenhos=0)
    return ResumoFornecedor(
        empenhado=item.empenhado,
        liquidado=item.liquidado,
        pago=item.pago,
        quantidade_empenhos=item.quantidade_empenhos,
    )


@dataclass(slots=True)
class _AgregadorOrgao:
    """Soma, em ``Decimal`` e pelas Regras_Dinheiro, as linhas de um órgão do fornecedor.

    ``descricoes`` conta os ``desc_orgao`` não nulos e não vazios, para escolher o mais frequente.
    """

    quantidade: int = 0
    liquido: Decimal = _ZERO
    liquidado: Decimal = _ZERO
    pago: Decimal = _ZERO
    descricoes: Counter[str] = field(default_factory=Counter)

    def somar(self, linha: LinhaEmpenho) -> None:
        self.quantidade += 1
        self.liquido += empenhado_liquido_da_linha(linha)
        self.liquidado += liquidado_da_linha(linha)
        self.pago += pago_da_linha(linha)
        texto = linha.desc_orgao
        if texto is not None and texto.strip():
            self.descricoes[texto] += 1


def _codigo_orgao(linha: LinhaEmpenho) -> str | None:
    """``cod_orgao`` da linha, ou ``None`` quando é nulo ou está em branco."""
    codigo = linha.cod_orgao
    if codigo is None or not codigo.strip():
        return None
    return codigo


def _descricao_do_orgao(cod_orgao: str | None, descricoes: Counter[str]) -> str:
    """Texto de ``desc_orgao`` de um elemento de ``por_orgao``.

    Sem ``cod_orgao``, vale ``DESC_ORGAO_NAO_INFORMADO``. Com código, vale a descrição mais
    frequente entre as linhas do órgão (empate pelo menor texto); sem nenhuma descrição, o próprio
    código, para o elemento nunca sair com texto vazio.
    """
    if cod_orgao is None:
        return DESC_ORGAO_NAO_INFORMADO
    if descricoes:
        return min(descricoes, key=lambda texto: (-descricoes[texto], texto))
    return cod_orgao


def _chave_ordem_orgao(orgao: OrgaoFornecedor) -> _ChaveOrdemOrgao:
    # ``empenhado`` é texto: a ordem sai do ``Decimal`` do valor que a API devolve, como na lista.
    # O elemento sem ``cod_orgao`` fica depois dos órgãos com código que empatam em valor.
    return (
        -Decimal(orgao.empenhado),
        orgao.cod_orgao is None,
        "" if orgao.cod_orgao is None else orgao.cod_orgao,
    )


def montar_por_orgao(linhas: Iterable[LinhaEmpenho]) -> list[OrgaoFornecedor]:
    """Distribuição do fornecedor por órgão, sobre as linhas dele no Recorte_Ano.

    Há um elemento por ``cod_orgao``. As linhas sem ``cod_orgao`` (nulo ou em branco) formam um
    único elemento, com ``cod_orgao`` nulo e ``desc_orgao`` igual a ``DESC_ORGAO_NAO_INFORMADO``,
    mesmo que tragam ``desc_orgao``. Ordem: ``empenhado`` decrescente e ``cod_orgao`` crescente
    (texto). Cada linha entra em um só elemento, então a soma de ``empenhado``, ``liquidado``,
    ``pago`` e ``quantidade_empenhos`` dos elementos fecha com ``resumo`` (valores com 2 casas).
    """
    agregadores: dict[str | None, _AgregadorOrgao] = {}
    for linha in linhas:
        codigo = _codigo_orgao(linha)
        agregador = agregadores.get(codigo)
        if agregador is None:
            agregador = agregadores[codigo] = _AgregadorOrgao()
        agregador.somar(linha)
    orgaos = [
        OrgaoFornecedor(
            cod_orgao=codigo,
            desc_orgao=_descricao_do_orgao(codigo, agregador.descricoes),
            empenhado=_dinheiro(agregador.liquido),
            liquidado=_dinheiro(agregador.liquidado),
            pago=_dinheiro(agregador.pago),
            quantidade_empenhos=agregador.quantidade,
        )
        for codigo, agregador in agregadores.items()
    ]
    return sorted(orgaos, key=_chave_ordem_orgao)


def montar_empenho_fornecedor(linha: LinhaEmpenho) -> EmpenhoFornecedor:
    """``EmpenhoFornecedor`` de uma linha, com os campos do requisito 9.6.

    ``empenhado`` é o empenhado líquido, e ``liquidado`` e ``pago`` somam os restos
    (Regras_Dinheiro). Os textos já vêm mascarados do catálogo. ``cod_processo`` é o valor da
    linha, inclusive ``"000000000000"`` nas linhas de ``linhas_sem_processo``.
    """
    return EmpenhoFornecedor(
        ano_empenho=linha.ano_empenho,
        cod_empenho=linha.cod_empenho,
        data_emissao=linha.data_emissao,
        cod_processo=linha.cod_processo,
        desc_orgao=linha.desc_orgao,
        cod_elemento=linha.cod_elemento,
        desc_elemento=linha.desc_elemento,
        cod_projeto_atividade=linha.cod_projeto_atividade,
        desc_projeto_atividade=linha.desc_projeto_atividade,
        objeto=linha.objeto,
        empenhado=_dinheiro(empenhado_liquido_da_linha(linha)),
        liquidado=_dinheiro(liquidado_da_linha(linha)),
        pago=_dinheiro(pago_da_linha(linha)),
    )


def _chave_ordem_empenho(linha: LinhaEmpenho) -> _ChaveOrdemEmpenho:
    # Todos os campos em ordem decrescente: o sinal negativo inverte a data, o ano e o código, e a
    # data nula (primeiro elemento verdadeiro) vai para o fim.
    data = linha.data_emissao
    return (
        data is None,
        0 if data is None else -data.toordinal(),
        -linha.ano_empenho,
        -linha.cod_empenho,
    )


def ordenar_empenhos_fornecedor(linhas: Iterable[LinhaEmpenho]) -> list[LinhaEmpenho]:
    """Ordena por ``data_emissao`` decrescente (nulas por último), depois ``ano_empenho`` e
    ``cod_empenho`` decrescentes."""
    return sorted(linhas, key=_chave_ordem_empenho)


def paginar_empenhos_fornecedor(
    linhas: Iterable[LinhaEmpenho], *, limite: int, deslocamento: int
) -> PaginaEmpenhosFornecedor:
    """Página de empenhos do fornecedor, sobre as linhas dele no Recorte_Ano.

    Ordena todas as linhas (``ordenar_empenhos_fornecedor``) e devolve a fatia
    ``[deslocamento : deslocamento + limite]``. ``total`` é o número de linhas recebidas, igual a
    ``resumo.quantidade_empenhos``, e ``deslocamento`` maior ou igual a ``total`` devolve ``itens``
    vazio com ``total`` correto. Sem linhas, a página sai vazia com ``total`` 0. ``limite`` e
    ``deslocamento`` já chegam validados pela consulta do serviço.
    """
    ordenadas = ordenar_empenhos_fornecedor(linhas)
    return PaginaEmpenhosFornecedor(
        itens=[
            montar_empenho_fornecedor(linha)
            for linha in ordenadas[deslocamento : deslocamento + limite]
        ],
        total=len(ordenadas),
        limite=limite,
        deslocamento=deslocamento,
    )


# --- 8. Contratos do fornecedor: vigência, valor e seção ------------------------------------

type _ChaveOrdemContrato = tuple[bool, int, str]


def situacao_vigencia_contrato(data_fim: date | None, data_referencia: date) -> SituacaoVigencia:
    """Situação do contrato na ``data_referencia``, só pela ``data_fim_vigencia``.

    ``vigente`` quando ``data_fim >= data_referencia`` (o último dia de vigência ainda vale),
    ``encerrado`` quando é menor e ``sem_data`` quando é nula. A coluna ``status`` de
    ``vw_contrato_atual`` não entra: a função nem a recebe.
    """
    if data_fim is None:
        return "sem_data"
    return "vigente" if data_fim >= data_referencia else "encerrado"


def dias_restantes_contrato(data_fim: date | None, data_referencia: date) -> int | None:
    """Dias entre a ``data_referencia`` e ``data_fim``: negativo quando encerrado, nulo sem data."""
    if data_fim is None:
        return None
    return (data_fim - data_referencia).days


def _chave_ordem_contrato(linha: Mapping[str, Any]) -> _ChaveOrdemContrato:
    # ``data_fim_vigencia`` decrescente (o sinal negativo inverte a data) com a nula por último
    # (primeiro elemento verdadeiro) e, no empate, ``nk_contrato`` crescente.
    data = linha["data_fim_vigencia"]
    return (
        data is None,
        0 if data is None else -data.toordinal(),
        str(linha["nk_contrato"]),
    )


def _montar_contrato(linha: Mapping[str, Any], data_referencia: date) -> ContratoFornecedor:
    """``ContratoFornecedor`` de uma linha de ``consulta_contratos_por_cnpj``.

    ``desc_orgao`` passa por ``mascarar_texto``. ``objeto`` sai como a view o entrega, sem máscara
    de CPF, como na etapa 6: o campo traz Renavam e números de processo de 11 dígitos, que passam
    na conta do CPF. ``cnpjs_credores`` e ``credores_pessoa_juridica`` não são lidos: a consulta
    nem os seleciona.
    """
    valor_atual = valor_atual_contrato(linha)
    data_fim = linha["data_fim_vigencia"]
    desc_orgao = _texto_opcional(linha["desc_orgao"])
    return ContratoFornecedor(
        nk_contrato=str(linha["nk_contrato"]),
        numero_original_contrato=_texto_opcional(linha["numero_original_contrato"]),
        ano_contrato=_inteiro_opcional(linha["ano_contrato"]),
        cod_processo=_texto_opcional(linha["cod_processo"]),
        desc_orgao=None if desc_orgao is None else mascarar_texto(desc_orgao),
        objeto=_texto_opcional(linha["objeto"]),
        data_assinatura=linha["data_assinatura"],
        data_inicio_vigencia=linha["data_inicio_vigencia"],
        data_fim_vigencia=data_fim,
        valor_atual=_dinheiro(valor_atual),
        valor_suspeito=valor_atual > LIMITE_VALOR_CONTRATO_PLAUSIVEL,
        situacao_vigencia=situacao_vigencia_contrato(data_fim, data_referencia),
        dias_restantes=dias_restantes_contrato(data_fim, data_referencia),
    )


def mapear_contratos_fornecedor(
    linhas: Sequence[Mapping[str, Any]], *, data_referencia: date
) -> SecaoContratosFornecedor:
    """Seção de contratos do fornecedor, a partir das linhas de ``consulta_contratos_por_cnpj``.

    - ``valor_atual``: principal mais aditamentos mais reajustes menos anulação, com nulo valendo
      zero (``valor_atual_contrato``). ``valor_suspeito`` vale acima de
      ``LIMITE_VALOR_CONTRATO_PLAUSIVEL``.
    - ``quantidade_suspeitos`` e ``total`` vêm das colunas de janela da primeira linha
      (``qtd_suspeitos`` e ``total``), que cobrem todos os contratos do CNPJ, não só os devolvidos.
      Sem a coluna, valem as linhas recebidas. ``truncado`` é ``total`` maior que os itens.
    - Ordem e teto (requisitos 10.11 e 10.12) são do serviço: as linhas saem ordenadas por
      ``data_fim_vigencia`` decrescente (nulas por último) e ``nk_contrato``, e só os primeiros
      ``LIMITE_CONTRATOS_FORNECEDOR`` viram itens. A consulta já entrega as linhas nessa ordem e
      com esse corte, então aqui a ordenação não muda a entrada e o corte não age.
    - Sem linhas (CNPJ sem contrato), a seção é disponível, com ``total`` 0 e ``itens`` vazio.
    - A coluna ``status`` da view é ignorada.

    ``cnpjs_credores`` e ``credores_pessoa_juridica`` não existem em ``ContratoFornecedor`` e, com
    ``extra="forbid"``, não têm como sair na resposta.
    """
    ordenadas = sorted(linhas, key=_chave_ordem_contrato)
    itens = [
        _montar_contrato(linha, data_referencia)
        for linha in ordenadas[:LIMITE_CONTRATOS_FORNECEDOR]
    ]
    total = _total_janela(linhas, len(linhas))
    if linhas and linhas[0].get("qtd_suspeitos") is not None:
        suspeitos = int(linhas[0]["qtd_suspeitos"])
    else:
        suspeitos = sum(
            1 for linha in linhas if valor_atual_contrato(linha) > LIMITE_VALOR_CONTRATO_PLAUSIVEL
        )
    return SecaoContratosFornecedor(
        disponivel=True,
        motivo_indisponivel=None,
        total=total,
        truncado=total > len(itens),
        data_referencia=data_referencia,
        quantidade_suspeitos=suspeitos,
        itens=itens,
    )


def secao_contratos_fornecedor_indisponivel(data_referencia: date) -> SecaoContratosFornecedor:
    """Seção para quando a consulta de contratos falha: ``disponivel`` falso e ``itens`` vazio.

    ``motivo_indisponivel`` é o texto fixo ``MOTIVO_SECAO_INDISPONIVEL``, nunca a mensagem da
    exceção, que pode trazer SQL. O restante da resposta de detalhe sai normal.
    """
    return SecaoContratosFornecedor(
        disponivel=False,
        motivo_indisponivel=MOTIVO_SECAO_INDISPONIVEL,
        total=0,
        truncado=False,
        data_referencia=data_referencia,
        quantidade_suspeitos=0,
        itens=[],
    )
