"""Contratos dos pipelines: ``PedidoCarga``, ``Pipeline`` e a base ``PipelineBase``.

``PedidoCarga`` descreve **o que** carregar (um endpoint, a competência e, nas fontes de arquivo, o
arquivo). ``Pipeline`` é o contrato de quem sabe **como** carregar um grupo de endpoints.
Os dois ficam aqui, e não em ``domain/modelos.py``, porque pertencem à camada de orquestração.
``PipelineBase`` só guarda as dependências que todos os pipelines por domínio recebem, para que
as classes concretas não repitam o construtor.

Decisões que o plano ou o DDL não fixam
---------------------------------------
- **Arquivo** (coerente com ``PedidoExtracao``): obrigatório quando o método do endpoint em
  ``ESPECIFICACOES`` é ``FILE`` e proibido quando é ``GET``.
- **Data de extração** (``data_extracao``): só faz sentido nos CSVs do PAINEL (``FILE``), onde a
  competência vem da data de extração. É opcional: se faltar, o pipeline a deriva do arquivo
  (por exemplo do nome ou do conteúdo) antes de transformar; essa derivação não é feita aqui.
  Em endpoints ``GET`` o campo é aceito e ignorado.
- **Competência obrigatória**: **não** é imposta aqui. Os endpoints de ``ESPECIFICACOES`` não
  permitem uma regra única: 30 dos 31 têm ``chave_ano``, mas só 7 têm também ``chave_mes``;
  ``credores`` não tem ``chave_ano`` e não depende de competência; e nos CSVs do PAINEL a
  competência pode vir da data de extração.
  Pendência: quem planeja as requisições (``PlanejadorRequisicoes``, Task 10.2) deve recusar
  ``competencia is None`` nos endpoints cujos parâmetros obrigatórios incluem ano ou mês, e o
  pipeline deve recusá-la quando não puder derivá-la de ``data_extracao``.
- **Finalidade**: ``PUBLICACAO`` por padrão; só cargas de publicação alimentam as views canônicas.
"""

from __future__ import annotations

import calendar
import contextlib
import itertools
import logging
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar, Final, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, model_validator

from smdhc_etl.audit import RegistradorCarga
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import ChaveNatural
from smdhc_etl.domain.enums import (
    FinalidadeRequisicao,
    MetodoRequisicao,
    OrigemDado,
    StatusSof,
    TipoCarga,
)
from smdhc_etl.domain.modelos import (
    ContextoCarga,
    ContextoTransformacao,
    PaginaBruta,
    PedidoExtracao,
    ReferenciaRequisicao,
    ResumoCarga,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.errors import ErroIntegridadeInterna, ErroRequisicao, ErroSmdhc
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.extractors.painel_csv import data_extracao as data_extracao_arquivo
from smdhc_etl.pipelines.planejamento import PlanejadorRequisicoes
from smdhc_etl.transformers.base import Transformador
from smdhc_etl.transformers.facts import LinhaFato, LinhaPonte
from smdhc_etl.transformers.registro import TRANSFORMADORES
from smdhc_etl.utils.hashes import hash_parametros

__all__ = ["PedidoCarga", "Pipeline", "PipelineBase"]

_log = logging.getLogger(__name__)

_FUSO_PADRAO: Final = "America/Sao_Paulo"

_COLUNAS_COM_DEFAULT_DE_DATA: Final = frozenset(
    {"data_inicial", "data_final", "data_extracao_fonte", "data_referencia"}
)
"""Colunas ``NOT NULL DEFAULT CURRENT_DATE``: ``None`` no modelo significa omitir a coluna."""


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _ultimo_dia(competencia: Competencia) -> date:
    return date(
        competencia.ano,
        competencia.mes,
        calendar.monthrange(competencia.ano, competencia.mes)[1],
    )


_CHAVE_UNICA_NA_CARGA: Final[Mapping[str, tuple[str, ...]]] = {
    "f_contrato_evento": ("sk_contrato", "cod_origem_dado", "nk_evento"),
    "f_empenho_snapshot_mensal": ("sk_empenho", "ano_referencia", "mes_referencia"),
}
"""Tabelas cujo ``UNIQUE`` por ``id_carga`` vale para a carga inteira (todas as páginas e
requisições): a linha repetida é descartada, e a primeira vale. Colunas na forma gravada."""


@dataclass
class _Baixado:
    """Páginas de um pedido baixadas por uma thread, e a exceção que interrompeu o download."""

    paginas: list[PaginaBruta]
    erro: Exception | None = None

    def reproduzir(self) -> Iterator[PaginaBruta]:
        """Devolve as páginas na ordem e, no fim, levanta o erro, como ``Extrator.extrair``."""
        yield from self.paginas
        if self.erro is not None:
            raise self.erro


def _baixar(extrator: Extrator, pedido: PedidoExtracao) -> _Baixado:
    """Consome ``extrator.extrair(pedido)`` numa thread e guarda o erro para a principal."""
    paginas: list[PaginaBruta] = []
    try:
        for pagina in extrator.extrair(pedido):
            paginas.append(pagina)
    except Exception as erro:
        return _Baixado(paginas, erro)
    return _Baixado(paginas)


@dataclass
class _Totais:
    """Linhas confirmadas pela carga (somadas só depois do ``commit`` de cada página)."""

    inseridas: int = 0
    atualizadas: int = 0
    registros: int = 0
    """Registros já lidos nas páginas da carga: vira ``offset_ordinal`` da página seguinte."""
    chaves_unicas: set[tuple[Any, ...]] = field(default_factory=set)
    """Chaves ``UNIQUE`` por carga já gravadas (ver ``_CHAVE_UNICA_NA_CARGA``), entre páginas."""


class PedidoCarga(BaseModel):
    """O que carregar: um endpoint, a competência e, nas fontes de arquivo, o arquivo.

    - ``endpoint``: endpoint (ou fonte de arquivo) a carregar.
    - ``competencia``: mês de competência; ``None`` para endpoints sem competência ou quando o
      pipeline a deriva de ``data_extracao`` (ver a docstring do módulo sobre a pendência).
    - ``arquivo``: CSV de entrada; obrigatório no método ``FILE`` e proibido no método ``GET``.
    - ``data_extracao``: data de extração do CSV do PAINEL; opcional (derivada depois quando
      falta) e ignorada em ``GET``.
    - ``finalidade``: finalidade das requisições da carga.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    endpoint: Endpoint
    competencia: Competencia | None = None
    arquivo: Path | None = None
    data_extracao: date | None = None
    finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO

    @model_validator(mode="after")
    def _validar_arquivo(self) -> PedidoCarga:
        metodo = ESPECIFICACOES[self.endpoint].metodo
        if metodo is MetodoRequisicao.FILE and self.arquivo is None:
            raise ValueError(f"o endpoint {self.endpoint.value} é de arquivo e exige 'arquivo'")
        if metodo is MetodoRequisicao.GET and self.arquivo is not None:
            raise ValueError(f"o endpoint {self.endpoint.value} é da API e não aceita 'arquivo'")
        return self


class Pipeline(Protocol):
    """Carrega um grupo de endpoints: do pedido até a carga finalizada.

    ``endpoints`` é o conjunto de endpoints que a classe atende (atributo de classe, lido sem
    instanciar); ``PIPELINES`` em ``pipelines/orquestrador.py`` mapeia cada endpoint para a classe
    cujo ``endpoints`` o contém, e cada endpoint de ``escopo_fase1`` tem exatamente uma.
    """

    endpoints: ClassVar[frozenset[Endpoint]]

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Executa a carga do ``pedido`` e devolve o resumo da carga finalizada.

        Fluxo (implementado em ``PipelineBase._executar_carga``):

        1. **Abrir** a carga com ``RegistradorCarga.abrir`` (unidade própria, commit imediato),
           depois de validar que ``pedido.endpoint`` está em ``endpoints`` e de determinar a
           competência (nos CSVs do painel, a da data de extração).
        2. **Planejar**: montar os ``PedidoExtracao`` (parâmetros por endpoint) com o
           ``PlanejadorRequisicoes``; nas fontes de arquivo, o pedido de extração leva o
           ``arquivo`` e os parâmetros ``anoReferencia``/``mesReferencia`` da competência.
        3. **Extrair**: obter as ``PaginaBruta`` (páginas da API-SOF ou o arquivo inteiro). Uma
           requisição que falha depois das tentativas (``ErroRequisicao``) vira uma página
           ``ERRO_HTTP`` registrada, e a carga segue para o próximo pedido (termina ``PARCIAL``).
        4. **Registrar**: ``RegistradorCarga.registrar_pagina`` para cada página, com o status
           final e o payload; nunca ``PENDENTE``.
        5. **Transformar**: converter os registros em linhas de dimensão e de fato; registros
           inválidos viram ``RegistroRejeitado`` e vão para
           ``RegistradorCarga.registrar_rejeitados``.
        6. **Resolver dimensões**: obter as chaves substitutas (``sk``) em
           ``UnidadeDeTrabalho.dimensoes``; chave sem membro declarado é erro de programação
           (``ErroIntegridadeInterna``), nunca ``NULL`` nem ``-1`` em silêncio.
        7. **Inserir fatos**: gravar em ``UnidadeDeTrabalho.fatos``, numa transação de dados por
           página (commit ao fim da página, rollback da página se houve exceção). As pontes
           passam por ``sincronizar_ponte``, que mantém a vigência.
        8. **Finalizar**: ``RegistradorCarga.finalizar`` com as linhas confirmadas (fatos e pontes
           inseridos; membros reais de dimensão gravados contam como atualizados) e a exceção,
           se houve; devolve o ``ResumoCarga`` com ``SUCESSO``, ``PARCIAL`` ou ``ERRO`` (regras em
           ``audit``). Um ``ErroSmdhc`` (configuração, requisição, carga, integridade) encerra a
           carga como ``ERRO`` e o resumo é devolvido; outra exceção também encerra a carga e
           é repassada.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não é atendido por este pipeline.
            ErroCarga: se o arquivo do painel não existe (antes de abrir a carga) ou se a
                finalização da carga falha.
        """
        ...


class PipelineBase:
    """Dependências e fluxo comuns dos pipelines por domínio (``pipelines/{catalogos,...}.py``).

    O construtor só guarda o que recebe, sem abrir conexão, arquivo nem rede. Cada subclasse
    declara ``endpoints`` e implementa ``executar`` chamando ``_executar_carga``, que segue o
    fluxo de ``Pipeline.executar``; as dependências que não usa (por exemplo, o extrator do
    PAINEL num pipeline só de API) ficam sem uso.

    Attributes:
        endpoints: endpoints atendidos pela subclasse; a base declara o conjunto vazio.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset()

    def __init__(
        self,
        *,
        registrador: RegistradorCarga,
        fabrica_uow: Callable[[], UnidadeDeTrabalho],
        extratores: Mapping[OrigemDado, Extrator],
        planejador: PlanejadorRequisicoes,
        cod_empresa_escopo: str,
        fuso: str = _FUSO_PADRAO,
        diretorio_painel: Path = Path("."),
        relogio: Callable[[], datetime] = _agora_utc,
        rodadas_repescagem: int = 0,
        espera_repescagem_s: float = 0.0,
        dormir: Callable[[float], None] = time.sleep,
        concorrencia: int = 1,
    ) -> None:
        """Guarda as dependências, sem I/O.

        Args:
            registrador: ciclo de vida da carga (``abrir``, ``registrar_pagina``,
                ``registrar_rejeitados`` e ``finalizar``).
            fabrica_uow: devolve uma ``UnidadeDeTrabalho`` nova por transação de dados; o
                pipeline a usa com ``with`` (uma transação por página, na etapa 7 de
                ``Pipeline.executar``).
            extratores: extrator de cada origem usada pelo pipeline, escolhido por
                ``ESPECIFICACOES[endpoint].origem`` (``SOF_API`` e ``PAINEL``).
            planejador: gera os ``PedidoExtracao`` dos endpoints da API-SOF; os endpoints do
                PAINEL não passam por ele.
            cod_empresa_escopo: empresa do escopo (``Configuracao.escopo_empresa``), que vai para
                ``ContextoCarga`` e ``ContextoTransformacao``; os transformadores não leem a
                configuração.
            fuso: fuso IANA (``Configuracao.fuso``) da data de extração e dos instantes da fonte.
            diretorio_painel: diretório dos CSVs do PAINEL (``Configuracao.painel_diretorio``),
                usado para achar o arquivo e a data de extração quando o caminho é relativo.
            relogio: instante atual com fuso; injetável para testes.
            rodadas_repescagem: quantas vezes, ao fim da carga, repetir os pedidos que falharam
                por erro transitório (``ErroRequisicao.recuperavel``); 0 desliga a repescagem.
            espera_repescagem_s: espera base antes de cada rodada; a rodada ``k`` espera
                ``k * espera_repescagem_s`` segundos.
            dormir: função de espera; injetável para testes.
            concorrencia: quantos pedidos da API-SOF (``GET``) baixar ao mesmo tempo
                (``Configuracao.sof_api_concorrencia``). Só o download é paralelo: o registro, a
                transformação e a gravação seguem numa única thread, na ordem dos pedidos. O
                limite de requisições por segundo continua valendo para todas as threads juntas.
        """
        if rodadas_repescagem < 0 or espera_repescagem_s < 0:
            raise ErroIntegridadeInterna("A repescagem não aceita rodadas nem espera negativas.")
        if concorrencia < 1:
            raise ErroIntegridadeInterna(f"concorrencia deve ser >= 1 (recebido: {concorrencia}).")
        self._registrador = registrador
        self._fabrica_uow = fabrica_uow
        self._extratores = extratores
        self._planejador = planejador
        self._cod_empresa_escopo = cod_empresa_escopo
        self._fuso = fuso
        self._diretorio_painel = diretorio_painel
        self._relogio = relogio
        self._rodadas_repescagem = rodadas_repescagem
        self._espera_repescagem_s = espera_repescagem_s
        self._dormir = dormir
        self._concorrencia = concorrencia

    def __repr__(self) -> str:
        return f"{type(self).__name__}(endpoints={len(self.endpoints)})"

    # --- Fluxo comum ---------------------------------------------------------------------------

    def _executar_carga(self, pedido: PedidoCarga) -> ResumoCarga:
        """Executa o fluxo de ``Pipeline.executar`` para ``pedido`` (ver a docstring lá)."""
        endpoint = pedido.endpoint
        if endpoint not in self.endpoints:
            raise ErroIntegridadeInterna(
                f"{type(self).__name__} não atende o endpoint {endpoint.value}."
            )
        espec = ESPECIFICACOES[endpoint]
        extrator = self._extratores.get(espec.origem)
        if extrator is None:
            raise ErroIntegridadeInterna(
                f"{type(self).__name__} não recebeu extrator para a origem {espec.origem.value}."
            )
        competencia, data_extracao = self._competencia_e_data(pedido)
        contexto = self._registrador.abrir(
            origem=espec.origem,
            endpoint=endpoint,
            competencia=competencia,
            tipo=TipoCarga.SNAPSHOT,
            janela=None if competencia is None else (competencia.inicio, _ultimo_dia(competencia)),
            parametros=self._parametros_carga(pedido, competencia, data_extracao),
        )
        totais = _Totais()
        try:
            transformador: Transformador[Any] = TRANSFORMADORES[endpoint]()
            pendentes = self._processar_lote(
                self._pedidos_extracao(pedido, competencia),
                contexto,
                extrator,
                transformador,
                competencia,
                data_extracao,
                totais,
            )
            pendentes = self._repescar(
                pendentes, contexto, extrator, transformador, competencia, data_extracao, totais
            )
            if pendentes and competencia is not None:
                self._subdividir_pendentes(
                    pendentes,
                    contexto,
                    extrator,
                    transformador,
                    competencia,
                    data_extracao,
                    totais,
                )
        except ErroSmdhc as erro:
            return self._registrador.finalizar(
                contexto,
                linhas_inseridas=totais.inseridas,
                linhas_atualizadas=totais.atualizadas,
                erro=erro,
            )
        except BaseException as erro:
            with contextlib.suppress(Exception):
                self._registrador.finalizar(
                    contexto,
                    linhas_inseridas=totais.inseridas,
                    linhas_atualizadas=totais.atualizadas,
                    erro=erro,
                )
            raise
        return self._registrador.finalizar(
            contexto, linhas_inseridas=totais.inseridas, linhas_atualizadas=totais.atualizadas
        )

    def _competencia_e_data(self, pedido: PedidoCarga) -> tuple[Competencia | None, date]:
        """Competência e data de extração da carga.

        Nos CSVs do PAINEL, a data é ``pedido.data_extracao`` ou a data de modificação do
        arquivo (no fuso da configuração), e a competência, quando não informada, é o mês dessa
        data. Na API-SOF, a data é a de hoje, e a competência é obrigatória nos endpoints com
        ``chave_ano`` (todos, menos ``credores``).
        """
        espec = ESPECIFICACOES[pedido.endpoint]
        if espec.metodo is MetodoRequisicao.FILE:
            data = pedido.data_extracao or self._data_do_arquivo(pedido)
            competencia = pedido.competencia or Competencia(ano=data.year, mes=data.month)
            return competencia, data
        if pedido.competencia is None and espec.chave_ano is not None:
            raise ErroIntegridadeInterna(f"A carga de {pedido.endpoint.value} exige competência.")
        return pedido.competencia, self._relogio().astimezone(ZoneInfo(self._fuso)).date()

    def _data_do_arquivo(self, pedido: PedidoCarga) -> date:
        if pedido.arquivo is None:  # pragma: no cover - PedidoCarga exige o arquivo em FILE
            raise ErroIntegridadeInterna(f"{pedido.endpoint.value} exige arquivo.")
        caminho = pedido.arquivo
        if not (caminho.is_absolute() or caminho.exists()):
            caminho = self._diretorio_painel / caminho
        return data_extracao_arquivo(caminho, self._fuso)

    def _parametros_carga(
        self, pedido: PedidoCarga, competencia: Competencia | None, data_extracao: date
    ) -> dict[str, ValorJson]:
        """Parâmetros gravados em ``controle_carga.parametros`` (sem credenciais)."""
        parametros: dict[str, ValorJson] = {
            "endpoint": pedido.endpoint.value,
            "finalidade": pedido.finalidade.value,
            "data_extracao": data_extracao.isoformat(),
        }
        if competencia is not None:
            parametros["competencia"] = f"{competencia.ano:04d}-{competencia.mes:02d}"
        if pedido.arquivo is not None:
            parametros["arquivo"] = pedido.arquivo.name
        return parametros

    def _pedidos_extracao(
        self, pedido: PedidoCarga, competencia: Competencia | None
    ) -> Sequence[PedidoExtracao]:
        """Pedidos de extração: o arquivo do PAINEL ou as combinações do planejador."""
        espec = ESPECIFICACOES[pedido.endpoint]
        if espec.metodo is MetodoRequisicao.FILE:
            if competencia is None:  # pragma: no cover - _competencia_e_data sempre a define
                raise ErroIntegridadeInterna("carga de arquivo sem competência.")
            parametros: dict[str, str] = {}
            if espec.chave_ano is not None:
                parametros[espec.chave_ano] = str(competencia.ano)
            if espec.chave_mes is not None:
                parametros[espec.chave_mes] = str(competencia.mes)
            return [
                PedidoExtracao(
                    endpoint=pedido.endpoint,
                    parametros=parametros,
                    finalidade=pedido.finalidade,
                    arquivo=pedido.arquivo,
                )
            ]
        if competencia is None:
            # Só ``credores`` chega aqui: o planejador ignora a competência, mas a assinatura
            # exige uma; vale o mês corrente.
            hoje = self._relogio().astimezone(ZoneInfo(self._fuso)).date()
            competencia = Competencia(ano=hoje.year, mes=hoje.month)
        return [
            planejado.model_copy(update={"finalidade": pedido.finalidade})
            for planejado in self._planejador.planejar(pedido.endpoint, competencia)
        ]

    def _processar_pedido(
        self,
        contexto: ContextoCarga,
        extrator: Extrator,
        transformador: Transformador[Any],
        pedido_extracao: PedidoExtracao,
        competencia: Competencia | None,
        data_extracao: date,
        totais: _Totais,
        paginas: Iterable[PaginaBruta] | None = None,
    ) -> PedidoExtracao | None:
        """Consome as páginas de um pedido; falha de requisição vira página ``ERRO_HTTP``.

        ``paginas`` são as páginas já baixadas por ``_processar_lote`` (em paralelo); sem elas, o
        pedido é baixado aqui, com ``extrator.extrair``.

        A página ``ERRO_HTTP`` leva a URL sem credencial, o HTTP status (``None`` em falha de
        rede ou timeout) e os instantes que o extrator anexou ao ``ErroRequisicao``.

        Returns:
            ``None`` se o pedido terminou, ou o pedido a repetir na repescagem (retomando na
            página que falhou) quando a falha é transitória (``ErroRequisicao.recuperavel``).
        """
        pagina_atual = pedido_extracao.pagina_inicial
        fonte = extrator.extrair(pedido_extracao) if paginas is None else paginas
        try:
            for pagina in fonte:
                pagina_atual = pagina.num_pagina + 1
                self._processar_pagina(
                    contexto, transformador, pagina, competencia, data_extracao, totais
                )
        except ErroRequisicao as erro:
            if ESPECIFICACOES[pedido_extracao.endpoint].metodo is not MetodoRequisicao.GET:
                raise
            agora = self._relogio()
            iniciado_em = erro.iniciado_em or agora
            self._registrador.registrar_pagina(
                contexto,
                PaginaBruta(
                    pedido=pedido_extracao,
                    num_pagina=pagina_atual,
                    metodo=MetodoRequisicao.GET,
                    url_sem_credencial=erro.url_sem_credencial,
                    http_status=erro.http_status,
                    status_sof=StatusSof.ERRO_HTTP,
                    mensagem_sof=str(erro),
                    qtd_paginas=None,
                    payload=None,
                    registros=[],
                    iniciado_em=iniciado_em,
                    finalizado_em=max(iniciado_em, erro.finalizado_em or agora),
                ),
            )
            if erro.recuperavel:
                return pedido_extracao.model_copy(update={"pagina_inicial": pagina_atual})
        return None

    def _processar_lote(
        self,
        pedidos: Iterable[PedidoExtracao],
        contexto: ContextoCarga,
        extrator: Extrator,
        transformador: Transformador[Any],
        competencia: Competencia | None,
        data_extracao: date,
        totais: _Totais,
    ) -> list[PedidoExtracao]:
        """Processa ``pedidos`` e devolve os que falharam por erro transitório.

        Nos endpoints ``GET``, com ``concorrencia > 1``, até ``concorrencia`` pedidos são
        baixados ao mesmo tempo, com no máximo ``2 * concorrencia`` pedidos baixados à frente do
        que está sendo gravado. As páginas são gravadas na ordem dos pedidos, como no modo
        sequencial, então ``ordinal_registro`` e o resultado não dependem da ordem de chegada.
        """
        argumentos = (contexto, extrator, transformador)
        falhas: list[PedidoExtracao] = []
        paralelo = (
            self._concorrencia > 1
            and ESPECIFICACOES[contexto.endpoint].metodo is MetodoRequisicao.GET
        )
        if not paralelo:
            for pedido_extracao in pedidos:
                falha = self._processar_pedido(
                    *argumentos, pedido_extracao, competencia, data_extracao, totais
                )
                if falha is not None:
                    falhas.append(falha)
            return falhas

        restantes = iter(pedidos)
        janela = 2 * self._concorrencia
        executor = ThreadPoolExecutor(
            max_workers=self._concorrencia, thread_name_prefix=f"sof-{contexto.endpoint.value}"
        )
        em_voo: deque[tuple[PedidoExtracao, Future[_Baixado]]] = deque()

        def completar_janela() -> None:
            for pedido_extracao in itertools.islice(restantes, janela - len(em_voo)):
                em_voo.append(
                    (pedido_extracao, executor.submit(_baixar, extrator, pedido_extracao))
                )

        try:
            completar_janela()
            while em_voo:
                pedido_extracao, futuro = em_voo.popleft()
                baixado = futuro.result()
                completar_janela()
                falha = self._processar_pedido(
                    *argumentos,
                    pedido_extracao,
                    competencia,
                    data_extracao,
                    totais,
                    paginas=baixado.reproduzir(),
                )
                if falha is not None:
                    falhas.append(falha)
        finally:
            # Erro na gravação (ou Ctrl+C): descarta o que ainda não começou e espera as
            # requisições em andamento terminarem (cada uma limitada pelo timeout do cliente).
            executor.shutdown(wait=True, cancel_futures=True)
        return falhas

    def _repescar(
        self,
        pendentes: list[PedidoExtracao],
        contexto: ContextoCarga,
        extrator: Extrator,
        transformador: Transformador[Any],
        competencia: Competencia | None,
        data_extracao: date,
        totais: _Totais,
    ) -> list[PedidoExtracao]:
        """Repete os pedidos com falha transitória, retomando na página que falhou.

        A rodada ``k`` (de 1 a ``rodadas_repescagem``) espera ``k * espera_repescagem_s``
        segundos e repete os pedidos ainda pendentes. A página que passa a responder substitui
        a linha ``ERRO_HTTP`` da mesma página em ``etl_requisicao`` (``uq_requisicao_pagina``),
        e a auditoria deixa de contá-la como erro. O que continua falhando fica ``ERRO_HTTP`` e é
        devolvido para eventual subdivisão.
        """
        for rodada in range(1, self._rodadas_repescagem + 1):
            if not pendentes:
                return []
            espera = rodada * self._espera_repescagem_s
            _log.warning(
                "Repescagem %d/%d de %s: %d pedido(s) com falha transitória; aguardando %.0fs.",
                rodada,
                self._rodadas_repescagem,
                contexto.endpoint.value,
                len(pendentes),
                espera,
            )
            if espera > 0:
                self._dormir(espera)
            pendentes = self._processar_lote(
                pendentes, contexto, extrator, transformador, competencia, data_extracao, totais
            )
        if pendentes:
            _log.warning(
                "%s: %d pedido(s) seguem com ERRO_HTTP depois da repescagem.",
                contexto.endpoint.value,
                len(pendentes),
            )
        return pendentes

    def _subdividir_pendentes(
        self,
        pendentes: list[PedidoExtracao],
        contexto: ContextoCarga,
        extrator: Extrator,
        transformador: Transformador[Any],
        competencia: Competencia,
        data_extracao: date,
        totais: _Totais,
    ) -> None:
        """Divide pedidos com falha persistente em fatias menores até isolar a combinação quebrada.

        Cada nível roda ``_processar_lote`` uma vez (sem novas rodadas de repescagem nos nós
        intermediários, pois o extrator já retenta cada página). Em ``f_empenho_snapshot_mensal``,
        ``_CHAVE_UNICA_NA_CARGA`` descarta empenhos já gravados antes da página que falhou.
        """
        atuais = pendentes
        while atuais:
            filhos: list[PedidoExtracao] = []
            nao_divididos: list[PedidoExtracao] = []
            for pedido_falho in atuais:
                derivados = list(self._planejador.subdividir(pedido_falho, competencia))
                if derivados:
                    _log.warning(
                        "Subdividindo pedido com falha persistente em %s (%s): %d fatia(s).",
                        contexto.endpoint.value,
                        pedido_falho.parametros,
                        len(derivados),
                    )
                    filhos.extend(derivados)
                else:
                    nao_divididos.append(pedido_falho)
            for folha in nao_divididos:
                _log.warning(
                    "%s: combinação %s segue com falha e não pode mais ser subdividida; pulada.",
                    contexto.endpoint.value,
                    folha.parametros,
                )
            if not filhos:
                return
            atuais = self._processar_lote(
                filhos, contexto, extrator, transformador, competencia, data_extracao, totais
            )

    def _processar_pagina(
        self,
        contexto: ContextoCarga,
        transformador: Transformador[Any],
        pagina: PaginaBruta,
        competencia: Competencia | None,
        data_extracao: date,
        totais: _Totais,
    ) -> None:
        """Registra, transforma e grava uma página numa transação de dados própria."""
        referencia = self._registrador.registrar_pagina(contexto, pagina)
        offset_ordinal = totais.registros
        totais.registros += len(pagina.registros)
        if pagina.status_sof is not StatusSof.OK or not pagina.registros:
            return
        resultado = transformador.transformar(
            pagina.registros,
            ContextoTransformacao(
                id_carga=contexto.id_carga,
                endpoint=contexto.endpoint,
                competencia=competencia,
                data_extracao=data_extracao,
                cod_empresa_escopo=self._cod_empresa_escopo,
                fuso=self._fuso,
                offset_ordinal=offset_ordinal,
                parametros=dict(pagina.pedido.parametros),
            ),
        )
        self._registrador.registrar_rejeitados(contexto, referencia, resultado.rejeitados)
        if resultado.avisos:
            self._registrador.registrar_avisos(contexto, referencia, resultado.avisos)
        if not resultado.membros and not resultado.linhas:
            return
        novas_chaves: set[tuple[Any, ...]] = set()
        with self._fabrica_uow() as uow:
            sks = (
                uow.dimensoes.resolver(resultado.membros, id_carga=contexto.id_carga)
                if resultado.membros
                else {}
            )
            inseridas = self._gravar_linhas(
                uow, resultado.linhas, sks, contexto, referencia, pagina, totais, novas_chaves
            )
        totais.chaves_unicas |= novas_chaves
        totais.inseridas += inseridas
        totais.atualizadas += sum(1 for membro in resultado.membros if not membro.inferido)

    def _gravar_linhas(
        self,
        uow: UnidadeDeTrabalho,
        linhas: Sequence[Any],
        sks: Mapping[ChaveNatural, int],
        contexto: ContextoCarga,
        referencia: ReferenciaRequisicao,
        pagina: PaginaBruta,
        totais: _Totais,
        novas_chaves: set[tuple[Any, ...]],
    ) -> int:
        """Grava as linhas por tabela: fatos via COPY, pontes via ``sincronizar_ponte``.

        As tabelas de ``_CHAVE_UNICA_NA_CARGA`` descartam a linha cuja chave já saiu em página
        anterior (``totais``) ou nesta (``novas_chaves``, só confirmada após o ``commit``).
        """
        por_tabela: dict[type[LinhaFato] | type[LinhaPonte], list[dict[str, Any]]] = {}
        for linha in linhas:
            if not isinstance(linha, (LinhaFato, LinhaPonte)):
                raise ErroIntegridadeInterna(f"Linha de tipo inesperado: {type(linha).__name__}.")
            registro = _linha_para_banco(linha, sks, contexto, referencia, pagina)
            colunas_chave = _CHAVE_UNICA_NA_CARGA.get(type(linha).TABELA)
            if colunas_chave is not None:
                chave = (type(linha).TABELA, *(registro[c] for c in colunas_chave))
                if chave in totais.chaves_unicas or chave in novas_chaves:
                    continue
                novas_chaves.add(chave)
            por_tabela.setdefault(type(linha), []).append(registro)
        gravadas = 0
        for modelo, registros in por_tabela.items():
            if issubclass(modelo, LinhaPonte):
                dono = next(nome for nome in modelo.model_fields if nome.startswith("sk_"))
                grupo = (
                    (dono, "cod_origem_dado")
                    if "cod_origem_dado" in modelo.COLUNAS_CONTEXTO
                    else (dono,)
                )
                gravadas += uow.fatos.sincronizar_ponte(
                    modelo.TABELA, registros, id_carga=contexto.id_carga, colunas_grupo=grupo
                )
                continue
            # Colunas com DEFAULT omitidas mudam o conjunto de colunas do COPY: um COPY por
            # conjunto de colunas.
            por_colunas: dict[frozenset[str], list[dict[str, Any]]] = {}
            for registro in registros:
                por_colunas.setdefault(frozenset(registro), []).append(registro)
            for grupo_linhas in por_colunas.values():
                gravadas += uow.fatos.inserir(modelo.TABELA, grupo_linhas)
        return gravadas


def _linha_para_banco(
    linha: LinhaFato | LinhaPonte,
    sks: Mapping[ChaveNatural, int],
    contexto: ContextoCarga,
    referencia: ReferenciaRequisicao,
    pagina: PaginaBruta,
) -> dict[str, Any]:
    """Converte a linha do transformador nas colunas do COPY.

    - ``sk_*``: a ``ChaveNatural`` vira o ``sk`` resolvido; ``None`` fica ``None`` (o repositório
      grava -1 ou ``NULL``). Chave sem ``sk`` é ``ErroIntegridadeInterna``.
    - ``data_*`` com ``DEFAULT CURRENT_DATE`` e valor ``None`` são omitidas (vale o default).
    - Enums viram o valor gravado.
    - As colunas de ``COLUNAS_CONTEXTO`` vêm da carga, da requisição e da página.
    """
    modelo = type(linha)
    dados: dict[str, Any] = {}
    for nome in modelo.model_fields:
        valor = getattr(linha, nome)
        if nome.startswith("sk_"):
            if isinstance(valor, ChaveNatural):
                sk = sks.get(valor)
                if sk is None:
                    raise ErroIntegridadeInterna(
                        f"{modelo.TABELA}.{nome}: a chave {valor!r} não foi resolvida."
                    )
                valor = sk
            dados[nome] = valor
            continue
        if valor is None and nome in _COLUNAS_COM_DEFAULT_DE_DATA:
            continue
        dados[nome] = valor.value if isinstance(valor, Enum) else valor
    contexto_colunas: dict[str, Any] = {
        "id_carga": contexto.id_carga,
        "id_requisicao": referencia.id_requisicao,
        "cod_origem_dado": contexto.origem.value,
        "extraido_em": pagina.finalizado_em,
        "hash_filtros": hash_parametros(pagina.pedido.parametros),
    }
    for coluna in modelo.COLUNAS_CONTEXTO:
        dados[coluna] = contexto_colunas[coluna]
    return dados
