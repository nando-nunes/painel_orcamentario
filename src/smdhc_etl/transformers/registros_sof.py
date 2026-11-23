"""Modelos dos itens retornados pelos endpoints da API-SOF v4.

Os valores monetários (``val*``) aceitam ``Decimal`` e ``int``: com
``json.loads(..., parse_float=Decimal)``, um número sem parte fracionária (``0``, ``1500``) chega
como ``int``. ``parsers.valor_monetario`` normaliza os dois para duas casas.
"""

from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from smdhc_etl.domain.catalogo import Endpoint


class _RegistroSof(BaseModel):
    """Configuração comum para contratos brutos e evolutivos da API-SOF."""

    model_config = ConfigDict(strict=True, extra="ignore", populate_by_name=True)


class RegistroDespesaSof(_RegistroSof):
    """Item de ``despesas`` (dotação orçamentária)."""

    val_orcado_inicial: Decimal | int | None = Field(default=None, alias="valOrcadoInicial")
    val_suplementado: Decimal | int | None = Field(default=None, alias="valSuplementado")
    val_reduzido: Decimal | int | None = Field(default=None, alias="valReduzido")
    val_orcado_atualizado: Decimal | int | None = Field(default=None, alias="valOrcadoAtualizado")
    val_congelado: Decimal | int | None = Field(default=None, alias="valCongelado")
    val_descongelado: Decimal | int | None = Field(default=None, alias="valDescongelado")
    val_disponivel: Decimal | int | None = Field(default=None, alias="valDisponivel")
    val_reservado: Decimal | int | None = Field(default=None, alias="valReservado")
    val_cancelado_reserva: Decimal | int | None = Field(default=None, alias="valCanceladoReserva")
    val_reservado_liquido: Decimal | int | None = Field(default=None, alias="valReservadoLiquido")
    val_empenhado: Decimal | int | None = Field(default=None, alias="valEmpenhado")
    val_anulado_empenho: Decimal | int | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | int | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | int | None = Field(default=None, alias="valLiquidado")
    val_pago_exercicio: Decimal | int | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | int | None = Field(default=None, alias="valPagoRestos")


class RegistroEmpenhoSof(_RegistroSof):
    """Item de ``empenhos``."""

    cod_empenho: int | str | None = Field(default=None, alias="codEmpenho")
    ano_empenho: int | str | None = Field(default=None, alias="anoEmpenho")
    num_cpf_cnpj: int | str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    mes_empenho: int | str | None = Field(default=None, alias="mesEmpenho")
    dat_empenho: str | None = Field(default=None, alias="datEmpenho")
    cod_empresa: int | str | None = Field(default=None, alias="codEmpresa")
    nom_empresa: str | None = Field(default=None, alias="nomEmpresa")
    cod_orgao: int | str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")
    cod_unidade: int | str | None = Field(default=None, alias="codUnidade")
    txt_descricao_unidade: str | None = Field(default=None, alias="txtDescricaoUnidade")
    cod_funcao: int | str | None = Field(default=None, alias="codFuncao")
    txt_descricao_funcao: str | None = Field(default=None, alias="txtDescricaoFuncao")
    cod_programa: int | str | None = Field(default=None, alias="codPrograma")
    txt_descricao_programa: str | None = Field(default=None, alias="txtDescricaoPrograma")
    cod_sub_funcao: int | str | None = Field(default=None, alias="codSubFuncao")
    txt_descricao_sub_funcao: str | None = Field(default=None, alias="txtDescricaoSubFuncao")
    cod_projeto_atividade: int | str | None = Field(default=None, alias="codProjetoAtividade")
    txt_descricao_projeto_atividade: str | None = Field(
        default=None, alias="txtDescricaoProjetoAtividade"
    )
    cod_processo: int | str | None = Field(default=None, alias="codProcesso")
    cod_categoria: int | str | None = Field(default=None, alias="codCategoria")
    txt_categoria_economica: str | None = Field(default=None, alias="txtCategoriaEconomica")
    cod_grupo: int | str | None = Field(default=None, alias="codGrupo")
    txt_grupo_despesa: str | None = Field(default=None, alias="txtGrupoDespesa")
    cod_modalidade: int | str | None = Field(default=None, alias="codModalidade")
    txt_modalidade_aplicacao: str | None = Field(default=None, alias="txtModalidadeAplicacao")
    cod_elemento: int | str | None = Field(default=None, alias="codElemento")
    txt_descricao_elemento: str | None = Field(default=None, alias="txtDescricaoElemento")
    cod_fonte_recurso: int | str | None = Field(default=None, alias="codFonteRecurso")
    txt_descricao_fonte_recurso: str | None = Field(default=None, alias="txtDescricaoFonteRecurso")
    cod_item_despesa: int | str | None = Field(default=None, alias="codItemDespesa")
    txt_descricao_item_despesa: str | None = Field(default=None, alias="txtDescricaoItemDespesa")
    cod_sub_elemento: int | str | None = Field(default=None, alias="codSubElemento")
    txt_descricao_sub_elemento: str | None = Field(default=None, alias="txtDescricaoSubElemento")
    num_reserva: int | str | None = Field(default=None, alias="numReserva")
    val_total_empenhado: Decimal | int | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | int | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | int | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | int | None = Field(default=None, alias="valLiquidado")
    val_liquidado_restos: Decimal | int | None = Field(default=None, alias="valLiquidadoRestos")
    val_pago_exercicio: Decimal | int | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | int | None = Field(default=None, alias="valPagoRestos")


class RegistroContratoSof(_RegistroSof):
    """Item de ``contratos``."""

    cod_contrato: int | str | None = Field(default=None, alias="codContrato")
    ano_contrato: int | str | None = Field(default=None, alias="anoContrato")
    cod_empresa: int | str | None = Field(default=None, alias="codEmpresa")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    cod_orgao: int | str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")
    txt_objeto_contrato: str | None = Field(default=None, alias="txtObjetoContrato")
    dat_vigencia: str | None = Field(default=None, alias="datVigencia")
    dat_publicacao_contrato: str | None = Field(default=None, alias="datPublicacaoContrato")
    dat_assinatura_contrato: str | None = Field(default=None, alias="datAssinaturaContrato")
    num_original_contrato: int | str | None = Field(default=None, alias="numOriginalContrato")
    cod_processo: int | str | None = Field(default=None, alias="codProcesso")
    cod_evento: int | str | None = Field(default=None, alias="codEvento")
    val_principal: Decimal | int | None = Field(default=None, alias="valPrincipal")
    val_aditamentos: Decimal | int | None = Field(default=None, alias="valAditamentos")
    val_reajustes: Decimal | int | None = Field(default=None, alias="valReajustes")
    val_anulacao: Decimal | int | None = Field(default=None, alias="valAnulacao")
    val_total_empenhado: Decimal | int | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | int | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | int | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | int | None = Field(default=None, alias="valLiquidado")
    val_pago: Decimal | int | None = Field(default=None, alias="valPago")
    cod_modalidade: int | str | None = Field(default=None, alias="codModalidade")
    txt_descricao_modalidade: str | None = Field(default=None, alias="txtDescricaoModalidade")
    cod_tipo_contratacao: int | str | None = Field(default=None, alias="codTipoContratacao")
    txt_tipo_contratacao: str | None = Field(default=None, alias="txtTipoContratacao")


class RegistroDespesaCredorSof(_RegistroSof):
    """Item de ``despesasCredor``."""

    num_cpf_cnpj: int | str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    val_total_empenhado: Decimal | int | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | int | None = Field(default=None, alias="valAnuladoEmpenho")
    val_liquidado: Decimal | int | None = Field(default=None, alias="valLiquidado")
    val_liquidado_restos: Decimal | int | None = Field(default=None, alias="valLiquidadoRestos")
    val_empenhado_liquido: Decimal | int | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_pago_exercicio: Decimal | int | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | int | None = Field(default=None, alias="valPagoRestos")


class RegistroLiquidacaoSof(_RegistroSof):
    """Item de ``liquidacoes``."""

    cod_liquidacao: int | str | None = Field(default=None, alias="codLiquidacao")
    ano_liquidacao: int | str | None = Field(default=None, alias="anoLiquidacao")
    dat_movimento: str | None = Field(default=None, alias="datMovimento")
    val_transacao: Decimal | int | None = Field(default=None, alias="valTransacao")


class RegistroMovimentoReceitaSof(_RegistroSof):
    """Item de ``movimentosReceita``."""

    cod_movimento_receita: int | str | None = Field(default=None, alias="codMovimentoReceita")
    txt_descricao_movimento_receita: str | None = Field(
        default=None, alias="txtDescricaoMovimentoReceita"
    )
    val_orcado_inicial: Decimal | int | None = Field(default=None, alias="valOrcadoInicial")
    val_realizado: Decimal | int | None = Field(default=None, alias="valRealizado")


class RegistroCredorSof(_RegistroSof):
    """Item de ``credores``."""

    num_cpf_cnpj: int | str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    txt_nome_fantasia: str | None = Field(default=None, alias="txtNomeFantasia")
    txt_tipo_natureza: str | None = Field(default=None, alias="txtTipoNatureza")


class RegistroModalidadeSof(_RegistroSof):
    """Item de ``modalidades``."""

    cod_modalidade: int | str | None = Field(default=None, alias="codModalidade")
    txt_descricao_modalidade: str | None = Field(default=None, alias="txtDescricaoModalidade")


class RegistroContaReceitaSof(_RegistroSof):
    """Item de ``contasReceita``."""

    cod_receita: int | str | None = Field(default=None, alias="codReceita")
    txt_descricao_receita: str | None = Field(default=None, alias="txtDescricaoReceita")


class RegistroFuncaoSof(_RegistroSof):
    """Item de ``funcoes``."""

    cod_funcao: int | str | None = Field(default=None, alias="codFuncao")
    txt_descricao_funcao: str | None = Field(default=None, alias="txtDescricaoFuncao")


class RegistroElementoSof(_RegistroSof):
    """Item de ``elementos``."""

    cod_elemento: int | str | None = Field(default=None, alias="codElemento")
    txt_descricao_elemento: str | None = Field(default=None, alias="txtDescricaoElemento")


class RegistroGrupoSof(_RegistroSof):
    """Item de ``grupos``."""

    cod_grupo: int | str | None = Field(default=None, alias="codGrupo")
    txt_descricao_grupo: str | None = Field(default=None, alias="txtDescricaoGrupo")


class RegistroCategoriaSof(_RegistroSof):
    """Item de ``categorias``."""

    cod_categoria: int | str | None = Field(default=None, alias="codCategoria")
    txt_descricao_categoria: str | None = Field(default=None, alias="txtDescricaoCategoria")


class RegistroCredorContratoSof(_RegistroSof):
    """Item de ``credoresDeContrato``."""

    num_cpf_cnpj: int | str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    txt_tipo_natureza: str | None = Field(default=None, alias="txtTipoNatureza")


class RegistroSubElementoSof(_RegistroSof):
    """Item de ``subElementos``."""

    sub_elemento: str | int | None = Field(
        default=None,
        alias="SubElemento",
        validation_alias=AliasChoices("subElemento", "SubElemento", "codSubElemento"),
    )
    txt_descricao_sub_elemento: str | int | None = Field(
        default=None, alias="txtDescricaoSubElemento"
    )


class RegistroProgramaSof(_RegistroSof):
    """Item de ``programas``."""

    cod_programa: int | str | None = Field(default=None, alias="codPrograma")
    txt_descricao_programa: str | None = Field(default=None, alias="txtDescricaoPrograma")


class RegistroFonteRecursoSof(_RegistroSof):
    """Item de ``fonteRecursos``."""

    cod_fonte_recurso: int | str | None = Field(default=None, alias="codFonteRecurso")
    txt_descricao_fonte_recurso: str | None = Field(default=None, alias="txtDescricaoFonteRecurso")


class RegistroProjetoAtividadeSof(_RegistroSof):
    """Item de ``projetosAtividades``."""

    cod_projeto_atividade: int | str | None = Field(default=None, alias="codProjetoAtividade")
    txt_descricao_projeto_atividade: str | None = Field(
        default=None, alias="txtDescricaoProjetoAtividade"
    )


class RegistroEmpresaSof(_RegistroSof):
    """Item de ``empresas``."""

    cod_empresa: int | str | None = Field(default=None, alias="codEmpresa")
    nom_empresa: str | None = Field(default=None, alias="nomEmpresa")


class RegistroSubFuncaoSof(_RegistroSof):
    """Item de ``subFuncoes``."""

    cod_sub_funcao: int | str | None = Field(default=None, alias="codSubFuncao")
    txt_descricao_sub_funcao: str | None = Field(default=None, alias="txtDescricaoSubFuncao")


class RegistroOrgaoSof(_RegistroSof):
    """Item de ``orgaos``."""

    cod_orgao: int | str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")


class RegistroItemDespesaSof(_RegistroSof):
    """Item de ``itensDespesa``."""

    cod_item_despesa: int | str | None = Field(default=None, alias="codItemDespesa")
    txt_descricao_item_despesa: str | None = Field(default=None, alias="txtDescricaoItemDespesa")


class RegistroUnidadeSof(_RegistroSof):
    """Item de ``unidades``."""

    cod_unidade: int | str | None = Field(default=None, alias="codUnidade")
    txt_descricao_unidade: str | None = Field(default=None, alias="txtDescricaoUnidade")


class RegistroCompromissoPagarSof(_RegistroSof):
    """Item de ``compromissosPagar``."""

    identificador_empenho: int | str | None = Field(default=None, alias="identificadorEmpenho")
    numero_empenho: int | str | None = Field(default=None, alias="numeroEmpenho")
    ano_empenho: int | str | None = Field(default=None, alias="anoEmpenho")
    processo_empenho: int | str | None = Field(default=None, alias="processoEmpenho")
    numero_documento: int | str | None = Field(default=None, alias="numeroDocumento")
    codigo_orgao: int | str | None = Field(default=None, alias="codigoOrgao")
    data_emissao: str | None = Field(default=None, alias="dataEmissao")
    data_vencimento: str | None = Field(default=None, alias="dataVencimento")
    cpf_cnpj_credor: int | str | None = Field(default=None, alias="cpfCnpjCredor")
    razao_social_credor: str | None = Field(default=None, alias="razaoSocialCredor")
    valor_documento: Decimal | int | str | None = Field(default=None, alias="valorDocumento")
    valor_cancelado: Decimal | int | str | None = Field(default=None, alias="valorCancelado")
    valor_pago: Decimal | int | str | None = Field(default=None, alias="valorPago")
    tipo_documento: str | None = Field(default=None, alias="tipoDocumento")
    tipo_pagamento: str | None = Field(default=None, alias="tipoPagamento")
    nr_nlp: int | str | None = Field(default=None, alias="nrNLP")
    ano_nlp: int | str | None = Field(default=None, alias="anoNLP")
    codigo_empresa: int | str | None = Field(default=None, alias="codigoEmpresa")


MODELOS_REGISTRO_SOF: Final[Mapping[Endpoint, type[BaseModel]]] = MappingProxyType(
    {
        Endpoint.DESPESAS: RegistroDespesaSof,
        Endpoint.EMPENHOS: RegistroEmpenhoSof,
        Endpoint.CONTRATOS: RegistroContratoSof,
        Endpoint.DESPESAS_CREDOR: RegistroDespesaCredorSof,
        Endpoint.LIQUIDACOES: RegistroLiquidacaoSof,
        Endpoint.MOVIMENTOS_RECEITA: RegistroMovimentoReceitaSof,
        Endpoint.CREDORES: RegistroCredorSof,
        Endpoint.MODALIDADES: RegistroModalidadeSof,
        Endpoint.CONTAS_RECEITA: RegistroContaReceitaSof,
        Endpoint.FUNCOES: RegistroFuncaoSof,
        Endpoint.ELEMENTOS: RegistroElementoSof,
        Endpoint.GRUPOS: RegistroGrupoSof,
        Endpoint.CATEGORIAS: RegistroCategoriaSof,
        Endpoint.CREDORES_DE_CONTRATO: RegistroCredorContratoSof,
        Endpoint.SUB_ELEMENTOS: RegistroSubElementoSof,
        Endpoint.PROGRAMAS: RegistroProgramaSof,
        Endpoint.FONTE_RECURSOS: RegistroFonteRecursoSof,
        Endpoint.PROJETOS_ATIVIDADES: RegistroProjetoAtividadeSof,
        Endpoint.EMPRESAS: RegistroEmpresaSof,
        Endpoint.SUB_FUNCOES: RegistroSubFuncaoSof,
        Endpoint.ORGAOS: RegistroOrgaoSof,
        Endpoint.ITENS_DESPESA: RegistroItemDespesaSof,
        Endpoint.UNIDADES: RegistroUnidadeSof,
        Endpoint.COMPROMISSOS_PAGAR: RegistroCompromissoPagarSof,
    }
)
"""Modelo de item por endpoint cuja origem é a API-SOF."""
