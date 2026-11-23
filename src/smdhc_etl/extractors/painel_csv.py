"""Leitura dos CSVs do PAINEL como uma única ``PaginaBruta`` de método ``FILE``.

Formato esperado (exportação do Painel Orçamentário):

- texto em UTF-8, com ou sem BOM (``utf-8-sig``); se não for UTF-8 válido, lê como ``cp1252``;
- separador ``;``, aspas ``"`` e aspas internas duplicadas (``""``), como no padrão RFC 4180;
- a primeira linha é o cabeçalho, com os mesmos nomes de coluna dos antigos JSONs;
- valores monetários com vírgula decimal (``5149154,99``) e sem separador de milhar.

Cada célula vira o mesmo tipo que o JSON do PAINEL trazia, para que os modelos estritos de
``transformers.registros_painel`` e os parsers continuem valendo sem mudança:

- inteiro sem zeros à esquerda (``"187432"``, ``"0"``, ``"-5"``) → ``int``;
- número com ponto decimal (``"78.1"``, campo ``ORGAOUNIDADE``) → ``Decimal``;
- qualquer outro texto (``"5149154,99"``, ``"00.1.500.9001"``, ``"0004"``, vazio) → ``str``.

Colunas de texto livre ou de documento (``TXT_*``, ``NOM_*``, ``HIST_*``, ``DESC*``, ``TEXTO_*``,
``COD_CPF_CNPJ_SOF``, os números de processo ``COD_NRO_PCSS_SOF*`` e os códigos de IR das
liquidações, como ``CODIGO_RETENCAO_IR``) ficam sempre como ``str``.
"""

from __future__ import annotations

import csv
import io
import itertools
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado, StatusSof
from smdhc_etl.domain.modelos import PaginaBruta, PedidoExtracao
from smdhc_etl.domain.tipos import ValorJson
from smdhc_etl.errors import ErroCarga, ErroConfiguracao, ErroIntegridadeInterna

EXTENSAO_PAINEL: Final = ".csv"
"""Extensão dos arquivos exportados do PAINEL."""

SEPARADOR_CSV: Final = ";"
"""Separador de colunas dos CSVs do PAINEL."""
LINHAS_POR_PAGINA_PAINEL: Final = 5000
"""Linhas de dados por ``PaginaBruta`` do PAINEL. Um CSV grande (o de liquidações tem mais de
100 mil linhas) vira várias páginas, cada uma gravada numa transação própria; assim a memória
usada não cresce com o tamanho do arquivo."""

_SUFIXO_COPIA_NAVEGADOR: Final = re.compile(r"\s*\(\d+\)\s*$")
_SEPARADORES_NOME: Final = re.compile(r"[\s\-]+")
_RE_INTEIRO: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)$")
_RE_DECIMAL_PONTO: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)\.[0-9]+$")
_PREFIXOS_TEXTO: Final = ("TXT_", "NOM_", "HIST_", "DESC", "TEXTO_")
_COLUNAS_TEXTO: Final = frozenset(
    {
        "COD_CPF_CNPJ_SOF",
        "COD_NRO_PCSS_SOF",
        "COD_NRO_PCSS_SOF_NE",
        # Códigos de IR das liquidações: são texto no modelo e na fonte, mas costumam vir só com
        # dígitos; convertidos em número, o registro inteiro era rejeitado (VALIDACAO_SCHEMA).
        "ANO_LANCAMENTO_IR",
        "CODIGO_MOTIVO_ISENCAO_IR",
        "CODIGO_RETENCAO_IR",
        "NUMERO_LANCAMENTO_IR",
    }
)

_MAPA_NOMES_PAINEL: Final[dict[str, Endpoint]] = {
    "dotacoes": Endpoint.PAINEL_DOTACOES,
    "gestao_orcamentaria_dotacoes": Endpoint.PAINEL_DOTACOES,
    "painel_dotacoes": Endpoint.PAINEL_DOTACOES,
    "reservas": Endpoint.PAINEL_RESERVAS,
    "gestao_orcamentaria_reservas": Endpoint.PAINEL_RESERVAS,
    "painel_reservas": Endpoint.PAINEL_RESERVAS,
    "empenhos": Endpoint.PAINEL_EMPENHOS,
    "gestao_orcamentaria_empenhos": Endpoint.PAINEL_EMPENHOS,
    "painel_empenhos": Endpoint.PAINEL_EMPENHOS,
    "liquidacoes": Endpoint.PAINEL_LIQUIDACOES,
    "gestao_orcamentaria_liquidacoes": Endpoint.PAINEL_LIQUIDACOES,
    "painel_liquidacoes": Endpoint.PAINEL_LIQUIDACOES,
    "execucao": Endpoint.PAINEL_EXECUCAO,
    "gestao_orcamentaria_execucao": Endpoint.PAINEL_EXECUCAO,
    "painel_execucao": Endpoint.PAINEL_EXECUCAO,
    "contratos": Endpoint.PAINEL_CONTRATOS,
    "gestao_orcamentaria_contratos": Endpoint.PAINEL_CONTRATOS,
    "painel_contratos": Endpoint.PAINEL_CONTRATOS,
}


def _resolver_caminho(caminho: Path, diretorio_base: Path) -> Path:
    if caminho.is_absolute() or caminho.exists():
        return caminho
    candidato = diretorio_base / caminho
    if candidato.exists():
        return candidato
    return caminho


def _decodificar_bytes(conteudo: bytes) -> str:
    """Decodifica como UTF-8 (removendo o BOM) e, se falhar, como ``cp1252``."""
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("cp1252")


def _coluna_de_texto(coluna: str) -> bool:
    return coluna in _COLUNAS_TEXTO or coluna.startswith(_PREFIXOS_TEXTO)


def converter_celula(coluna: str, valor: str) -> ValorJson:
    """Converte o texto de uma célula para o tipo que o JSON do PAINEL trazia.

    Args:
        coluna: nome da coluna no cabeçalho.
        valor: texto da célula, como lido do CSV.

    Returns:
        ``int`` para inteiro sem zeros à esquerda, ``Decimal`` para número com ponto decimal e
        o próprio texto nos demais casos (inclusive vazio e nas colunas de texto livre).
    """
    if _coluna_de_texto(coluna):
        return valor
    texto = valor.strip()
    if _RE_INTEIRO.fullmatch(texto):
        return int(texto)
    if _RE_DECIMAL_PONTO.fullmatch(texto):
        return Decimal(texto)
    return valor


def _ler_texto(caminho: Path) -> str:
    try:
        conteudo = caminho.read_bytes()
    except OSError as exc:
        raise ErroCarga(f"Não foi possível ler o arquivo do PAINEL {caminho}: {exc}") from exc
    return _decodificar_bytes(conteudo)


def _linhas_validadas(texto: str, nome: str) -> Iterator[tuple[list[str], list[str]]]:
    """Valida o cabeçalho e devolve ``(cabeçalho, linha)`` para cada linha de dados.

    Raises:
        ErroCarga: nas mesmas condições de ``ler_csv_painel``.
    """
    leitor = csv.reader(
        io.StringIO(texto, newline=""),
        delimiter=SEPARADOR_CSV,
        quotechar='"',
        doublequote=True,
        strict=True,
    )
    try:
        cabecalho_bruto = next(leitor, None)
        if cabecalho_bruto is None or not any(c.strip() for c in cabecalho_bruto):
            raise ErroCarga(f"O arquivo do PAINEL {nome!r} não tem linha de cabeçalho.")
        cabecalho = [coluna.strip() for coluna in cabecalho_bruto]
        if any(not coluna for coluna in cabecalho):
            raise ErroCarga(f"O cabeçalho do arquivo do PAINEL {nome!r} tem coluna vazia.")
        repetidas = sorted({c for c in cabecalho if cabecalho.count(c) > 1})
        if repetidas:
            raise ErroCarga(
                f"O cabeçalho do arquivo do PAINEL {nome!r} repete colunas: {', '.join(repetidas)}."
            )
        for linha in leitor:
            if not linha or all(not celula.strip() for celula in linha):
                continue
            if len(linha) != len(cabecalho):
                raise ErroCarga(
                    f"A linha {leitor.line_num} do arquivo do PAINEL {nome!r} tem "
                    f"{len(linha)} colunas; o cabeçalho tem {len(cabecalho)}."
                )
            yield cabecalho, linha
    except csv.Error as exc:
        raise ErroCarga(
            f"CSV inválido no arquivo do PAINEL {nome!r} (linha {leitor.line_num}): {exc}"
        ) from exc


def _registro(cabecalho: list[str], linha: list[str]) -> dict[str, ValorJson]:
    return {
        coluna: converter_celula(coluna, celula)
        for coluna, celula in zip(cabecalho, linha, strict=True)
    }


def ler_csv_painel(caminho: Path) -> list[dict[str, ValorJson]]:
    """Lê um CSV do PAINEL e devolve um registro (``dict``) por linha de dados.

    Linhas totalmente vazias são ignoradas. Um arquivo só com o cabeçalho devolve ``[]``.

    Raises:
        ErroCarga: se o arquivo não pode ser lido, não tem cabeçalho, tem coluna sem nome ou
            repetida, tem linha com quantidade de colunas diferente do cabeçalho ou não é um
            CSV válido.
    """
    texto = _ler_texto(caminho)
    return [
        _registro(cabecalho, linha) for cabecalho, linha in _linhas_validadas(texto, caminho.name)
    ]


class LeitorArquivoPainel:
    """Extrator que lê os arquivos CSV do PAINEL em ``PaginaBruta`` ``FILE`` de até N linhas."""

    def __init__(
        self, cfg: Configuracao, *, linhas_por_pagina: int = LINHAS_POR_PAGINA_PAINEL
    ) -> None:
        """Armazena a configuração (diretório e fuso do PAINEL) e o tamanho das páginas."""
        if linhas_por_pagina < 1:
            raise ErroIntegridadeInterna("linhas_por_pagina deve ser >= 1.")
        self.cfg = cfg
        self._linhas_por_pagina = linhas_por_pagina

    def __repr__(self) -> str:
        return f"{type(self).__name__}(painel_diretorio={str(self.cfg.painel_diretorio)!r})"

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        """Lê o CSV indicado por ``pedido`` em ``PaginaBruta`` ``FILE`` de até N linhas cada.

        O arquivo inteiro é validado antes da primeira página (cabeçalho e quantidade de colunas
        de todas as linhas), então um CSV inválido falha sem gravar nada. As páginas são
        numeradas de 1 a ``qtd_paginas``; um arquivo sem linhas de dados produz uma única página
        ``SEM_REGISTROS``.

        Raises:
            ErroIntegridadeInterna: se o endpoint do pedido não é de método ``FILE``/origem
                ``PAINEL`` ou se ``pedido.arquivo`` está ausente.
            ErroCarga: se o arquivo não tem extensão ``.csv``, não pode ser lido, não é um CSV
                válido ou se o nome do arquivo identifica outro endpoint do PAINEL.
        """
        espec = ESPECIFICACOES[pedido.endpoint]
        if (
            espec.metodo is not MetodoRequisicao.FILE
            or espec.origem is not OrigemDado.PAINEL
            or pedido.arquivo is None
        ):
            raise ErroIntegridadeInterna(
                f"O pedido para {pedido.endpoint.value!r} não é válido para LeitorArquivoPainel."
            )

        caminho = _resolver_caminho(pedido.arquivo, self.cfg.painel_diretorio)
        if caminho.suffix.lower() != EXTENSAO_PAINEL:
            raise ErroCarga(
                f"O arquivo do PAINEL {caminho.name!r} deve ser um CSV ({EXTENSAO_PAINEL})."
            )
        try:
            endpoint_inferido = inferir_endpoint(caminho)
        except ErroCarga:
            endpoint_inferido = None
        if endpoint_inferido is not None and endpoint_inferido is not pedido.endpoint:
            raise ErroCarga(
                f"O arquivo {caminho.name!r} corresponde a {endpoint_inferido.value}, "
                f"mas o pedido exige {pedido.endpoint.value}."
            )

        iniciado_em = datetime.now(UTC)
        texto = _ler_texto(caminho)
        total = sum(1 for _ in _linhas_validadas(texto, caminho.name))
        qtd_paginas = max(1, -(-total // self._linhas_por_pagina))
        linhas = _linhas_validadas(texto, caminho.name)
        for num_pagina in range(1, qtd_paginas + 1):
            registros = [
                _registro(cabecalho, linha)
                for cabecalho, linha in itertools.islice(linhas, self._linhas_por_pagina)
            ]
            finalizado_em = max(iniciado_em, datetime.now(UTC))
            yield PaginaBruta(
                pedido=pedido,
                num_pagina=num_pagina,
                metodo=MetodoRequisicao.FILE,
                url_sem_credencial=None,
                http_status=None,
                status_sof=StatusSof.OK if registros else StatusSof.SEM_REGISTROS,
                mensagem_sof=None,
                qtd_paginas=qtd_paginas,
                payload=list(registros),
                registros=registros,
                iniciado_em=iniciado_em,
                finalizado_em=finalizado_em,
            )
            iniciado_em = finalizado_em


def inferir_endpoint(caminho: Path) -> Endpoint:
    """Infere o ``Endpoint`` PAINEL pelo nome de ``caminho``.

    Normaliza o nome-base removendo sufixos de cópia acrescentados por navegadores e tratando
    hífens e espaços como ``_``, como em ``gestao-orcamentaria-dotacoes (5).csv`` ->
    ``Endpoint.PAINEL_DOTACOES``.

    Raises:
        ErroCarga: quando o nome do arquivo não corresponde a nenhum endpoint do PAINEL.
    """
    nome_base = _SUFIXO_COPIA_NAVEGADOR.sub("", caminho.stem.strip()).lower()
    nome_base = _SEPARADORES_NOME.sub("_", nome_base)
    endpoint = _MAPA_NOMES_PAINEL.get(nome_base)
    if endpoint is None:
        raise ErroCarga(
            f"Não foi possível inferir o endpoint do PAINEL a partir do arquivo {caminho.name!r}."
        )
    return endpoint


def data_extracao(caminho: Path, fuso: str) -> date:
    """Obtém a data de extração de ``caminho`` a partir do ``mtime`` convertido para ``fuso``.

    Raises:
        ErroConfiguracao: se ``fuso`` não é um identificador IANA válido.
        ErroCarga: se não for possível ler os metadados do arquivo.
    """
    try:
        zona = ZoneInfo(fuso)
    except (KeyError, ValueError, OSError) as exc:
        raise ErroConfiguracao(f"Fuso IANA desconhecido: {fuso!r}.") from exc

    try:
        mtime = caminho.stat().st_mtime
    except OSError as exc:
        raise ErroCarga(
            f"Não foi possível obter a data de modificação de {caminho}: {exc}"
        ) from exc

    return datetime.fromtimestamp(mtime, tz=zona).date()
