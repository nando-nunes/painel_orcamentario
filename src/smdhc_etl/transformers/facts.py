"""Modelos das linhas das 14 tabelas fato e das 5 pontes de ``dw_smdhc``.

Fonte única: ``referencias/ddl/dw_smdhc_v5.1.0.sql``. Cada modelo concreto corresponde a uma tabela,
tem campos com o nome exato da coluna e declara três ``ClassVar``:

- ``TABELA``: nome da tabela em ``dw_smdhc``.
- ``COLUNAS_CONTEXTO``: colunas que o pipeline preenche e o transformador não conhece
  (``id_carga``, ``id_requisicao``, ``cod_origem_dado``, ``extraido_em`` e, nas duas tabelas de
  despesa, ``hash_filtros``), só as que a tabela realmente tem.
- ``COLUNAS_GERENCIADAS``: colunas que pertencem ao banco ou ao repositório: a chave primária
  ``IDENTITY`` da própria tabela e, em ``f_contrato_mensal`` e ``f_contrato_indice_anual``,
  ``atualizado_em``. Nas pontes entram também a vigência (``valido_de``, ``valido_ate``,
  ``ativo``) e ``id_carga_fim``, que o repositório define ao encerrar um vínculo e que as
  constraints ``chk_*_ativo`` e ``chk_*_carga_fim`` mantêm coerentes entre si.

Para cada tabela, ``set(model_fields) | COLUNAS_CONTEXTO | COLUNAS_GERENCIADAS`` é exatamente o
conjunto de colunas do DDL, e os três conjuntos são disjuntos. As 14 fatos são as tabelas com o
trigger ``validar_contexto_fato``; as pontes são as tabelas ``b_*``. ``MODELOS_FATO`` e
``MODELOS_PONTE`` listam os modelos na ordem do DDL.

Chaves dimensionais (``sk_*``)
------------------------------
Toda FK para dimensão é ``ChaveNatural``, nunca ``int``: a chave substituta só existe depois que
``RepositorioDimensoes.resolver()`` cria ou encontra o membro, e é o repositório que a troca pelo
``sk``.

- **Dimensão de cada ``sk_*``**: o ``model_validator`` de ``_LinhaDw`` recusa uma ``ChaveNatural``
  cuja ``dimensao`` não seja a da FK do campo (por exemplo, a de ``Dimensao.ORGAO`` em
  ``sk_unidade``). O mapa campo → ``Dimensao`` é ``DIMENSAO_DA_SK``; cada modelo expõe o seu
  recorte em ``DIMENSAO_DE_SK`` (exatamente os campos ``sk_*`` do modelo, montado ao definir a
  classe: um ``sk_*`` sem entrada em ``DIMENSAO_DA_SK`` impede a definição). O mapa vem das FKs
  do DDL e ``tests/contrato/test_fatos.py`` o confere contra elas, tabela a tabela. Todo ``sk_*``
  do DDL tem FKs para uma única dimensão (as FKs compostas com o ano, como ``fk_fds_dotacao_ano``,
  apontam para a mesma tabela da FK simples), então não há campo que admita mais de uma dimensão.
  Quando o nome do campo difere do da dimensão, vale a tabela da FK: ``sk_orgao_executor`` →
  ``ORGAO``, ``sk_unidade_executora`` → ``UNIDADE``, ``sk_fonte_recurso_exec`` →
  ``FONTE_RECURSO``, ``sk_natureza_despesa`` → ``NATUREZA_DESPESA``, ``sk_compromisso`` →
  ``COMPROMISSO_PAGAR``, ``sk_cartao_despesa`` → ``CARTAO_DESPESA``, ``sk_conta_receita`` →
  ``CONTA_RECEITA``. O mesmo nome de campo aponta para a mesma dimensão em todas as tabelas.
- **Obrigatórias** (``ChaveNatural``, sem ``None`` nem default), por definirem o grão da linha:
  ``sk_dotacao`` (``f_dotacao_sof_snapshot`` e as pontes ``b_dotacao_coordenacao``,
  ``b_dotacao_politica`` e ``b_contrato_dotacao``), ``sk_reserva``, ``sk_empenho`` de
  ``f_empenho_snapshot_mensal``, ``sk_compromisso``, ``sk_contrato`` (as 4 ``f_contrato_*`` e as 3
  ``b_contrato_*``), ``sk_coordenacao`` (``b_dotacao_coordenacao`` e ``b_contrato_coordenacao``),
  ``sk_politica`` (``b_dotacao_politica``) e ``sk_credor`` (``b_contrato_credor``). Em
  ``f_dotacao_sof_snapshot``, ``f_reserva_snapshot`` e ``f_empenho_snapshot_mensal`` a FK composta
  com o ano (``fk_fds_dotacao_ano``, ``fk_fres_reserva_ano``, ``fk_fem_empenho_ano``) não aceita
  -1. Nas demais, -1 apagaria o vínculo ou o próprio grão do UNIQUE.
- **Opcionais** (``ChaveNatural | None = None``): todas as outras, incluindo
  ``FLiquidacao.sk_empenho``. Regra do Ajuste 2: ``None`` é gravado como -1 quando a coluna é
  ``NOT NULL`` e como ``NULL`` quando a coluna aceita ``NULL``. Quem decide é o DDL, não o modelo.
  Isso vale, em especial, para ``f_despesa_sof_snapshot`` (todas as ``sk_*`` aceitam ``NULL``) e
  ``f_despesa_credor_sof_snapshot`` (idem, exceto ``sk_credor``, que é ``NOT NULL DEFAULT -1``):
  ``NULL`` ali significa "dimensão fora do filtro da requisição".
- As ``sk_*`` opcionais e ``NOT NULL`` têm ``DEFAULT -1``, com uma exceção:
  ``FLiquidacao.sk_empenho`` é ``NOT NULL`` **sem** ``DEFAULT``, então o repositório deve gravar
  -1 de forma explícita (não pode omitir a coluna). Ela é opcional, e ``ano_empenho`` e
  ``cod_empenho_origem`` guardam os valores da fonte mesmo quando ``sk_empenho`` é -1. A coluna
  está no UNIQUE ``uq_liquidacao_natural``, mas ``cod_liquidacao`` completa o grão, então -1 é
  aceito.

Outras colunas ``NOT NULL`` com ``DEFAULT``
-------------------------------------------
- ``DEFAULT`` literal: o campo tem o mesmo valor (``ordinal_registro = 1``).
- ``DEFAULT CURRENT_DATE`` (``data_inicial``, ``data_final`` e ``data_extracao_fonte`` de
  ``f_dotacao_sof_snapshot``; ``data_referencia`` de ``f_contrato_snapshot``): o transformador não
  lê o relógio, então o campo é ``date | None = None`` e ``None`` significa "omitir a coluna", e o
  banco aplica o ``DEFAULT``. Em ambas as tabelas essas colunas fazem parte do UNIQUE do snapshot,
  e o pipeline deve informar a data da fonte sempre que a conhecer.
- ``DEFAULT CURRENT_TIMESTAMP`` (``extraido_em``, ``valido_de``, ``atualizado_em``) e
  ``DEFAULT '<origem>'`` de ``cod_origem_dado``: não são campos do modelo (contexto ou gerenciadas).

Tipos
-----
``ValorMonetario`` para ``valor_monetario``, ``HashSha512`` para ``hash_sha512``, ``ValorJson`` para
``JSONB``, ``AwareDatetime`` para ``TIMESTAMPTZ``, ``date``, ``bool`` e ``Decimal`` estrito para os
``NUMERIC``. ``SMALLINT``, ``INT`` e ``BIGINT`` são ``int`` estrito dentro dos limites do tipo
(``mes_*`` fica em 1 a 12, como no CHECK). ``VARCHAR(n)`` e ``CHAR(n)`` levam ``max_length``
(``CHAR(1)`` exige exatamente 1 caractere). ``cod_conta_despesa`` usa ``CodigoContaDespesa`` e
``tipo_evento`` usa ``TipoEventoContrato``. Os campos que o DDL aceita como ``NULL`` são
``X | None = None``. Os modelos usam ``strict=True`` e ``extra="forbid"``: não há coerção.

Os CHECKs que dependem de uma única coluna estão espelhados nos campos (``ordinal_registro > 0``,
mês de 1 a 12, ``prazo_meses >= 0``, ano de 2000 a 2100, percentual de 0 a 1, ``cnpj`` com 14
dígitos, ano de ``data_movimento`` de 2000 a 2100, ``tipo_evento`` e o dia 1 de
``mes_referencia`` em ``f_contrato_mensal``). Os que cruzam colunas (``chk_*_competencia``,
``chk_fds_janela``, ``chk_fep_ano_data``, ``chk_*_ativo``) ficam a cargo do transformador, que
monta ``data_competencia`` a partir do ano e do mês, e do banco.
"""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Any, ClassVar, Final, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao
from smdhc_etl.domain.enums import TipoEventoContrato
from smdhc_etl.domain.tipos import CodigoContaDespesa, HashSha512, ValorJson, ValorMonetario

_INT4_MAX: Final = 2**31 - 1
_INT8_MAX: Final = 2**63 - 1

_Integer = Annotated[int, Field(strict=True, ge=-(2**31), le=_INT4_MAX)]
"""``INT``."""

_Bigint = Annotated[int, Field(strict=True, ge=-(2**63), le=_INT8_MAX)]
"""``BIGINT``."""

_Mes = Annotated[int, Field(strict=True, ge=1, le=12)]
"""``SMALLINT`` com ``CHECK (... BETWEEN 1 AND 12)``."""

_Ordinal = Annotated[int, Field(strict=True, ge=1, le=_INT4_MAX)]
"""``ordinal_registro INT NOT NULL DEFAULT 1 CHECK (> 0)``."""

_Percentual = Annotated[
    Decimal,
    Field(strict=True, max_digits=9, decimal_places=6, ge=0, le=1, allow_inf_nan=False),
]
"""``percentual_alocacao NUMERIC(9,6)`` com ``CHECK (BETWEEN 0 AND 1)``."""

_PercentualEvento = Annotated[
    Decimal,
    Field(strict=True, max_digits=12, decimal_places=6, allow_inf_nan=False),
]
"""``f_contrato_evento.percentual NUMERIC(12,6)``."""

_IndiceReajuste = Annotated[
    Decimal,
    Field(strict=True, max_digits=12, decimal_places=8, allow_inf_nan=False),
]
"""``f_contrato_indice_anual.indice_reajuste NUMERIC(12,8)``."""


DIMENSAO_DA_SK: Final[Mapping[str, Dimensao]] = MappingProxyType(
    {
        "sk_empresa": Dimensao.EMPRESA,
        "sk_orgao": Dimensao.ORGAO,
        "sk_orgao_executor": Dimensao.ORGAO,
        "sk_unidade": Dimensao.UNIDADE,
        "sk_unidade_executora": Dimensao.UNIDADE,
        "sk_funcao": Dimensao.FUNCAO,
        "sk_subfuncao": Dimensao.SUBFUNCAO,
        "sk_programa": Dimensao.PROGRAMA,
        "sk_projeto_atividade": Dimensao.PROJETO_ATIVIDADE,
        "sk_categoria_despesa": Dimensao.CATEGORIA_DESPESA,
        "sk_grupo_despesa": Dimensao.GRUPO_DESPESA,
        "sk_modalidade": Dimensao.MODALIDADE,
        "sk_elemento": Dimensao.ELEMENTO,
        "sk_subelemento": Dimensao.SUBELEMENTO,
        "sk_item_despesa": Dimensao.ITEM_DESPESA,
        "sk_natureza_despesa": Dimensao.NATUREZA_DESPESA,
        "sk_fonte_recurso": Dimensao.FONTE_RECURSO,
        "sk_fonte_recurso_exec": Dimensao.FONTE_RECURSO,
        "sk_conta_receita": Dimensao.CONTA_RECEITA,
        "sk_credor": Dimensao.CREDOR,
        "sk_dotacao": Dimensao.DOTACAO,
        "sk_reserva": Dimensao.RESERVA,
        "sk_empenho": Dimensao.EMPENHO,
        "sk_compromisso": Dimensao.COMPROMISSO_PAGAR,
        "sk_contrato": Dimensao.CONTRATO,
        "sk_cartao_despesa": Dimensao.CARTAO_DESPESA,
        "sk_emenda": Dimensao.EMENDA,
        "sk_coordenacao": Dimensao.COORDENACAO,
        "sk_politica": Dimensao.POLITICA,
    }
)
"""Dimensão a que cada coluna ``sk_*`` das fatos e pontes se refere, segundo as FKs do DDL.

Vale para qualquer tabela, porque o DDL liga o mesmo nome de coluna sempre à mesma dimensão. Os
nomes que diferem do da dimensão seguem a tabela da FK (``sk_orgao_executor`` → ``ORGAO``). Os
testes conferem o mapa de cada modelo contra ``Tabela.chaves_estrangeiras``.
"""


class _LinhaDw(BaseModel):
    """Configuração e metadados comuns às linhas de fato e de ponte.

    ``DIMENSAO_DE_SK`` guarda, para cada campo ``sk_*`` do modelo, a ``Dimensao`` da sua FK (recorte
    de ``DIMENSAO_DA_SK``). Toda ``ChaveNatural`` preenchida precisa ser dessa dimensão.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    TABELA: ClassVar[str]
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]]
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]]
    DIMENSAO_DE_SK: ClassVar[Mapping[str, Dimensao]] = MappingProxyType({})

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        """Monta ``DIMENSAO_DE_SK`` com os campos ``sk_*`` declarados na classe."""
        super().__pydantic_init_subclass__(**kwargs)
        sk = [nome for nome in cls.model_fields if nome.startswith("sk_")]
        desconhecidos = [nome for nome in sk if nome not in DIMENSAO_DA_SK]
        if desconhecidos:
            raise TypeError(f"{cls.__name__}: sem dimensão em DIMENSAO_DA_SK para {desconhecidos}")
        cls.DIMENSAO_DE_SK = MappingProxyType({nome: DIMENSAO_DA_SK[nome] for nome in sk})

    @model_validator(mode="after")
    def _chaves_apontam_para_a_dimensao_da_fk(self) -> Self:
        """Recusa uma ``ChaveNatural`` de outra dimensão que não a da FK do campo."""
        for nome, esperada in self.DIMENSAO_DE_SK.items():
            chave = getattr(self, nome)
            if chave is not None and chave.dimensao is not esperada:
                raise ValueError(
                    f"{nome} exige uma chave de {esperada.value}, recebeu {chave.dimensao.value}"
                )
        return self


class LinhaFato(_LinhaDw):
    """Base das 14 linhas de fato (tabelas com o trigger ``validar_contexto_fato``).

    Cada subclasse declara ``TABELA``, ``COLUNAS_CONTEXTO`` e ``COLUNAS_GERENCIADAS``.
    """


class LinhaPonte(_LinhaDw):
    """Base das 5 linhas de ponte (tabelas ``b_*``), com vigência gerenciada pelo repositório.

    Cada subclasse declara ``TABELA``, ``COLUNAS_CONTEXTO`` e ``COLUNAS_GERENCIADAS``.
    """


class FDotacaoSofSnapshot(LinhaFato):
    """Dotação do PAINEL por competência (``PAINEL_DOTACOES``).

    Grão: ``(id_carga, sk_dotacao, data_inicial, data_final, data_extracao_fonte)``.
    ``sk_dotacao`` é obrigatória (a FK composta com ``ano_exercicio`` não aceita -1).
    Sem ``data_inicial``, ``data_final`` ou ``data_extracao_fonte``, vale o
    ``DEFAULT CURRENT_DATE`` do banco.
    """

    TABELA: ClassVar[str] = "f_dotacao_sof_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_dotacao_sof"})

    sk_dotacao: ChaveNatural
    ano_exercicio: _Integer
    ano_execucao: _Integer
    mes_referencia: _Mes
    data_competencia: date
    data_inicial: date | None = None
    data_final: date | None = None
    data_extracao_fonte: date | None = None
    hash_registro: HashSha512
    sk_coordenacao: ChaveNatural | None = None
    sk_politica: ChaveNatural | None = None
    vl_orcado_ano: ValorMonetario | None = None
    vl_suplementado: ValorMonetario | None = None
    vl_credito_especial: ValorMonetario | None = None
    vl_credito_extraordinario: ValorMonetario | None = None
    vl_reduzido: ValorMonetario | None = None
    vl_suplementado_liquido: ValorMonetario | None = None
    vl_suplementado_em_tramitacao: ValorMonetario | None = None
    vl_reduzido_em_tramitacao: ValorMonetario | None = None
    vl_orcado_atualizado: ValorMonetario | None = None
    vl_congelado: ValorMonetario | None = None
    vl_bloqueado_decreto: ValorMonetario | None = None
    vl_descongelado: ValorMonetario | None = None
    vl_congelado_liquido: ValorMonetario | None = None
    vl_disponivel: ValorMonetario | None = None
    vl_saldo_reserva_dotacao: ValorMonetario | None = None
    vl_reservado_liquido: ValorMonetario | None = None
    vl_saldo_reservado: ValorMonetario | None = None
    vl_total_empenhado_bruto: ValorMonetario | None = None
    vl_total_cancelado_empenho: ValorMonetario | None = None
    vl_empenhado_liquido: ValorMonetario | None = None
    vl_saldo_empenhado: ValorMonetario | None = None
    vl_liquidado: ValorMonetario | None = None
    vl_pago_exercicio: ValorMonetario | None = None
    vl_saldo_dotacao: ValorMonetario | None = None


class FReservaSnapshot(LinhaFato):
    """Reserva orçamentária do PAINEL por competência (``PAINEL_RESERVAS``).

    Grão: ``(id_carga, sk_reserva, ano_referencia, mes_referencia)``. ``sk_reserva`` é
    obrigatória (a FK composta com ``ano_referencia`` não aceita -1).
    """

    TABELA: ClassVar[str] = "f_reserva_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_reserva"})

    sk_reserva: ChaveNatural
    ano_referencia: _Integer
    mes_referencia: _Mes
    data_competencia: date
    hash_registro: HashSha512
    sk_dotacao: ChaveNatural | None = None
    sk_orgao: ChaveNatural | None = None
    sk_unidade: ChaveNatural | None = None
    sk_orgao_executor: ChaveNatural | None = None
    sk_unidade_executora: ChaveNatural | None = None
    sk_funcao: ChaveNatural | None = None
    sk_subfuncao: ChaveNatural | None = None
    sk_programa: ChaveNatural | None = None
    sk_projeto_atividade: ChaveNatural | None = None
    sk_natureza_despesa: ChaveNatural | None = None
    sk_fonte_recurso: ChaveNatural | None = None
    sk_emenda: ChaveNatural | None = None
    sk_coordenacao: ChaveNatural | None = None
    sk_politica: ChaveNatural | None = None
    vl_reservado: ValorMonetario | None = None
    vl_transferido_reserva: ValorMonetario | None = None
    vl_cancelado_reserva: ValorMonetario | None = None
    vl_empenhado: ValorMonetario | None = None
    vl_saldo_reserva: ValorMonetario | None = None


class FDespesaSofSnapshot(LinhaFato):
    """Resultado de ``/despesas`` (``despesas``) no grão exato dos filtros da requisição.

    Grão: ``(id_requisicao, ordinal_registro)``. Todas as ``sk_*`` aceitam ``NULL``:
    ``None`` significa dimensão fora do filtro e é gravado como ``NULL``, nunca como -1.
    """

    TABELA: ClassVar[str] = "f_despesa_sof_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em", "hash_filtros"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_despesa_sof"})

    ordinal_registro: _Ordinal = 1
    ano_dotacao: _Integer
    mes_dotacao: _Mes
    data_competencia: date
    hash_registro: HashSha512
    chave_comum_sof: str | None = Field(default=None, max_length=240)
    sk_empresa: ChaveNatural | None = None
    sk_orgao: ChaveNatural | None = None
    sk_unidade: ChaveNatural | None = None
    sk_funcao: ChaveNatural | None = None
    sk_subfuncao: ChaveNatural | None = None
    sk_programa: ChaveNatural | None = None
    sk_projeto_atividade: ChaveNatural | None = None
    sk_categoria_despesa: ChaveNatural | None = None
    sk_grupo_despesa: ChaveNatural | None = None
    sk_modalidade: ChaveNatural | None = None
    sk_elemento: ChaveNatural | None = None
    sk_fonte_recurso: ChaveNatural | None = None
    val_orcado_inicial: ValorMonetario | None = None
    val_suplementado: ValorMonetario | None = None
    val_reduzido: ValorMonetario | None = None
    val_orcado_atualizado: ValorMonetario | None = None
    val_congelado: ValorMonetario | None = None
    val_descongelado: ValorMonetario | None = None
    val_disponivel: ValorMonetario | None = None
    val_reservado: ValorMonetario | None = None
    val_cancelado_reserva: ValorMonetario | None = None
    val_reservado_liquido: ValorMonetario | None = None
    val_empenhado: ValorMonetario | None = None
    val_anulado_empenho: ValorMonetario | None = None
    val_empenhado_liquido: ValorMonetario | None = None
    val_liquidado: ValorMonetario | None = None
    val_pago_exercicio: ValorMonetario | None = None
    val_pago_restos: ValorMonetario | None = None


class FDespesaCredorSofSnapshot(LinhaFato):
    """Resultado de ``/despesasCredor`` (``despesasCredor``) com as chaves filtradas.

    Grão: ``(id_requisicao, ordinal_registro)``. As ``sk_*`` aceitam ``NULL`` (dimensão
    fora do filtro), exceto ``sk_credor``, que é ``NOT NULL DEFAULT -1``: ``None`` vira -1.
    """

    TABELA: ClassVar[str] = "f_despesa_credor_sof_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "hash_filtros", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_despesa_credor"})

    ordinal_registro: _Ordinal = 1
    ano_exercicio: _Integer
    mes_empenho: _Mes
    data_competencia: date
    sk_credor: ChaveNatural | None = None
    hash_registro: HashSha512
    chave_comum_sof: str | None = Field(default=None, max_length=240)
    sk_empresa: ChaveNatural | None = None
    sk_orgao: ChaveNatural | None = None
    sk_unidade: ChaveNatural | None = None
    sk_funcao: ChaveNatural | None = None
    sk_subfuncao: ChaveNatural | None = None
    sk_programa: ChaveNatural | None = None
    sk_projeto_atividade: ChaveNatural | None = None
    sk_categoria_despesa: ChaveNatural | None = None
    sk_grupo_despesa: ChaveNatural | None = None
    sk_modalidade: ChaveNatural | None = None
    sk_elemento: ChaveNatural | None = None
    sk_subelemento: ChaveNatural | None = None
    sk_item_despesa: ChaveNatural | None = None
    sk_fonte_recurso: ChaveNatural | None = None
    val_total_empenhado: ValorMonetario | None = None
    val_anulado_empenho: ValorMonetario | None = None
    val_liquidado: ValorMonetario | None = None
    val_liquidado_restos: ValorMonetario | None = None
    val_empenhado_liquido: ValorMonetario | None = None
    val_pago_exercicio: ValorMonetario | None = None
    val_pago_restos: ValorMonetario | None = None


class FEmpenhoSnapshotMensal(LinhaFato):
    """Valores acumulados de empenho por competência (``empenhos`` e ``PAINEL_EMPENHOS``).

    Grão: ``(id_carga, sk_empenho, ano_referencia, mes_referencia)``. ``sk_empenho`` é
    obrigatória (a FK composta com ``ano_referencia`` não aceita -1). Não somar
    competências.
    """

    TABELA: ClassVar[str] = "f_empenho_snapshot_mensal"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_empenho"})

    sk_empenho: ChaveNatural
    ano_referencia: _Integer
    mes_referencia: _Mes
    data_competencia: date
    hash_registro: HashSha512
    sk_dotacao: ChaveNatural | None = None
    sk_credor: ChaveNatural | None = None
    sk_orgao: ChaveNatural | None = None
    sk_unidade: ChaveNatural | None = None
    sk_orgao_executor: ChaveNatural | None = None
    sk_unidade_executora: ChaveNatural | None = None
    sk_funcao: ChaveNatural | None = None
    sk_subfuncao: ChaveNatural | None = None
    sk_programa: ChaveNatural | None = None
    sk_projeto_atividade: ChaveNatural | None = None
    sk_natureza_despesa: ChaveNatural | None = None
    sk_fonte_recurso: ChaveNatural | None = None
    sk_fonte_recurso_exec: ChaveNatural | None = None
    sk_emenda: ChaveNatural | None = None
    sk_coordenacao: ChaveNatural | None = None
    sk_politica: ChaveNatural | None = None
    nk_dotacao_origem: str | None = Field(default=None, max_length=240)
    val_total_empenhado: ValorMonetario | None = None
    val_anulado_empenho: ValorMonetario | None = None
    val_empenhado_liquido: ValorMonetario | None = None
    val_liquidado: ValorMonetario | None = None
    val_liquidado_restos: ValorMonetario | None = None
    val_pago_exercicio: ValorMonetario | None = None
    val_pago_restos: ValorMonetario | None = None
    val_a_liquidar: ValorMonetario | None = None
    val_a_pagar: ValorMonetario | None = None


class FLiquidacao(LinhaFato):
    """Transação de liquidação (``liquidacoes`` e ``PAINEL_LIQUIDACOES``).

    Grão: ``(id_carga, sk_empenho, ano_liquidacao, cod_liquidacao, ordinal_registro)``.
    ``sk_empenho`` é opcional e ``NOT NULL`` sem ``DEFAULT``: ``None`` é gravado como -1, de
    forma explícita. ``ano_empenho`` e ``cod_empenho_origem`` guardam os valores da fonte mesmo
    com ``sk_empenho`` em -1.
    """

    TABELA: ClassVar[str] = "f_liquidacao"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_liquidacao"})

    # NOT NULL sem DEFAULT no DDL: None é gravado como -1, de forma explícita (Ajuste 2). A
    # coluna faz parte do UNIQUE uq_liquidacao_natural, mas cod_liquidacao completa a chave.
    sk_empenho: ChaveNatural | None = None
    sk_credor: ChaveNatural | None = None
    ordinal_registro: _Ordinal = 1
    cod_liquidacao: _Bigint
    cod_idt_eph_mvto: _Bigint | None = None
    cod_nlp: _Bigint | None = None
    cod_nlp_canc: _Bigint | None = None
    # Valores da fonte, guardados mesmo quando sk_empenho é -1 (Ajuste 2).
    ano_empenho: _Integer | None = None
    cod_empenho_origem: _Bigint | None = None
    ano_liquidacao: _Integer
    data_movimento: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 12, 31))
    data_inicio_realizacao: date | None = None
    data_fim_realizacao: date | None = None
    data_previsao_pagamento: date | None = None
    data_pagamento: date | None = None
    cod_processo_liquidacao: str | None = Field(default=None, max_length=80)
    processo_sof: _Bigint | None = None
    cod_processo_ne: str | None = Field(default=None, max_length=80)
    processo_sof_ne: _Bigint | None = None
    orgao_unidade_origem: str | None = Field(default=None, max_length=20)
    orgao_unidade_executora: str | None = Field(default=None, max_length=20)
    cod_receita_sof: _Integer | None = None
    cod_conta_despesa: CodigoContaDespesa | None = Field(default=None, max_length=8)
    cod_subelemento_despesa: _Integer | None = None
    txt_descricao_doc_liquidado: str | None = None
    ind_b3: str | None = Field(default=None, min_length=1, max_length=1)
    ind_b2: str | None = Field(default=None, min_length=1, max_length=1)
    situacao_nlp: str | None = Field(default=None, max_length=80)
    val_transacao: ValorMonetario | None = None
    val_estorno_movimento: ValorMonetario | None = None
    vl_inss: ValorMonetario | None = None
    vl_irrf: ValorMonetario | None = None
    vl_iss: ValorMonetario | None = None
    vl_outros: ValorMonetario | None = None
    vl_liquido: ValorMonetario | None = None
    vl_liquido_canc: ValorMonetario | None = None
    valor_bruto_canc: ValorMonetario | None = None
    val_bruto_pagamento: ValorMonetario | None = None
    val_desconto_pagamento: ValorMonetario | None = None
    retencoes_json: ValorJson | None = None
    codigo_retencao_ir: _Integer | None = None
    descricao_retencao_ir: str | None = Field(default=None, max_length=150)
    numero_lancamento_ir: _Bigint | None = None
    ano_lancamento_ir: _Integer | None = None
    numero_guia_ir: _Bigint | None = None
    ano_guia_ir: _Integer | None = None
    codigo_motivo_isencao_ir: _Integer | None = None
    texto_motivo_isencao_ir: str | None = Field(default=None, max_length=150)
    cod_idt_operador: str | None = Field(default=None, max_length=30)
    atualizado_por: str | None = Field(default=None, max_length=60)
    atualizado_na_origem_em: AwareDatetime | None = None
    hash_registro: HashSha512


class FCompromissoPagarSnapshot(LinhaFato):
    """Evolução de valor, cancelamento e pagamento de documento ou NLP (``compromissosPagar``).

    Grão: ``(id_carga, sk_compromisso, ordinal_registro)``. ``sk_compromisso`` é
    obrigatória.
    """

    TABELA: ClassVar[str] = "f_compromisso_pagar_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_compromisso"})

    sk_compromisso: ChaveNatural
    ordinal_registro: _Ordinal = 1
    val_documento: ValorMonetario | None = None
    val_cancelado: ValorMonetario | None = None
    val_pago: ValorMonetario | None = None
    hash_registro: HashSha512
    payload_extra: ValorJson | None = None


class FContratoSnapshot(LinhaFato):
    """Posição do contrato numa data.

    Endpoints: ``contratos``, ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``.
    Grão: ``(id_carga, sk_contrato, cod_origem_dado, data_referencia, ordinal_registro)``.
    ``sk_contrato`` é obrigatória. Sem ``data_referencia``, vale o ``DEFAULT CURRENT_DATE``.
    """

    TABELA: ClassVar[str] = "f_contrato_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_fato_contrato"})

    sk_contrato: ChaveNatural
    ordinal_registro: _Ordinal = 1
    cod_evento_sof: _Bigint | None = None
    data_referencia: date | None = None
    hash_registro: HashSha512
    prazo_meses: int | None = Field(default=None, strict=True, ge=0, le=_INT4_MAX)
    dias_reajuste: _Integer | None = None
    data_inicial_ultimo_reajuste: date | None = None
    valor_principal: ValorMonetario | None = None
    valor_aditamentos: ValorMonetario | None = None
    valor_reajustes: ValorMonetario | None = None
    valor_anulacao: ValorMonetario | None = None
    valor_total_empenhado: ValorMonetario | None = None
    valor_anulado_empenho: ValorMonetario | None = None
    valor_empenhado_liquido: ValorMonetario | None = None
    valor_liquidado: ValorMonetario | None = None
    valor_pago: ValorMonetario | None = None
    valor_assinado: ValorMonetario | None = None
    valor_anual_assinado: ValorMonetario | None = None
    valor_anual_corrigido: ValorMonetario | None = None
    valor_caf: ValorMonetario | None = None
    valor_total: ValorMonetario | None = None


class FContratoMensal(LinhaFato):
    """Valor mensal do contrato.

    Endpoints: ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``.
    Grão: ``(id_carga, sk_contrato, cod_origem_dado, mes_referencia)``, com
    ``mes_referencia`` no primeiro dia do mês. ``sk_contrato`` é obrigatória.
    """

    TABELA: ClassVar[str] = "f_contrato_mensal"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_contrato_mensal", "atualizado_em"}
    )

    sk_contrato: ChaveNatural
    mes_referencia: date
    valor_mes: ValorMonetario | None = None
    hash_registro: HashSha512

    @field_validator("mes_referencia")
    @classmethod
    def _primeiro_dia_do_mes(cls, valor: date) -> date:
        """Espelha ``chk_fcm_primeiro_dia``: ``EXTRACT(DAY FROM mes_referencia) = 1``."""
        if valor.day != 1:
            raise ValueError("mes_referencia deve ser o primeiro dia do mês")
        return valor


class FContratoEvento(LinhaFato):
    """Evento do contrato: aditamento, reajuste, anulação e histórico.

    Endpoints: ``contratos``, ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``.
    Grão: ``(id_carga, sk_contrato, cod_origem_dado, nk_evento)``. ``sk_contrato`` é
    obrigatória.
    """

    TABELA: ClassVar[str] = "f_contrato_evento"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_evento"})

    sk_contrato: ChaveNatural
    nk_evento: str = Field(max_length=200)
    cod_evento_sof: _Bigint | None = None
    tipo_evento: TipoEventoContrato
    data_evento: date | None = None
    tipo_aditamento: str | None = Field(default=None, max_length=80)
    descricao: str | None = None
    percentual: _PercentualEvento | None = None
    valor: ValorMonetario | None = None
    novo_valor_anual: ValorMonetario | None = None
    novo_valor_assinado: ValorMonetario | None = None
    reforma: bool | None = None
    observacao: str | None = None
    payload_extra: ValorJson | None = None
    hash_registro: HashSha512


class FContratoIndiceAnual(LinhaFato):
    """Índice e valores reajustados do contrato por ano.

    Endpoints: ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``.
    Grão: ``(id_carga, sk_contrato, cod_origem_dado, ano_referencia)``. ``sk_contrato`` é
    obrigatória.
    """

    TABELA: ClassVar[str] = "f_contrato_indice_anual"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_contrato_indice", "atualizado_em"}
    )

    sk_contrato: ChaveNatural
    ano_referencia: int = Field(strict=True, ge=2000, le=2100)
    indice_reajuste: _IndiceReajuste | None = None
    valor_anual_base: ValorMonetario | None = None
    valor_anual_reajustado: ValorMonetario | None = None
    hash_registro: HashSha512


class FMovimentoReceitaSnapshot(LinhaFato):
    """Movimento de receita (``movimentosReceita``).

    Grão: ``(id_requisicao, ordinal_registro)``. As ``sk_*`` são ``NOT NULL DEFAULT -1``:
    ``None`` vira -1.
    """

    TABELA: ClassVar[str] = "f_movimento_receita_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_movimento_receita"})

    ordinal_registro: _Ordinal = 1
    ano_exercicio: _Integer
    mes_ate_movimento: _Mes | None = None
    data_competencia: date | None = None
    sk_empresa: ChaveNatural | None = None
    sk_conta_receita: ChaveNatural | None = None
    cod_movimento_receita: str = Field(max_length=30)
    desc_movimento_receita: str | None = Field(default=None, max_length=255)
    val_orcado_inicial: ValorMonetario | None = None
    val_realizado: ValorMonetario | None = None
    hash_registro: HashSha512


class FMovimentoCartao(LinhaFato):
    """Transação de cartão de despesa (``movimentoCartoesDeDespesa``).

    Grão: ``(id_carga, nk_movimento)``. As ``sk_*`` são ``NOT NULL DEFAULT -1``: ``None``
    vira -1.
    """

    TABELA: ClassVar[str] = "f_movimento_cartao"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_movimento_cartao"})

    sk_cartao_despesa: ChaveNatural | None = None
    sk_orgao: ChaveNatural | None = None
    nk_movimento: str = Field(max_length=240)
    data_transacao: date
    tipo_transacao: str | None = Field(default=None, max_length=40)
    nome_portador: str | None = Field(default=None, max_length=255)
    cpf_portador_mascarado: str | None = Field(default=None, max_length=20)
    hash_cpf_portador: HashSha512 | None = None
    num_cartao_mascarado: str | None = Field(default=None, max_length=40)
    cod_convenio: str | None = Field(default=None, max_length=40)
    nome_convenio: str | None = Field(default=None, max_length=255)
    cod_centro_custo: str | None = Field(default=None, max_length=60)
    nome_centro_custo: str | None = Field(default=None, max_length=255)
    cod_unidade_faturamento: str | None = Field(default=None, max_length=40)
    nome_unidade_faturamento: str | None = Field(default=None, max_length=255)
    cnpj_estabelecimento: str | None = Field(default=None, max_length=14, pattern=r"^[0-9]{14}$")
    nome_estabelecimento: str | None = Field(default=None, max_length=255)
    moeda: str | None = Field(default=None, max_length=10)
    valor_transacao: ValorMonetario | None = None
    hash_registro: HashSha512


class FExecucaoPainelSnapshot(LinhaFato):
    """Execução orçamentária do PAINEL por órgão, coordenação, política e PA.

    Endpoint: ``PAINEL_EXECUCAO``.
    Grão: ``(id_carga, ano_referencia, nk_linha)``. As ``sk_*`` são ``NOT NULL DEFAULT -1``:
    ``None`` vira -1.
    """

    TABELA: ClassVar[str] = "f_execucao_painel_snapshot"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset(
        {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em"}
    )
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset({"sk_execucao_painel"})

    nk_linha: str = Field(max_length=240)
    ano_referencia: _Integer
    data_referencia: date
    hash_registro: HashSha512
    sk_orgao: ChaveNatural | None = None
    sk_coordenacao: ChaveNatural | None = None
    sk_politica: ChaveNatural | None = None
    sk_programa: ChaveNatural | None = None
    sk_projeto_atividade: ChaveNatural | None = None
    sk_natureza_despesa: ChaveNatural | None = None
    sk_fonte_recurso: ChaveNatural | None = None
    pa: str | None = Field(default=None, max_length=40)
    pa_nome: str | None = Field(default=None, max_length=255)
    detalhe: str | None = None
    coordenacao_nome_origem: str | None = Field(default=None, max_length=255)
    politica_nome_origem: str | None = Field(default=None, max_length=255)
    programa_nome_origem: str | None = Field(default=None, max_length=255)
    rubrica_nome_origem: str | None = Field(default=None, max_length=255)
    fonte_nome_origem: str | None = Field(default=None, max_length=255)
    tipo_pa: str | None = Field(default=None, max_length=40)
    vinculacao_pmsp: str | None = Field(default=None, max_length=160)
    orgao_sigla_origem: str | None = Field(default=None, max_length=30)
    orgao_nome_origem: str | None = Field(default=None, max_length=255)
    vl_inicial: ValorMonetario | None = None
    vl_atualizado: ValorMonetario | None = None
    vl_congelado: ValorMonetario | None = None
    vl_descongelado: ValorMonetario | None = None
    vl_empenhado: ValorMonetario | None = None
    vl_liquidado: ValorMonetario | None = None
    vl_pago: ValorMonetario | None = None
    vl_saldo: ValorMonetario | None = None


class BDotacaoCoordenacao(LinhaPonte):
    """Vínculo entre dotação e coordenação, com percentual de alocação e vigência.

    ``sk_dotacao`` e ``sk_coordenacao`` são obrigatórias. Sem sobreposição de períodos para
    o mesmo par (``validar_intervalo_ponte``).
    """

    TABELA: ClassVar[str] = "b_dotacao_coordenacao"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset({"id_carga"})
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_dotacao_coordenacao", "valido_de", "valido_ate", "ativo", "id_carga_fim"}
    )

    sk_dotacao: ChaveNatural
    sk_coordenacao: ChaveNatural
    percentual_alocacao: _Percentual | None = None


class BDotacaoPolitica(LinhaPonte):
    """Vínculo entre dotação e política, com percentual de alocação e vigência.

    ``sk_dotacao`` e ``sk_politica`` são obrigatórias. Sem sobreposição de períodos para o
    mesmo par (``validar_intervalo_ponte``).
    """

    TABELA: ClassVar[str] = "b_dotacao_politica"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset({"id_carga"})
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_dotacao_politica", "valido_de", "valido_ate", "ativo", "id_carga_fim"}
    )

    sk_dotacao: ChaveNatural
    sk_politica: ChaveNatural
    percentual_alocacao: _Percentual | None = None


class BContratoCredor(LinhaPonte):
    """Vínculo entre contrato e credor, com vigência.

    ``sk_contrato`` e ``sk_credor`` são obrigatórias. Sem sobreposição de períodos para o
    mesmo trio com ``cod_origem_dado`` (``validar_intervalo_ponte``).
    """

    TABELA: ClassVar[str] = "b_contrato_credor"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset({"cod_origem_dado", "id_carga"})
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_contrato_credor", "id_carga_fim", "valido_de", "valido_ate", "ativo"}
    )

    sk_contrato: ChaveNatural
    sk_credor: ChaveNatural


class BContratoDotacao(LinhaPonte):
    """Vínculo entre contrato e dotação, com percentual e valor alocados e vigência.

    ``sk_contrato`` e ``sk_dotacao`` são obrigatórias. Sem sobreposição de períodos para o
    mesmo trio com ``cod_origem_dado`` (``validar_intervalo_ponte``).
    """

    TABELA: ClassVar[str] = "b_contrato_dotacao"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset({"cod_origem_dado", "id_carga"})
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_contrato_dotacao", "id_carga_fim", "valido_de", "valido_ate", "ativo"}
    )

    sk_contrato: ChaveNatural
    sk_dotacao: ChaveNatural
    percentual_alocacao: _Percentual | None = None
    valor_alocado: ValorMonetario | None = None


class BContratoCoordenacao(LinhaPonte):
    """Vínculo entre contrato e coordenação, com vigência.

    ``sk_contrato`` e ``sk_coordenacao`` são obrigatórias. Sem sobreposição de períodos
    para o mesmo par (``validar_intervalo_ponte``).
    """

    TABELA: ClassVar[str] = "b_contrato_coordenacao"
    COLUNAS_CONTEXTO: ClassVar[frozenset[str]] = frozenset({"id_carga"})
    COLUNAS_GERENCIADAS: ClassVar[frozenset[str]] = frozenset(
        {"sk_contrato_coordenacao", "id_carga_fim", "valido_de", "valido_ate", "ativo"}
    )

    sk_contrato: ChaveNatural
    sk_coordenacao: ChaveNatural


MODELOS_FATO: Final[tuple[type[LinhaFato], ...]] = (
    FDotacaoSofSnapshot,
    FReservaSnapshot,
    FDespesaSofSnapshot,
    FDespesaCredorSofSnapshot,
    FEmpenhoSnapshotMensal,
    FLiquidacao,
    FCompromissoPagarSnapshot,
    FContratoSnapshot,
    FContratoMensal,
    FContratoEvento,
    FContratoIndiceAnual,
    FMovimentoReceitaSnapshot,
    FMovimentoCartao,
    FExecucaoPainelSnapshot,
)
"""Os 14 modelos de fato, na ordem do DDL."""

MODELOS_PONTE: Final[tuple[type[LinhaPonte], ...]] = (
    BDotacaoCoordenacao,
    BDotacaoPolitica,
    BContratoCredor,
    BContratoDotacao,
    BContratoCoordenacao,
)
"""Os 5 modelos de ponte, na ordem do DDL."""
