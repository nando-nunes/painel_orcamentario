"""Auditoria do ciclo da carga: ``RegistradorCarga``.

Abre a carga, registra páginas e rejeições, finaliza com ``SUCESSO``, ``PARCIAL`` ou ``ERRO`` e
encerra cargas órfãs.

``RegistradorCarga`` é o contrato usado pelos pipelines. ``GerenciadorAuditoria`` é a implementação
sobre uma fábrica de ``UnidadeDeTrabalho``; nesta fase os métodos de I/O são stubs
(``NotImplementedError``) e documentam o comportamento esperado. ``calcular_status`` e
``gerar_codigo_execucao`` são funções puras (sem I/O), também stubs, para que a Task 10.3 as teste
como ``xfail`` estrito.

Ciclo de vida e transações
--------------------------
Três momentos, cada um com a sua unidade de trabalho, todas abertas pela fábrica recebida no
construtor:

1. ``abrir``: unidade **própria**, com ``commit`` imediato. A carga (``EM_ANDAMENTO``) existe no
   banco mesmo que a transação de dados do pipeline falhe depois.
2. ``registrar_pagina`` e ``registrar_rejeitados``: **uma unidade própria por chamada**, com
   ``commit`` ao sair. Decisão adotada (o plano deixava aberta a alternativa de participar da
   transação de dados do pipeline):

   - a página é gravada uma única vez, já com o status final e o payload, na mesma unidade; nunca
     existe linha ``PENDENTE`` (``PaginaBruta`` recusa ``PENDENTE``), então o trigger
     ``trg_carga_validar_finalizacao`` nunca é acionado por requisição pendente;
   - cada página é uma linha com ``uq_requisicao_pagina`` (carga, endpoint, parâmetros, página):
     o ``commit`` por página deixa a trilha de auditoria completa mesmo quando a transação de
     dados (dimensões e fatos) é revertida, e uma página repetida falha como ``ErroCarga``, sem
     deixar a unidade da transação de dados "suja" por uma violação de unicidade;
   - o rejeitado referencia a requisição por FK composta (``fk_erro_requisicao_carga``), então
     a requisição precisa estar confirmada antes das rejeições, o que o ``commit`` por página
     garante.

   Consequência: uma carga que termina ``ERRO`` por falha na transação de dados pode ter
   requisições e rejeições confirmadas. É o desejado: as views canônicas só escolhem cargas
   ``SUCESSO`` e ``PARCIAL``, e o diagnóstico precisa dessas linhas.
3. ``finalizar``: unidade **própria**, aberta depois do ``commit`` ou do ``rollback`` da transação
   de dados do pipeline.

Regras de status final da carga
-------------------------------
Aplicadas por ``calcular_status`` e usadas por ``GerenciadorAuditoria.finalizar``. Precedência:
``ERRO`` > ``PARCIAL`` > ``SUCESSO``.

- ``ERRO``: houve exceção, **ou** nenhuma página terminou bem-sucedida (inclui o caso de zero
  páginas registradas).
- ``PARCIAL``: não é ``ERRO`` e alguma página terminou em ``ERRO_HTTP`` ou ``ERRO_SOF``, **ou**
  houve ao menos uma linha rejeitada (``erro_registro_carga``).
- ``SUCESSO``: nos demais casos.

``SEM_REGISTROS`` (ambiguidade): o plano diz "``ERRO`` se nenhuma página ``OK``". Interpretação
adotada: **``SEM_REGISTROS`` conta como página bem-sucedida**, porque é uma resposta válida da
fonte (2xx, exigido por ``chk_requisicao_status_http``) para uma consulta legitimamente vazia, por
exemplo uma competência sem reservas. Tratá-la como falha tornaria ``ERRO`` toda carga de um mês
sem movimento. Logo, "nenhuma página bem-sucedida" significa nenhuma página ``OK`` nem
``SEM_REGISTROS``. Uma carga só com páginas ``SEM_REGISTROS`` termina ``SUCESSO``. Se a leitura
literal for preferida (``SEM_REGISTROS`` não conta), basta mudar ``calcular_status``; nada mais
depende disso.

``CANCELADO`` nunca é produzido por ``calcular_status`` nem por ``finalizar``: fica reservado a
uma interrupção deliberada e explícita (por exemplo um comando de cancelamento do operador),
que não existe nesta fase. ``KeyboardInterrupt`` e outras exceções que chegam a ``finalizar``
valem como ``erro`` e geram ``ERRO``. ``encerrar_orfas`` fecha as órfãs como ``ERRO``, não como
``CANCELADO``, porque não se sabe se a execução foi cancelada ou caiu.

Contagens (``ContagensCarga``)
------------------------------
O ``GerenciadorAuditoria`` acumula em memória, por ``id_carga``, e só soma depois que o ``commit``
da respectiva unidade tem sucesso:

- ``qtd_requisicoes``: páginas registradas por ``registrar_pagina`` (uma linha de
  ``etl_requisicao`` cada, incluindo páginas de erro); a ``vw_qualidade_carga`` compara esse valor
  com as linhas registradas;
- ``qtd_linhas_lidas``: soma de ``len(pagina.registros)`` das páginas registradas;
- ``qtd_linhas_rejeitadas``: soma dos valores devolvidos por ``registrar_rejeitados``;
- ``qtd_linhas_inseridas`` e ``qtd_linhas_atualizadas``: o registrador não as conhece (vêm da
  gravação dos fatos e das dimensões, feita pelo pipeline). O pipeline as informa em
  ``finalizar(..., linhas_inseridas=..., linhas_atualizadas=...)``. Se a transação de dados foi
  revertida, o pipeline informa zero.

Formato de ``codigo_execucao``
------------------------------
``"<origem>:<endpoint>:<AAAA-MM>:<uuid curto>"``, por exemplo
``"SOF_API:empenhos:2026-03:a1b2c3d4"``. Coluna ``VARCHAR(100)`` ``UNIQUE``.

- ``<origem>``: ``OrigemDado.value``; ``<endpoint>``: ``Endpoint.value`` (sem ``:``);
- ``<AAAA-MM>``: ano com 4 dígitos e mês com 2 da ``Competencia``;
- ``<uuid curto>``: os 8 primeiros caracteres hexadecimais (minúsculos) de um ``uuid4``;
- **endpoint sem competência** (``competencia is None``): o campo vale o literal
  ``"sem-competencia"``, por exemplo ``"SOF_API:credores:sem-competencia:a1b2c3d4"``. Foi
  preferido à data de hoje porque não finge ser uma competência e não depende de relógio;
- tamanho máximo possível hoje: 8 (origem) + 25 (maior endpoint) + 15 (``sem-competencia``) + 8 +
  3 separadores = 59 caracteres, abaixo do limite de 100. Colisão de ``uuid curto`` com o mesmo
  prefixo é improvável (32 bits) e aparece como ``ErroCarga`` do ``UNIQUE``; ``abrir`` não tenta de
  novo.

``ano_referencia`` e ``mes_referencia`` de ``etl_requisicao``
-------------------------------------------------------------
O ``RegistradorCarga`` **não** os calcula. O repositório (``RepositorioCarga.inserir_requisicao``)
os extrai de ``pagina.pedido.parametros`` com ``ESPECIFICACOES[endpoint].chave_ano`` e
``ESPECIFICACOES[endpoint].chave_mes``; endpoint sem chave, ou pedido sem esse parâmetro, grava
``NULL``. O trigger ``validar_origem_requisicao`` confere o resultado.

Dependência de repositório (cargas órfãs)
-----------------------------------------
``RepositorioCarga`` **não** tem operação para fechar cargas ``EM_ANDAMENTO`` antigas, e
``atualizar_status`` exige um ``id_carga`` conhecido. ``encerrar_orfas`` precisa de um método novo
(a ser criado quando a Task 10 for implementada de verdade; esta fase não altera os
repositórios)::

    def encerrar_orfas(self, *, iniciadas_antes_de: datetime, mensagem_erro: str) -> int: ...

com um único ``UPDATE dw_smdhc.controle_carga SET status = 'ERRO', finalizado_em =
CURRENT_TIMESTAMP, mensagem_erro = %s WHERE status = 'EM_ANDAMENTO' AND iniciado_em < %s`` e
devolve ``rowcount``. O trigger ``trg_carga_validar_finalizacao`` só age em ``SUCESSO`` e
``PARCIAL``, então ``ERRO`` é aceito (``chk_carga_status_periodo`` exige ``finalizado_em``, que o
``UPDATE`` preenche). As contagens da órfã ficam como estavam no banco (zeros), porque o
acumulado em memória se perdeu com o processo.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import OrigemDado, StatusCarga, StatusSof, TipoCarga
from smdhc_etl.domain.modelos import (
    ContextoCarga,
    PaginaBruta,
    ReferenciaRequisicao,
    RegistroRejeitado,
    ResumoCarga,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson

__all__ = [
    "GerenciadorAuditoria",
    "RegistradorCarga",
    "calcular_status",
    "gerar_codigo_execucao",
]


def calcular_status(
    *,
    paginas_por_status: Mapping[StatusSof, int],
    qtd_rejeitados: int,
    houve_excecao: bool,
) -> StatusCarga:
    """Calcula o status final de uma carga a partir do que ela registrou (função pura).

    Regras, em ordem de precedência (``ERRO`` > ``PARCIAL`` > ``SUCESSO``):

    1. ``ERRO``, se ``houve_excecao`` ou se nenhuma página terminou bem-sucedida, isto é, a soma
       de ``OK`` e ``SEM_REGISTROS`` é zero (inclui o caso sem páginas). ``SEM_REGISTROS`` conta
       como bem-sucedida (ver a docstring do módulo).
    2. ``PARCIAL``, se há páginas ``ERRO_HTTP`` ou ``ERRO_SOF``, ou ``qtd_rejeitados > 0``.
    3. ``SUCESSO``, nos demais casos.

    Nunca devolve ``EM_ANDAMENTO`` nem ``CANCELADO``.

    Args:
        paginas_por_status: quantas páginas registradas terminaram em cada ``StatusSof``; chaves
            ausentes valem zero. ``PENDENTE`` não ocorre (``PaginaBruta`` o recusa); se vier com
            valor positivo, é erro de programação (``ErroIntegridadeInterna``).
        qtd_rejeitados: linhas gravadas em ``erro_registro_carga`` na carga (>= 0).
        houve_excecao: se o pipeline terminou por exceção.

    Returns:
        ``StatusCarga.SUCESSO``, ``StatusCarga.PARCIAL`` ou ``StatusCarga.ERRO``.

    Raises:
        ErroIntegridadeInterna: se algum valor é negativo ou há página ``PENDENTE``.
        NotImplementedError: sempre, nesta fase.

    Exemplos testados na 10.3 (entrada → saída)::

        {OK: 3}, 0, False                  → SUCESSO
        {OK: 2, SEM_REGISTROS: 1}, 0, False → SUCESSO
        {SEM_REGISTROS: 1}, 0, False       → SUCESSO  (interpretação adotada)
        {OK: 3}, 5, False                  → PARCIAL  (linhas rejeitadas)
        {OK: 2, ERRO_HTTP: 1}, 0, False    → PARCIAL
        {OK: 2, ERRO_SOF: 1}, 4, False     → PARCIAL
        {ERRO_HTTP: 2}, 0, False           → ERRO     (nenhuma página bem-sucedida)
        {}, 0, False                       → ERRO     (nenhuma página)
        {OK: 3}, 0, True                   → ERRO     (exceção vence tudo)
        {OK: 3, ERRO_SOF: 1}, 2, True      → ERRO
    """
    raise NotImplementedError


def gerar_codigo_execucao(
    *,
    origem: OrigemDado,
    endpoint: Endpoint,
    competencia: Competencia | None,
    identificador: uuid.UUID,
) -> str:
    """Monta o ``codigo_execucao`` ``"<origem>:<endpoint>:<AAAA-MM>:<uuid curto>"`` (função pura).

    Recebe o ``uuid`` pronto para ficar determinística e testável; quem sorteia é
    ``GerenciadorAuditoria`` (``uuid.uuid4`` por padrão). O resultado tem no máximo 100
    caracteres (``VARCHAR(100)``).

    Args:
        origem: origem da carga; entra como ``origem.value``.
        endpoint: endpoint da carga; entra como ``endpoint.value``.
        competencia: competência da carga; ``None`` gera o campo literal ``sem-competencia``.
        identificador: uuid de onde saem os 8 primeiros caracteres hexadecimais minúsculos
            (``identificador.hex[:8]``).

    Returns:
        O código de execução.

    Raises:
        NotImplementedError: sempre, nesta fase.

    Exemplos testados na 10.3 (entrada → saída)::

        SOF_API, empenhos, Competencia(2026, 3), UUID("a1b2c3d4-...")
            → "SOF_API:empenhos:2026-03:a1b2c3d4"
        SOF_API, credores, None, UUID("a1b2c3d4-...")
            → "SOF_API:credores:sem-competencia:a1b2c3d4"
        PAINEL, PAINEL_DOTACOES, Competencia(2026, 11), UUID("00ff00ff-...")
            → "PAINEL:PAINEL_DOTACOES:2026-11:00ff00ff"
    """
    raise NotImplementedError


class RegistradorCarga(Protocol):
    """Contrato do ciclo de vida de uma carga: abrir, registrar, finalizar e limpar órfãs.

    Uso esperado por um pipeline::

        contexto = registrador.abrir(...)                       # commit imediato
        try:
            ...  # extrair, e para cada página:
            ref = registrador.registrar_pagina(contexto, pagina)
            registrador.registrar_rejeitados(contexto, ref, rejeitados)
            ...  # transformar, resolver dimensões e inserir fatos (transação de dados)
        except BaseException as erro:
            registrador.finalizar(contexto, erro=erro)
            raise
        return registrador.finalizar(contexto, linhas_inseridas=n, linhas_atualizadas=m)

    Regras de status final (``ERRO`` > ``PARCIAL`` > ``SUCESSO``; ``SEM_REGISTROS`` conta como
    página bem-sucedida; ``CANCELADO`` nunca é produzido aqui): ver a docstring do módulo e de
    ``finalizar``. O trigger ``trg_carga_validar_finalizacao`` recusa ``SUCESSO``/``PARCIAL`` com
    requisição ``PENDENTE``; o registrador nunca grava ``PENDENTE``.

    Transações: ``abrir`` e ``finalizar`` usam unidade de trabalho própria; ``registrar_pagina`` e
    ``registrar_rejeitados`` usam uma unidade própria por chamada. Nenhum método participa da
    transação de dados do pipeline.

    Uma instância atende uma execução por vez e não é segura entre threads.
    """

    def abrir(
        self,
        *,
        origem: OrigemDado,
        endpoint: Endpoint,
        competencia: Competencia | None,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> ContextoCarga:
        """Cria a carga (``EM_ANDAMENTO``) e devolve o contexto, com ``commit`` imediato."""
        ...

    def registrar_pagina(
        self, contexto: ContextoCarga, pagina: PaginaBruta
    ) -> ReferenciaRequisicao:
        """Grava a página em ``etl_requisicao`` (e o payload em ``stg_raw_json``)."""
        ...

    def registrar_rejeitados(
        self,
        contexto: ContextoCarga,
        referencia: ReferenciaRequisicao,
        rejeitados: Sequence[RegistroRejeitado],
    ) -> int:
        """Grava os registros rejeitados de uma página em ``erro_registro_carga``."""
        ...

    def finalizar(
        self,
        contexto: ContextoCarga,
        *,
        linhas_inseridas: int = 0,
        linhas_atualizadas: int = 0,
        erro: BaseException | None = None,
    ) -> ResumoCarga:
        """Calcula o status final, grava status e contagens e devolve o resumo."""
        ...

    def encerrar_orfas(self, *, idade_maxima: timedelta) -> int:
        """Fecha como ``ERRO`` as cargas ``EM_ANDAMENTO`` mais antigas que ``idade_maxima``."""
        ...


@dataclass
class _AcumuladoCarga:
    """Estado em memória de uma carga aberta (interno de ``GerenciadorAuditoria``).

    Atualizado só depois do ``commit`` bem-sucedido da unidade que gravou o dado correspondente.
    """

    contexto: ContextoCarga
    paginas_por_status: dict[StatusSof, int]
    qtd_requisicoes: int = 0
    qtd_linhas_lidas: int = 0
    qtd_linhas_rejeitadas: int = 0


def _agora_utc() -> datetime:
    """Relógio padrão: instante atual com fuso UTC."""
    return datetime.now(UTC)


class GerenciadorAuditoria:
    """Implementação de ``RegistradorCarga`` sobre unidades de trabalho (stub nesta fase).

    O construtor só guarda a fábrica, o relógio e o gerador de uuid; não abre unidade de trabalho
    nem conecta. Cada operação de I/O chama ``fabrica_uow()`` e usa o resultado num bloco
    ``with``. O ``repr`` mostra apenas a quantidade de cargas abertas, sem dados de acesso.
    """

    def __init__(
        self,
        fabrica_uow: Callable[[], UnidadeDeTrabalho],
        *,
        relogio: Callable[[], datetime] = _agora_utc,
        gerador_uuid: Callable[[], uuid.UUID] = uuid.uuid4,
    ) -> None:
        """Guarda as dependências, sem abrir conexão.

        Args:
            fabrica_uow: devolve uma ``UnidadeDeTrabalho`` nova a cada chamada (por exemplo
                ``lambda: UnidadeDeTrabalhoPsycopg(pool)``); o registrador a usa com ``with``.
            relogio: devolve o instante atual com fuso; usado por ``encerrar_orfas``. Injetável
                para testes.
            gerador_uuid: devolve o ``uuid`` de onde sai o ``uuid curto`` do ``codigo_execucao``.
                Injetável para testes.
        """
        self._fabrica_uow = fabrica_uow
        self._relogio = relogio
        self._gerador_uuid = gerador_uuid
        self._abertas: dict[int, _AcumuladoCarga] = {}

    def __repr__(self) -> str:
        return f"{type(self).__name__}(cargas_abertas={len(self._abertas)})"

    def abrir(
        self,
        *,
        origem: OrigemDado,
        endpoint: Endpoint,
        competencia: Competencia | None,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> ContextoCarga:
        """Cria a carga em ``controle_carga`` numa unidade de trabalho própria, com commit.

        Passos esperados:

        1. Confere, antes de qualquer I/O, que ``ESPECIFICACOES[endpoint].origem is origem``;
           divergência é ``ErroIntegridadeInterna`` (evita confirmar uma carga que o
           ``ContextoCarga`` recusaria depois).
        2. Gera o ``codigo_execucao`` com ``gerar_codigo_execucao`` e um uuid de
           ``gerador_uuid()``.
        3. Abre ``with self._fabrica_uow() as uow`` e chama ``uow.carga.inserir_carga(...)``;
           ao sair do bloco a unidade faz o ``commit``, então a carga existe mesmo que a
           transação de dados falhe depois.
        4. Cria o ``_AcumuladoCarga`` (contagens zeradas) e devolve o ``ContextoCarga``.

        Args:
            origem: origem dos dados; tem de ser a do ``endpoint``.
            endpoint: endpoint (ou fonte de arquivo) que a carga atende.
            competencia: competência da carga, ou ``None`` para endpoint sem competência.
            tipo: ``SNAPSHOT`` ou ``INCREMENTAL``.
            janela: ``(inicial, final)`` ou ``None``; ``final >= inicial`` (``chk_carga_janela``).
            parametros: parâmetros da carga, sem credenciais, gravados em
                ``controle_carga.parametros``.

        Returns:
            O ``ContextoCarga`` com o ``id_carga`` e o ``codigo_execucao``.

        Raises:
            ErroIntegridadeInterna: se a origem não é a do endpoint.
            ErroCarga: se o banco recusa a carga (por exemplo ``codigo_execucao`` repetido).
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError

    def registrar_pagina(
        self, contexto: ContextoCarga, pagina: PaginaBruta
    ) -> ReferenciaRequisicao:
        """Grava a página respondida (e o payload) numa unidade de trabalho própria, com commit.

        Passos esperados, todos na mesma unidade:

        1. ``hash_parametros(pagina.pedido.parametros)`` (``utils.hashes``).
        2. ``uow.carga.inserir_requisicao(id_carga=..., pagina=pagina, hash_parametros=...)``. A
           página vai com o status final; nunca ``PENDENTE``. ``ano_referencia`` e
           ``mes_referencia`` **não** são calculados aqui: o repositório os extrai de
           ``pagina.pedido.parametros`` com ``ESPECIFICACOES[endpoint].chave_ano`` e
           ``chave_mes`` (``NULL`` se não houver chave).
        3. Se ``pagina.payload is not None``, ``uow.carga.inserir_payload(...)`` com
           ``hash_payload(pagina.payload)``. Sem payload (``ERRO_HTTP`` sem corpo JSON) não há
           linha em ``stg_raw_json``.
        4. Depois do ``commit``, soma no acumulado da carga: ``qtd_requisicoes += 1``,
           ``qtd_linhas_lidas += len(pagina.registros)`` e ``paginas_por_status[status_sof] += 1``.
           Se a unidade falhar, o acumulado fica intacto.

        Args:
            contexto: carga aberta por ``abrir``; a página é gravada nessa carga.
            pagina: resposta bruta já finalizada.

        Returns:
            ``ReferenciaRequisicao`` com ``id_requisicao`` e ``id_carga``.

        Raises:
            ErroIntegridadeInterna: se ``contexto`` não é de uma carga aberta por esta instância
                (ou já finalizada), ou se o endpoint da página difere do da carga.
            ErroCarga: se a página já foi gravada (``uq_requisicao_pagina``) ou o banco recusa.
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError

    def registrar_rejeitados(
        self,
        contexto: ContextoCarga,
        referencia: ReferenciaRequisicao,
        rejeitados: Sequence[RegistroRejeitado],
    ) -> int:
        """Grava os registros rejeitados de uma página numa unidade própria, com commit.

        Sequência vazia devolve 0 sem abrir unidade de trabalho. Caso contrário chama
        ``uow.carga.inserir_rejeitados(id_carga=contexto.id_carga,
        id_requisicao=referencia.id_requisicao, rejeitados=rejeitados)`` e, depois do
        ``commit``, soma o valor devolvido em ``qtd_linhas_rejeitadas`` do acumulado.

        Args:
            contexto: carga aberta.
            referencia: requisição de onde vieram os rejeitados; ``referencia.id_carga`` tem de
                ser o ``id_carga`` do contexto.
            rejeitados: registros recusados pelo transformador.

        Returns:
            Quantas linhas foram gravadas (``len(rejeitados)``).

        Raises:
            ErroIntegridadeInterna: se a carga não está aberta aqui ou ``referencia`` é de outra
                carga.
            ErroCarga: se o banco recusa alguma linha.
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError

    def finalizar(
        self,
        contexto: ContextoCarga,
        *,
        linhas_inseridas: int = 0,
        linhas_atualizadas: int = 0,
        erro: BaseException | None = None,
    ) -> ResumoCarga:
        """Calcula o status final e fecha a carga numa unidade de trabalho própria.

        Deve ser chamado **depois** do ``commit`` ou do ``rollback`` da transação de dados do
        pipeline. Passos esperados:

        1. Monta ``ContagensCarga`` do acumulado (``qtd_requisicoes``, ``qtd_linhas_lidas``,
           ``qtd_linhas_rejeitadas``) mais ``linhas_inseridas`` e ``linhas_atualizadas``.
           ``qtd_linhas_atualizadas`` e ``qtd_linhas_inseridas`` são zero se a transação de dados
           foi revertida.
        2. ``status = calcular_status(...)``. Regras (``ERRO`` > ``PARCIAL`` > ``SUCESSO``):

           - ``ERRO``: ``erro is not None`` ou nenhuma página bem-sucedida (nenhuma ``OK`` nem
             ``SEM_REGISTROS``; ``SEM_REGISTROS`` conta como bem-sucedida, ver o módulo);
           - ``PARCIAL``: alguma página em ``ERRO_HTTP``/``ERRO_SOF`` ou ``qtd_linhas_rejeitadas
             > 0``;
           - ``SUCESSO``: nos demais casos.

           ``CANCELADO`` e ``EM_ANDAMENTO`` nunca saem daqui.
        3. Mensagem de erro (``mensagem_erro`` e ``ResumoCarga.mensagens``): ``None`` em
           ``SUCESSO``; em ``ERRO`` com exceção, ``"<NomeDaClasse>: <texto>"`` para subclasses de
           ``ErroSmdhc`` (cujo texto nunca carrega segredo) e só ``"<NomeDaClasse>"`` para as
           demais; em ``ERRO`` sem exceção, ``"nenhuma página bem-sucedida"``; em ``PARCIAL``, um
           resumo com a quantidade de páginas com erro e de linhas rejeitadas. Nunca inclui
           credenciais, parâmetros nem payload.
        4. ``with self._fabrica_uow() as uow: uow.carga.atualizar_status(id_carga=...,
           status=..., contagens=..., mensagem_erro=...)``. O trigger
           ``trg_carga_validar_finalizacao`` recusa ``SUCESSO``/``PARCIAL`` com requisição
           ``PENDENTE``; como o registrador nunca grava ``PENDENTE``, isso só ocorre por defeito
           de ciclo de vida e vira ``ErroCarga``.
        5. Depois do ``commit``, descarta o acumulado e devolve o ``ResumoCarga`` com
           ``codigos_execucao=[contexto.codigo_execucao]``. Se o passo 4 falha, o acumulado é
           mantido (a chamada pode ser repetida) e a carga fica ``EM_ANDAMENTO`` até
           ``encerrar_orfas``.

        Args:
            contexto: carga aberta por ``abrir``.
            linhas_inseridas: linhas de fato e dimensão inseridas e confirmadas pelo pipeline.
            linhas_atualizadas: linhas atualizadas e confirmadas pelo pipeline.
            erro: exceção que encerrou o pipeline, ou ``None``.

        Returns:
            ``ResumoCarga`` com o status final, as contagens e as mensagens.

        Raises:
            ErroIntegridadeInterna: se a carga não está aberta aqui, já foi finalizada, ou se
                alguma contagem informada é negativa.
            ErroCarga: se o banco recusa a finalização.
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError

    def encerrar_orfas(self, *, idade_maxima: timedelta) -> int:
        """Fecha como ``ERRO`` as cargas ``EM_ANDAMENTO`` deixadas por uma execução interrompida.

        Critério: carga com ``status = 'EM_ANDAMENTO'`` e ``iniciado_em < relogio() -
        idade_maxima``. A idade evita fechar uma execução ainda viva; o valor deve ser maior que
        a duração máxima esperada de uma carga. Status final: ``ERRO``, com ``mensagem_erro``
        fixa (``"carga interrompida: encerrada como órfã"``) e ``finalizado_em`` preenchido. Não
        usa ``CANCELADO`` (ver a docstring do módulo). As contagens ficam como estão no banco.

        Chamada típica: no início de uma execução do CLI, antes de ``abrir``, com unidade própria
        e ``commit``. Também é segura de repetir: cargas já finalizadas não são tocadas.

        Dependência pendente: ``RepositorioCarga`` não tem a operação necessária. Este método
        depende de um método novo, ``encerrar_orfas(*, iniciadas_antes_de: datetime,
        mensagem_erro: str) -> int`` (``UPDATE ... WHERE status = 'EM_ANDAMENTO' AND iniciado_em
        < %s``, devolvendo ``rowcount``), que ainda não foi criado (ver a docstring do módulo).
        Cargas abertas nesta mesma instância e fechadas por aqui saem do acumulado em memória.

        Args:
            idade_maxima: idade mínima, contada de ``iniciado_em``, para a carga ser órfã; tem de
                ser positiva.

        Returns:
            Quantas cargas foram fechadas.

        Raises:
            ErroIntegridadeInterna: se ``idade_maxima`` não é positiva.
            ErroCarga: se o banco recusa a atualização.
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError
