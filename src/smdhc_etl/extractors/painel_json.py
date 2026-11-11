"""Leitura dos JSONs do PAINEL como uma única ``PaginaBruta`` de método ``FILE``."""

from __future__ import annotations

import json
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

_SUFIXO_COPIA_NAVEGADOR: Final = re.compile(r"\s*\(\d+\)\s*$")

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


def _decodificar_json_painel(
    texto: str,
    *,
    caminho: Path,
    endpoint: Endpoint,
) -> list[dict[str, ValorJson]]:
    try:
        conteudo = json.loads(texto, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        texto_sem_espacos = texto.rstrip()
        if endpoint is Endpoint.PAINEL_LIQUIDACOES and texto_sem_espacos.endswith("}"):
            try:
                conteudo = json.loads(f"{texto_sem_espacos}]", parse_float=Decimal)
            except json.JSONDecodeError:
                raise ErroCarga(
                    f"JSON inválido no arquivo do PAINEL {caminho.name!r}: {exc.msg}"
                ) from exc
        else:
            raise ErroCarga(
                f"JSON inválido no arquivo do PAINEL {caminho.name!r}: {exc.msg}"
            ) from exc

    if not isinstance(conteudo, list):
        raise ErroCarga(f"O arquivo do PAINEL {caminho.name!r} deve ter uma lista JSON na raiz.")
    if not all(isinstance(item, dict) for item in conteudo):
        raise ErroCarga(
            f"Todos os itens do arquivo do PAINEL {caminho.name!r} devem ser objetos JSON."
        )
    return conteudo


class LeitorArquivoPainel:
    """Extrator que lê os arquivos JSON do PAINEL como uma única ``PaginaBruta`` ``FILE``."""

    def __init__(self, cfg: Configuracao) -> None:
        """Armazena a configuração que define o diretório e o fuso da fonte PAINEL."""
        self.cfg = cfg

    def __repr__(self) -> str:
        return f"{type(self).__name__}(painel_diretorio={str(self.cfg.painel_diretorio)!r})"

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        """Lê o JSON indicado por ``pedido`` e produz exatamente uma ``PaginaBruta`` ``FILE``.

        Raises:
            ErroIntegridadeInterna: se o endpoint do pedido não é de método ``FILE``/origem
                ``PAINEL`` ou se ``pedido.arquivo`` está ausente.
            ErroCarga: se o arquivo não pode ser lido, se o JSON é inválido ou se o nome do
                arquivo identifica outro endpoint do PAINEL.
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
        try:
            texto = caminho.read_text(encoding="utf-8")
        except OSError as exc:
            raise ErroCarga(f"Não foi possível ler o arquivo do PAINEL {caminho}: {exc}") from exc

        registros = _decodificar_json_painel(
            texto,
            caminho=caminho,
            endpoint=pedido.endpoint,
        )
        finalizado_em = max(iniciado_em, datetime.now(UTC))
        status_sof = StatusSof.OK if registros else StatusSof.SEM_REGISTROS
        payload_json: list[ValorJson] = list(registros)

        yield PaginaBruta(
            pedido=pedido,
            num_pagina=1,
            metodo=MetodoRequisicao.FILE,
            url_sem_credencial=None,
            http_status=None,
            status_sof=status_sof,
            mensagem_sof=None,
            qtd_paginas=1,
            payload=payload_json,
            registros=registros,
            iniciado_em=iniciado_em,
            finalizado_em=finalizado_em,
        )


def inferir_endpoint(caminho: Path) -> Endpoint:
    """Infere o ``Endpoint`` PAINEL pelo nome de ``caminho``.

    Normaliza o nome-base do JSON removendo sufixos de cópia acrescentados por navegadores,
    como em ``gestao_orcamentaria_dotacoes (6).json`` -> ``Endpoint.PAINEL_DOTACOES``.

    Raises:
        ErroCarga: quando o nome do arquivo não corresponde a nenhum endpoint do PAINEL.
    """
    nome_base = _SUFIXO_COPIA_NAVEGADOR.sub("", caminho.stem.strip()).lower()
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
