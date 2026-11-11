"""``RepositorioCarga``: ``controle_carga``, ``etl_requisicao``, ``stg_raw_json`` e rejeições.

As rejeições vão para ``erro_registro_carga``.

O ``Protocol`` ``RepositorioCarga`` é o contrato usado por ``audit`` e pelos pipelines.
``RepositorioCargaPsycopg`` é a implementação sobre uma conexão em transação; nesta fase os
métodos são stubs (``NotImplementedError``) e documentam o SQL esperado. O SQL é montado com
``smdhc_etl.db.sql.compilar`` sobre as tabelas de ``smdhc_etl.db.schema_dw`` e executado pelo
psycopg na conexão da unidade de trabalho, sem ``commit`` próprio.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, Protocol

from psycopg import Connection

from smdhc_etl.domain.enums import OrigemDado, StatusCarga, TipoCarga
from smdhc_etl.domain.modelos import ContagensCarga, PaginaBruta, RegistroRejeitado
from smdhc_etl.domain.tipos import HashSha512, ValorJson

__all__ = ["RepositorioCarga", "RepositorioCargaPsycopg"]


class RepositorioCarga(Protocol):
    """Grava o ciclo de vida de uma carga e o que ela recebeu da origem."""

    def inserir_carga(
        self,
        *,
        codigo_execucao: str,
        origem: OrigemDado,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> int:
        """Abre uma carga em ``controle_carga`` e devolve o ``id_carga``."""
        ...

    def inserir_requisicao(
        self, *, id_carga: int, pagina: PaginaBruta, hash_parametros: HashSha512
    ) -> int:
        """Grava a requisição (página) já respondida em ``etl_requisicao`` e devolve o id."""
        ...

    def inserir_payload(
        self, *, id_carga: int, id_requisicao: int, payload: ValorJson, hash_payload: HashSha512
    ) -> int:
        """Grava o corpo bruto da resposta em ``stg_raw_json`` e devolve o ``sk_staging``."""
        ...

    def inserir_rejeitados(
        self, *, id_carga: int, id_requisicao: int, rejeitados: Sequence[RegistroRejeitado]
    ) -> int:
        """Grava os registros rejeitados em ``erro_registro_carga`` e devolve quantos gravou."""
        ...

    def atualizar_status(
        self,
        *,
        id_carga: int,
        status: StatusCarga,
        contagens: ContagensCarga,
        mensagem_erro: str | None,
    ) -> None:
        """Atualiza o status final e as contagens de ``controle_carga``."""
        ...


class RepositorioCargaPsycopg:
    """Implementação psycopg de ``RepositorioCarga`` (stub nesta fase).

    A conexão pertence à unidade de trabalho (``UnidadeDeTrabalhoPsycopg``): o repositório só
    executa comandos nela e nunca chama ``commit``, ``rollback`` nem ``close``. O construtor
    apenas guarda a conexão. O ``repr`` não expõe a conexão nem dados de acesso.
    """

    def __init__(self, conexao: Connection[Any]) -> None:
        """Guarda a conexão da transação, sem abrir nem usar a conexão.

        Args:
            conexao: conexão do pool de escrita, já dentro da transação da unidade de trabalho.
        """
        self._conexao = conexao

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def inserir_carga(
        self,
        *,
        codigo_execucao: str,
        origem: OrigemDado,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> int:
        """Insere a carga em ``dw_smdhc.controle_carga`` e devolve ``id_carga``.

        Colunas gravadas: ``codigo_execucao`` (``VARCHAR(100)``, ``UNIQUE``), ``cod_origem_dado``
        (``origem.value``, FK ``fk_carga_origem`` para ``d_origem_dado``), ``tipo_carga``
        (``tipo.value``, ``chk_carga_tipo``), ``janela_inicial`` e ``janela_final`` (``None``
        grava os dois como ``NULL``; ``chk_carga_janela`` exige final >= inicial) e
        ``parametros`` (``JSONB``, serializado por ``json_canonico``). ``status``,
        ``iniciado_em`` e as cinco contagens ficam nos DEFAULTs do DDL (``EM_ANDAMENTO``,
        ``CURRENT_TIMESTAMP`` e zeros); ``finalizado_em`` fica ``NULL``
        (``chk_carga_status_periodo``). O ``id_carga`` vem de ``INSERT ... RETURNING``
        (identidade ``GENERATED ALWAYS``, nunca informada).

        Args:
            codigo_execucao: identificador único da execução, até 100 caracteres.
            origem: origem dos dados, gravada em ``cod_origem_dado``.
            tipo: ``SNAPSHOT`` ou ``INCREMENTAL``.
            janela: par ``(inicial, final)`` ou ``None`` quando a carga não tem janela.
            parametros: parâmetros da carga, sem credenciais.

        Returns:
            O ``id_carga`` gerado.

        Raises:
            ErroCarga: se ``codigo_execucao`` já existe ou o banco recusa a linha.

        Note:
            Quem chama (``RegistradorCarga.abrir``) usa uma unidade de trabalho própria e faz o
            commit imediato, para que a carga exista mesmo que a transação de dados falhe.
        """
        raise NotImplementedError

    def inserir_requisicao(
        self, *, id_carga: int, pagina: PaginaBruta, hash_parametros: HashSha512
    ) -> int:
        """Insere uma linha em ``dw_smdhc.etl_requisicao`` e devolve ``id_requisicao``.

        A página já foi respondida: o repositório grava o resultado final e **nunca** persiste
        ``status_sof = 'PENDENTE'`` numa requisição respondida (``PaginaBruta`` já recusa
        ``PENDENTE``). Com isso ``chk_requisicao_status_periodo`` (``finalizado_em`` obrigatório
        fora de ``PENDENTE``) e o trigger ``trg_carga_validar_finalizacao`` (que barra
        ``SUCESSO``/``PARCIAL`` com requisição ``PENDENTE``) não se aplicam.

        Mapeamento: ``id_carga`` (FK ``fk_requisicao_carga``); ``cod_endpoint`` =
        ``pagina.pedido.endpoint.value`` (FK ``fk_requisicao_endpoint``); ``metodo``;
        ``finalidade`` = ``pagina.pedido.finalidade.value``; ``url_sem_credencial``;
        ``parametros`` = ``pagina.pedido.parametros`` em ``JSONB``
        (``chk_requisicao_parametros_seguros`` recusa ``numPagina`` e chaves de credencial);
        ``hash_parametros`` (recebido pronto, domínio ``hash_sha512``); ``num_pagina``;
        ``qtd_paginas``; ``http_status``; ``status_sof``; ``mensagem_sof``; ``qtd_registros`` =
        ``len(pagina.registros)``; ``iniciado_em`` e ``finalizado_em`` da página.
        ``fingerprint_parametros`` é coluna gerada e não é gravada.
        ``ano_referencia`` e ``mes_referencia`` são extraídos de ``pagina.pedido.parametros``
        usando ``ESPECIFICACOES[endpoint].chave_ano`` e ``ESPECIFICACOES[endpoint].chave_mes``
        (campos de ``EspecificacaoEndpoint`` em ``domain.catalogo``, que espelham o ``CASE`` de
        ``v_chave_ano`` e ``v_chave_mes`` em ``validar_origem_requisicao()``). Endpoint cuja chave
        é ``None``, ou pedido sem esse parâmetro, grava ``NULL``. O valor do parâmetro (texto) é
        convertido para inteiro e validado contra ``chk_requisicao_ano`` (2000 a 2100) e
        ``chk_requisicao_mes`` (1 a 12); o trigger ``validar_origem_requisicao`` confere que a
        coluna coincide com o parâmetro e recusa a linha se divergirem.

        Args:
            id_carga: carga a que a página pertence.
            pagina: resposta bruta da página.
            hash_parametros: SHA-512 dos parâmetros, calculado por ``utils.hashes``.

        Returns:
            O ``id_requisicao`` gerado (``INSERT ... RETURNING``).

        Raises:
            ErroCarga: se a página já foi gravada (``uq_requisicao_pagina`` ou
                ``uq_requisicao_publicacao_escopo``) ou se o banco recusa a linha.
        """
        raise NotImplementedError

    def inserir_payload(
        self, *, id_carga: int, id_requisicao: int, payload: ValorJson, hash_payload: HashSha512
    ) -> int:
        """Insere o corpo bruto em ``dw_smdhc.stg_raw_json`` e devolve ``sk_staging``.

        Colunas: ``id_requisicao`` e ``id_carga`` (FK composta ``fk_stg_requisicao_carga`` para
        ``etl_requisicao (id_requisicao, id_carga)``, então os dois têm de ser da mesma
        requisição), ``payload`` (``JSONB``, serializado por ``json_canonico``, com ``Decimal``
        preservado) e ``hash_payload``. ``fingerprint_payload`` é gerada e ``ingerido_em`` usa o
        DEFAULT. Há no máximo um payload por requisição (``uq_stg_requisicao``).

        O chamador só chama este método quando ``PaginaBruta.payload`` não é ``None``. O DDL só
        aceita objeto ou array (``chk_stg_payload_tipo``); outro tipo de valor JSON é erro de
        programação (``ErroIntegridadeInterna``).

        Args:
            id_carga: carga da requisição.
            id_requisicao: requisição já gravada por ``inserir_requisicao``.
            payload: corpo da resposta (objeto ou lista JSON).
            hash_payload: SHA-512 do payload.

        Returns:
            O ``sk_staging`` gerado.

        Raises:
            ErroIntegridadeInterna: se ``payload`` não é objeto nem lista.
            ErroCarga: se a requisição já tem payload ou o banco recusa a linha.
        """
        raise NotImplementedError

    def inserir_rejeitados(
        self, *, id_carga: int, id_requisicao: int, rejeitados: Sequence[RegistroRejeitado]
    ) -> int:
        """Insere os registros recusados em ``dw_smdhc.erro_registro_carga``.

        Cada ``RegistroRejeitado`` vira uma linha com ``tabela_destino``, ``chave_registro``,
        ``dados_rejeitados`` (``JSONB``), ``motivo_erro`` e ``categoria_erro``
        (``CategoriaErro.value``). ``id_carga`` e ``id_requisicao`` vêm dos argumentos (o
        transformador não os conhece) e formam a FK composta ``fk_erro_requisicao_carga``.
        ``status_correcao`` fica no DEFAULT ``PENDENTE`` e ``criado_em`` no DEFAULT. Uma sequência
        vazia não executa nada e devolve 0. A gravação é em lote (``executemany`` ou COPY).

        Args:
            id_carga: carga das requisições.
            id_requisicao: requisição de onde vieram os registros.
            rejeitados: registros recusados pelo transformador.

        Returns:
            Quantas linhas foram gravadas, igual a ``len(rejeitados)``. O chamador soma esse
            valor em ``ContagensCarga.qtd_linhas_rejeitadas``.

        Raises:
            ErroCarga: se o banco recusa alguma linha.
        """
        raise NotImplementedError

    def atualizar_status(
        self,
        *,
        id_carga: int,
        status: StatusCarga,
        contagens: ContagensCarga,
        mensagem_erro: str | None,
    ) -> None:
        """Fecha a carga: ``UPDATE`` de ``controle_carga`` com status, contagens e erro.

        Atualiza ``status`` (``chk_carga_status``), as cinco colunas ``qtd_*`` a partir de
        ``contagens`` (``chk_carga_contagens`` exige >= 0), ``mensagem_erro`` e
        ``finalizado_em = CURRENT_TIMESTAMP`` (``chk_carga_status_periodo`` exige
        ``finalizado_em`` fora de ``EM_ANDAMENTO``; o trigger ``trg_carga_validar_finalizacao``
        só o preenche para ``SUCESSO`` e ``PARCIAL``, então ``ERRO`` e ``CANCELADO`` o recebem
        daqui).

        Regras: ``status = EM_ANDAMENTO`` é erro de programação (``ErroIntegridadeInterna``),
        porque esta operação só finaliza. Se nenhuma linha for atualizada
        (``id_carga`` inexistente), levanta ``ErroCarga``. O trigger recusa
        ``SUCESSO``/``PARCIAL`` com requisição ``PENDENTE``; o repositório não grava
        ``PENDENTE`` em requisição respondida, então isso só ocorre por defeito de ciclo de
        vida, e o erro do banco é repassado como ``ErroCarga``.

        Args:
            id_carga: carga a finalizar.
            status: ``SUCESSO``, ``PARCIAL``, ``ERRO`` ou ``CANCELADO``.
            contagens: contadores finais.
            mensagem_erro: texto do erro, sem credenciais; ``None`` quando não há erro.

        Raises:
            ErroIntegridadeInterna: se ``status`` é ``EM_ANDAMENTO``.
            ErroCarga: se a carga não existe ou o banco recusa a atualização.
        """
        raise NotImplementedError
