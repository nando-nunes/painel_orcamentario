"""``RepositorioDimensoes``: resolve chaves naturais em ``sk``.

Cria os membros que faltam, inclusive os inferidos e os pais aninhados, na mesma transação e
antes do COPY dos fatos.

``RepositorioDimensoes`` é o contrato. ``RepositorioDimensoesPsycopg`` é a implementação sobre a
conexão da transação; nesta fase ``resolver`` é um stub. A estrutura de cada dimensão (tabela,
coluna ``sk``, chave natural, atributos e se é SCD2) vem de
``smdhc_etl.domain.dimensoes.DIMENSOES``; o SQL é montado com
``smdhc_etl.db.sql.compilar`` sobre ``smdhc_etl.db.schema_dw``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from psycopg import Connection

from smdhc_etl.domain.dimensoes import ChaveNatural, MembroDimensao

__all__ = ["RepositorioDimensoes", "RepositorioDimensoesPsycopg"]


class RepositorioDimensoes(Protocol):
    """Resolve chaves naturais de dimensão em chaves substitutas (``sk``)."""

    def resolver(
        self, membros: Sequence[MembroDimensao], *, id_carga: int
    ) -> Mapping[ChaveNatural, int]:
        """Garante que cada membro e cada pai aninhado existe e devolve o ``sk`` de cada chave."""
        ...


class RepositorioDimensoesPsycopg:
    """Implementação psycopg de ``RepositorioDimensoes`` (stub nesta fase).

    Usa a conexão da transação da unidade de trabalho e nunca chama ``commit``, ``rollback`` nem
    ``close``. O construtor apenas guarda a conexão. O ``repr`` não expõe a conexão.
    """

    def __init__(self, conexao: Connection[Any]) -> None:
        """Guarda a conexão da transação, sem abrir nem usar a conexão.

        Args:
            conexao: conexão do pool de escrita, já dentro da transação da unidade de trabalho.
        """
        self._conexao = conexao

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def resolver(
        self, membros: Sequence[MembroDimensao], *, id_carga: int
    ) -> Mapping[ChaveNatural, int]:
        """Cria os membros que faltam e devolve o ``sk`` de cada chave natural.

        É chamado pelo pipeline **antes** do COPY dos fatos, na mesma transação. Regras
        (Ajuste 2 do plano):

        1. **Criação completa e recursiva.** Todo membro que falta é criado na mesma transação e
           antes do COPY dos fatos, incluindo os pais aninhados. Uma ``ChaveNatural`` aninhada em
           ``valores`` (o pai) é resolvida antes do filho, e os pais dos pais também (por exemplo,
           ``d_unidade`` → ``d_orgao`` → ``d_empresa``). A ordem é topológica: pais antes dos
           filhos, em passes por dimensão, com um ``INSERT ... SELECT`` em lote por dimensão e
           por passe, nunca uma consulta por linha. Um pai que não consta de ``membros`` é criado
           como inferido (regra 3), com a empresa e o ano que a própria chave do filho informa.
        2. **Trigger de ano.** O DDL tem o trigger ``BEFORE INSERT OR UPDATE``
           ``validar_ano_referencias()`` (função ``dw_smdhc.validar_ano_referencias``), ligado por
           ``trg_orgao_validar_ano``, ``trg_unidade_validar_ano``,
           ``trg_grupo_despesa_validar_ano``, ``trg_modalidade_validar_ano``,
           ``trg_elemento_validar_ano``, ``trg_subelemento_validar_ano``,
           ``trg_item_despesa_validar_ano``, ``trg_natureza_despesa_validar_ano``,
           ``trg_dotacao_validar_ano``, ``trg_empenho_validar_ano``,
           ``trg_contrato_validar_ano`` e ``trg_compromisso_validar_ano`` (e, nos fatos,
           ``trg_fres_``, ``trg_fso_``, ``trg_fdc_``, ``trg_fem_``, ``trg_fep_``, ``trg_fmr_`` e
           ``trg_bcd_validar_ano``). Ele exige que cada ``sk_*`` de pai pertença ao **mesmo ano**
           do filho (ou seja ``-1``). Por isso o pai é sempre o do ano da chave do filho, nunca o
           do ano da carga: um empenho de 2024 carregado em 2026 usa ``d_empresa`` de 2024
           (``trg_empenho_validar_ano`` compara ``d_empenho.sk_empresa`` com
           ``d_empenho.ano_empenho``), e essa empresa é criada como inferida se faltar. O
           repositório não contorna nem desliga o trigger: um membro que o violaria é erro de
           programação (``ErroIntegridadeInterna``).
        3. **Inferido e real.** Um membro com ``inferido=True`` grava só a chave natural (mais as
           colunas obrigatórias do DDL e a auditoria) e **nunca** sobrescreve um atributo já
           gravado: se a linha existe, nada muda nela. O membro real (``inferido=False``) da mesma
           chave natural completa **a mesma linha** do inferido (``ON CONFLICT ... DO UPDATE``
           nas colunas de ``colunas_atributo``), sem criar outra linha, mantendo o ``sk``. Um
           membro real já gravado é atualizado quando os atributos mudam. **SCD2**
           (``d_credor`` e ``d_dotacao``): a chave natural identifica a entidade, e o membro
           resolve para a versão corrente (``versao_ativa``). Se o ``hash_atributos`` do membro
           real difere do da versão corrente, o repositório fecha a versão (``versao_ativa =
           FALSE``, ``valido_ate`` e ``id_carga_fim``) e abre outra (``versao + 1``,
           ``valido_de``, ``id_carga_inicio``); se for igual, nada muda. Um inferido SCD2 só cria
           a versão 1 quando não há versão. ``id_carga`` alimenta as colunas de auditoria de
           carga que a tabela tiver (``id_carga_primeira``, ``id_carga_ultima``,
           ``id_carga_inicio`` e ``id_carga_fim``) e ``cod_origem_principal`` de ``d_dotacao`` e
           ``d_contrato``.
        4. **Um ``sk`` para cada chave.** O mapeamento devolvido tem uma entrada para cada
           ``ChaveNatural`` de ``membros`` e também para cada pai criado ou encontrado no
           caminho, de modo que o chamador resolva qualquer chave que aparecer numa linha de fato.
           O ``sk`` é o da linha existente ou o da recém-criada (``INSERT ... RETURNING``), nunca
           ``-1``.
        5. **Chave sem membro é erro de programação.** Se um atributo ``ChaveNatural`` de um
           membro (uma referência a outra dimensão) ou uma chave pedida depois por uma linha de
           fato não corresponde a nenhum membro declarado nem a um pai derivável, o repositório
           levanta ``ErroIntegridadeInterna``. Nunca grava ``NULL`` nem ``-1`` em silêncio. O
           ``-1`` só vale para um valor ausente na fonte (``None`` no transformador), decidido
           por ``valor_sk_ausente`` no repositório de fatos.
        6. **Idempotência e concorrência.** A resolução é idempotente: repetir a chamada com os
           mesmos membros não cria linhas nem altera atributos. A garantia vem de
           ``INSERT ... ON CONFLICT`` na chave natural ``uq_*`` do DDL, isto é, as colunas de
           ``DIMENSOES[dimensao].chave_natural`` (por exemplo ``uq_empenho_natural`` em
           ``d_empenho`` e ``uq_credor_ativo``/``uq_dotacao_ativa`` nas SCD2). Duas cargas
           simultâneas que criam o mesmo membro não geram duplicata nem erro: o conflito
           resolve para a linha vencedora, e o repositório lê o ``sk`` dela. Para evitar
           impasse, os lotes são ordenados pela chave natural antes de gravar. Onde o DDL tem
           ``nk_*`` além do UNIQUE sobre os valores (``d_reserva`` e ``d_empenho``), o repositório
           monta ``nk_*`` a partir dos valores da chave, para que o inferido e o real caiam na
           mesma linha.

        Os membros ``-1`` (``Nao Informado``) já existem por seed do DDL e não passam por aqui.

        Args:
            membros: membros declarados pelos transformadores (reais e inferidos). Podem ter
                chaves repetidas; o membro real prevalece sobre o inferido da mesma chave.
            id_carga: carga que cria ou altera os membros, para a auditoria.

        Returns:
            Mapeamento ``ChaveNatural -> sk`` com uma entrada para cada chave pedida e para cada
            pai criado.

        Raises:
            ErroIntegridadeInterna: se uma referência não tem membro declarado, se o membro
                viola as regras da dimensão (atributo desconhecido, pai de outro ano) ou se a
                dimensão não existe em ``DIMENSOES``.
            ErroCarga: se o banco recusa a gravação.
        """
        raise NotImplementedError
