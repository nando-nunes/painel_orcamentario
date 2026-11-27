"""Cliente HTTP da API-SOF v4 com paginação, rate limiting e retry com backoff exponencial."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Final
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from pydantic import ValidationError

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import ESPECIFICACOES, EspecificacaoEndpoint
from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado, StatusSof
from smdhc_etl.domain.modelos import PaginaBruta, PedidoExtracao
from smdhc_etl.domain.tipos import ValorJson
from smdhc_etl.errors import ErroIntegridadeInterna, ErroRequisicao
from smdhc_etl.extractors.sof_api_modelos import EnvelopeSof

_BACKOFF_BASE_S: Final = 1.0
_CHAVES_CREDENCIAL_URL: Final = (
    "token",
    "authorization",
    "senha",
    "password",
    "passwd",
    "secret",
    "apikey",
    "credencial",
    "credential",
    "bearer",
)


def _sanitizar_texto(texto: str, token: str) -> str:
    """Garante que o token da API-SOF nunca vaze em mensagens de erro."""
    if not token:
        return texto
    return texto.replace(token, "***")


def _sanitizar_url(url_bruta: str, token: str) -> str:
    """Remove qualquer credencial ou parâmetro sensível da URL antes de persistir."""
    limpa = _sanitizar_texto(url_bruta, token)
    partes = urlsplit(limpa)
    netloc = partes.netloc.rsplit("@", 1)[-1] if "@" in partes.netloc else partes.netloc
    pares_seguros = [
        (chave, _sanitizar_texto(valor, token))
        for chave, valor in parse_qsl(partes.query, keep_blank_values=True)
        if not any(
            frag in "".join(c for c in chave.lower() if c.isalnum())
            for frag in _CHAVES_CREDENCIAL_URL
        )
    ]
    query_segura = urlencode(pares_seguros)
    return urlunsplit((partes.scheme, netloc, partes.path, query_segura, ""))


def _traduzir_status_sof(status_bruto: str) -> StatusSof:
    normalizado = status_bruto.strip().upper().replace(" ", "_")
    if normalizado == "OK":
        return StatusSof.OK
    if normalizado == "SEM_REGISTROS":
        return StatusSof.SEM_REGISTROS
    return StatusSof.ERRO_SOF


def _extrair_registros_envelope(
    payload: dict[str, ValorJson],
    espec: EspecificacaoEndpoint,
    status_sof: StatusSof,
) -> list[dict[str, ValorJson]]:
    """Localiza e valida a lista de retorno do envelope da API-SOF v4."""
    candidata: Any = None
    encontrada = False

    if espec.lista_retorno is not None and espec.lista_retorno in payload:
        candidata = payload[espec.lista_retorno]
        encontrada = True
    elif espec.lista_alternativa is not None and espec.lista_alternativa in payload:
        candidata = payload[espec.lista_alternativa]
        encontrada = True
    else:
        chaves_lista = [
            chave
            for chave, valor in payload.items()
            if chave.casefold() != "metadados" and isinstance(valor, list)
        ]
        if len(chaves_lista) > 1:
            raise ErroRequisicao(
                f"Resposta de {espec.endpoint.value!r} contém múltiplas listas candidatas "
                f"({', '.join(sorted(chaves_lista))}); impossível desambiguar."
            )
        if len(chaves_lista) == 1:
            candidata = payload[chaves_lista[0]]
            encontrada = True

    if not encontrada:
        if status_sof in (StatusSof.SEM_REGISTROS, StatusSof.ERRO_SOF):
            return []
        raise ErroRequisicao(
            f"Resposta de {espec.endpoint.value!r} com status OK não contém lista de retorno."
        )

    if candidata is None and status_sof in (StatusSof.SEM_REGISTROS, StatusSof.ERRO_SOF):
        return []
    if not isinstance(candidata, list):
        raise ErroRequisicao(
            f"O campo de retorno de {espec.endpoint.value!r} não é uma lista JSON."
        )
    if not all(isinstance(item, dict) for item in candidata):
        raise ErroRequisicao(
            f"A lista de retorno de {espec.endpoint.value!r} contém elemento que não é objeto JSON."
        )
    return candidata


class ClienteSofApi:
    """Extrator HTTP da API-SOF v4 com paginação, rate limiting e retry com backoff."""

    def __init__(
        self,
        cfg: Configuracao,
        http: httpx.Client | None = None,
        *,
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
        backoff_base_s: float = _BACKOFF_BASE_S,
    ) -> None:
        """Armazena a configuração e o cliente HTTP opcional sem realizar I/O."""
        self.cfg = cfg
        self.http = http
        self._relogio = relogio
        self._dormir = dormir
        self._backoff_base_s = backoff_base_s
        self._ultima_requisicao_em: float | None = None
        self._lock_rate_limit = threading.Lock()
        self._lock_cliente = threading.Lock()
        self._http_proprio: httpx.Client | None = None

    def __repr__(self) -> str:
        """Representação diagnóstica que não serializa a configuração nem seus segredos."""
        return f"{type(self).__name__}(http_fornecido={self.http is not None})"

    def __str__(self) -> str:
        """Devolve a representação segura usada em diagnósticos e logs."""
        return repr(self)

    def _obter_cliente(self) -> httpx.Client:
        """Devolve o cliente injetado ou cria/reutiliza um pool persistente com keep-alive."""
        if self.http is not None:
            return self.http
        with self._lock_cliente:
            if self._http_proprio is None or self._http_proprio.is_closed:
                max_conn = max(20, self.cfg.sof_api_concorrencia * 2)
                max_keepalive = max(10, self.cfg.sof_api_concorrencia)
                self._http_proprio = httpx.Client(
                    timeout=self.cfg.sof_api_timeout_s,
                    limits=httpx.Limits(
                        max_connections=max_conn,
                        max_keepalive_connections=max_keepalive,
                    ),
                )
            return self._http_proprio

    def fechar(self) -> None:
        """Fecha o cliente HTTP interno, se tiver sido criado por esta instância."""
        with self._lock_cliente:
            if self._http_proprio is not None and not self._http_proprio.is_closed:
                self._http_proprio.close()
            self._http_proprio = None

    def _aguardar_rate_limit(self) -> None:
        intervalo_minimo = 1.0 / self.cfg.sof_api_requisicoes_por_segundo
        with self._lock_rate_limit:
            if self._ultima_requisicao_em is not None:
                decorrido = self._relogio() - self._ultima_requisicao_em
                espera = intervalo_minimo - decorrido
                if espera > 0:
                    self._dormir(espera)
            self._ultima_requisicao_em = self._relogio()

    def _requisitar_pagina(
        self,
        cliente: httpx.Client,
        *,
        url: str,
        params: dict[str, str],
        headers: dict[str, str],
        token: str,
        endpoint_nome: str,
        num_pagina: int,
    ) -> httpx.Response:
        max_tentativas = self.cfg.sof_api_max_tentativas
        ultimo_erro: Exception | None = None
        url_prevista = _sanitizar_url(str(httpx.URL(url, params=params)), token)

        for tentativa in range(1, max_tentativas + 1):
            self._aguardar_rate_limit()
            try:
                resposta = cliente.get(url, params=params, headers=headers)
            except httpx.RequestError as exc:
                ultimo_erro = exc
                if tentativa < max_tentativas:
                    self._dormir(self._backoff_base_s * (2 ** (tentativa - 1)))
                    continue
                detalhe = _sanitizar_texto(str(exc), token)
                raise ErroRequisicao(
                    f"Falha de rede em {endpoint_nome!r} (página {num_pagina}) "
                    f"após {max_tentativas} tentativas: {detalhe}",
                    url_sem_credencial=url_prevista,
                    http_status=None,
                ) from exc

            url_resposta = _sanitizar_url(str(resposta.request.url), token)
            status_http = resposta.status_code
            if status_http in (408, 429) or 500 <= status_http <= 599:
                if tentativa < max_tentativas:
                    self._dormir(self._backoff_base_s * (2 ** (tentativa - 1)))
                    continue
                raise ErroRequisicao(
                    f"HTTP {status_http} persistente em {endpoint_nome!r} "
                    f"(página {num_pagina}) após {max_tentativas} tentativas.",
                    url_sem_credencial=url_resposta,
                    http_status=status_http,
                )

            if not (200 <= status_http <= 299):
                raise ErroRequisicao(
                    f"HTTP {status_http} não recuperável em {endpoint_nome!r} "
                    f"(página {num_pagina}).",
                    url_sem_credencial=url_resposta,
                    http_status=status_http,
                )

            return resposta

        raise ErroRequisicao(
            f"Falha ao consultar {endpoint_nome!r} (página {num_pagina}).",
            url_sem_credencial=url_prevista,
            http_status=None,
        ) from ultimo_erro

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        """Extrai todas as páginas consecutivas (``numPagina=1..qtdPaginas``) de ``pedido``.

        Raises:
            ErroConfiguracao: se ``SMDHC_SOF_API_TOKEN`` não estiver configurado.
            ErroIntegridadeInterna: se ``pedido.endpoint`` não pertencer à origem ``SOF_API``.
            ErroRequisicao: se a requisição falhar após as tentativas ou retornar JSON inválido.
        """
        espec = ESPECIFICACOES[pedido.endpoint]
        if (
            espec.metodo is not MetodoRequisicao.GET
            or espec.origem is not OrigemDado.SOF_API
            or espec.caminho is None
        ):
            raise ErroIntegridadeInterna(
                f"O endpoint {pedido.endpoint.value!r} não é um endpoint GET da API-SOF."
            )

        token = self.cfg.token_sof()
        url_endpoint = f"{self.cfg.sof_api_base_url}/{espec.caminho.lstrip('/')}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

        cliente = self._obter_cliente()
        num_pagina = pedido.pagina_inicial
        while True:
            params = {**pedido.parametros, "numPagina": str(num_pagina)}
            iniciado_em = datetime.now(UTC)
            try:
                resposta = self._requisitar_pagina(
                    cliente,
                    url=url_endpoint,
                    params=params,
                    headers=headers,
                    token=token,
                    endpoint_nome=pedido.endpoint.value,
                    num_pagina=num_pagina,
                )
            except ErroRequisicao as exc:
                if exc.iniciado_em is None:
                    exc.iniciado_em = iniciado_em
                if exc.finalizado_em is None:
                    exc.finalizado_em = max(iniciado_em, datetime.now(UTC))
                raise

            finalizado_em = max(iniciado_em, datetime.now(UTC))
            url_sem_credencial = _sanitizar_url(str(resposta.request.url), token)
            status_code = resposta.status_code

            try:
                try:
                    payload = json.loads(resposta.text, parse_float=Decimal)
                except json.JSONDecodeError as exc:
                    raise ErroRequisicao(
                        f"Corpo JSON inválido em {pedido.endpoint.value!r} "
                        f"(página {num_pagina}): {exc.msg}"
                    ) from exc

                if not isinstance(payload, dict):
                    raise ErroRequisicao(
                        f"O envelope JSON de {pedido.endpoint.value!r} "
                        f"(página {num_pagina}) deve ser um objeto."
                    )

                try:
                    envelope = EnvelopeSof.model_validate(payload)
                except ValidationError as exc:
                    raise ErroRequisicao(
                        f"Envelope SOF inválido em {pedido.endpoint.value!r} (página {num_pagina})."
                    ) from exc

                status_sof = _traduzir_status_sof(envelope.metadados.status)
                qtd_paginas = envelope.metadados.qtd_paginas
                registros = _extrair_registros_envelope(payload, espec, status_sof)
            except ErroRequisicao as exc:
                if exc.url_sem_credencial is None:
                    exc.url_sem_credencial = url_sem_credencial
                if exc.http_status is None:
                    exc.http_status = status_code
                if exc.iniciado_em is None:
                    exc.iniciado_em = iniciado_em
                if exc.finalizado_em is None:
                    exc.finalizado_em = finalizado_em
                raise

            yield PaginaBruta(
                pedido=pedido,
                num_pagina=num_pagina,
                metodo=MetodoRequisicao.GET,
                url_sem_credencial=url_sem_credencial,
                http_status=status_code,
                status_sof=status_sof,
                mensagem_sof=envelope.metadados.mensagem_erro,
                qtd_paginas=qtd_paginas,
                payload=payload,
                registros=registros,
                iniciado_em=iniciado_em,
                finalizado_em=finalizado_em,
            )

            if status_sof is not StatusSof.OK or qtd_paginas <= num_pagina:
                break
            num_pagina += 1
