"""Modelos dos itens retornados pelos 26 endpoints da API-SOF v4."""

from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.domain.catalogo import Endpoint


class _RegistroSof(BaseModel):
    """Configuração comum para contratos brutos e evolutivos da API-SOF."""

    model_config = ConfigDict(strict=True, extra="ignore", populate_by_name=True)


class RegistroDespesaSof(_RegistroSof):
    """Item de ``despesas`` (dotação orçamentária)."""

    val_orcado_inicial: Decimal | None = Field(default=None, alias="valOrcadoInicial")
    val_suplementado: Decimal | None = Field(default=None, alias="valSuplementado")
    val_reduzido: Decimal | None = Field(default=None, alias="valReduzido")
    val_orcado_atualizado: Decimal | None = Field(default=None, alias="valOrcadoAtualizado")
    val_congelado: Decimal | None = Field(default=None, alias="valCongelado")
    val_descongelado: Decimal | None = Field(default=None, alias="valDescongelado")
    val_disponivel: Decimal | None = Field(default=None, alias="valDisponivel")
    val_reservado: Decimal | None = Field(default=None, alias="valReservado")
    val_cancelado_reserva: Decimal | None = Field(default=None, alias="valCanceladoReserva")
    val_reservado_liquido: Decimal | None = Field(default=None, alias="valReservadoLiquido")
    val_empenhado: Decimal | None = Field(default=None, alias="valEmpenhado")
    val_anulado_empenho: Decimal | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | None = Field(default=None, alias="valLiquidado")
    val_pago_exercicio: Decimal | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | None = Field(default=None, alias="valPagoRestos")


class RegistroEmpenhoSof(_RegistroSof):
    """Item de ``empenhos``."""

    cod_empenho: int | None = Field(default=None, alias="codEmpenho")
    ano_empenho: int | None = Field(default=None, alias="anoEmpenho")
    num_cpf_cnpj: str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    mes_empenho: int | None = Field(default=None, alias="mesEmpenho")
    dat_empenho: str | None = Field(default=None, alias="datEmpenho")
    cod_empresa: str | None = Field(default=None, alias="codEmpresa")
    nom_empresa: str | None = Field(default=None, alias="nomEmpresa")
    cod_orgao: str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")
    cod_unidade: str | None = Field(default=None, alias="codUnidade")
    txt_descricao_unidade: str | None = Field(default=None, alias="txtDescricaoUnidade")
    txt_descricao_funcao: str | None = Field(default=None, alias="txtDescricaoFuncao")
    cod_programa: str | None = Field(default=None, alias="codPrograma")
    txt_descricao_programa: str | None = Field(default=None, alias="txtDescricaoPrograma")
    cod_sub_funcao: str | None = Field(default=None, alias="codSubFuncao")
    txt_descricao_sub_funcao: str | None = Field(default=None, alias="txtDescricaoSubFuncao")
    cod_projeto_atividade: str | None = Field(default=None, alias="codProjetoAtividade")
    txt_descricao_projeto_atividade: str | None = Field(
        default=None, alias="txtDescricaoProjetoAtividade"
    )
    cod_processo: str | None = Field(default=None, alias="codProcesso")
    cod_categoria: int | None = Field(default=None, alias="codCategoria")
    txt_categoria_economica: str | None = Field(default=None, alias="txtCategoriaEconomica")
    cod_grupo: int | None = Field(default=None, alias="codGrupo")
    txt_grupo_despesa: str | None = Field(default=None, alias="txtGrupoDespesa")
    cod_modalidade: int | None = Field(default=None, alias="codModalidade")
    txt_modalidade_aplicacao: str | None = Field(default=None, alias="txtModalidadeAplicacao")
    cod_elemento: str | None = Field(default=None, alias="codElemento")
    txt_descricao_elemento: str | None = Field(default=None, alias="txtDescricaoElemento")
    cod_fonte_recurso: str | None = Field(default=None, alias="codFonteRecurso")
    txt_descricao_fonte_recurso: str | None = Field(default=None, alias="txtDescricaoFonteRecurso")
    cod_item_despesa: str | None = Field(default=None, alias="codItemDespesa")
    txt_descricao_item_despesa: str | None = Field(default=None, alias="txtDescricaoItemDespesa")
    cod_sub_elemento: str | None = Field(default=None, alias="codSubElemento")
    txt_descricao_sub_elemento: str | None = Field(default=None, alias="txtDescricaoSubElemento")
    num_reserva: int | None = Field(default=None, alias="numReserva")
    val_total_empenhado: Decimal | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | None = Field(default=None, alias="valLiquidado")
    val_liquidado_restos: Decimal | None = Field(default=None, alias="valLiquidadoRestos")
    val_pago_exercicio: Decimal | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | None = Field(default=None, alias="valPagoRestos")


class RegistroContratoSof(_RegistroSof):
    """Item de ``contratos``."""

    cod_contrato: int | None = Field(default=None, alias="codContrato")
    ano_contrato: int | None = Field(default=None, alias="anoContrato")
    cod_empresa: str | None = Field(default=None, alias="codEmpresa")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    cod_orgao: str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")
    txt_objeto_contrato: str | None = Field(default=None, alias="txtObjetoContrato")
    dat_vigencia: str | None = Field(default=None, alias="datVigencia")
    dat_publicacao_contrato: str | None = Field(default=None, alias="datPublicacaoContrato")
    dat_assinatura_contrato: str | None = Field(default=None, alias="datAssinaturaContrato")
    num_original_contrato: int | None = Field(default=None, alias="numOriginalContrato")
    cod_processo: str | None = Field(default=None, alias="codProcesso")
    cod_evento: int | None = Field(default=None, alias="codEvento")
    val_principal: Decimal | None = Field(default=None, alias="valPrincipal")
    val_aditamentos: Decimal | None = Field(default=None, alias="valAditamentos")
    val_reajustes: Decimal | None = Field(default=None, alias="valReajustes")
    val_anulacao: Decimal | None = Field(default=None, alias="valAnulacao")
    val_total_empenhado: Decimal | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | None = Field(default=None, alias="valAnuladoEmpenho")
    val_empenhado_liquido: Decimal | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_liquidado: Decimal | None = Field(default=None, alias="valLiquidado")
    val_pago: Decimal | None = Field(default=None, alias="valPago")
    cod_modalidade: int | None = Field(default=None, alias="codModalidade")
    txt_descricao_modalidade: str | None = Field(default=None, alias="txtDescricaoModalidade")
    cod_tipo_contratacao: int | None = Field(default=None, alias="codTipoContratacao")
    txt_tipo_contratacao: str | None = Field(default=None, alias="txtTipoContratacao")


class RegistroDespesaCredorSof(_RegistroSof):
    """Item de ``despesasCredor``."""

    num_cpf_cnpj: str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    val_total_empenhado: Decimal | None = Field(default=None, alias="valTotalEmpenhado")
    val_anulado_empenho: Decimal | None = Field(default=None, alias="valAnuladoEmpenho")
    val_liquidado: Decimal | None = Field(default=None, alias="valLiquidado")
    val_liquidado_restos: Decimal | None = Field(default=None, alias="valLiquidadoRestos")
    val_empenhado_liquido: Decimal | None = Field(default=None, alias="valEmpenhadoLiquido")
    val_pago_exercicio: Decimal | None = Field(default=None, alias="valPagoExercicio")
    val_pago_restos: Decimal | None = Field(default=None, alias="valPagoRestos")


class RegistroLiquidacaoSof(_RegistroSof):
    """Item de ``liquidacoes``."""

    cod_liquidacao: int | None = Field(default=None, alias="codLiquidacao")
    ano_liquidacao: int | None = Field(default=None, alias="anoLiquidacao")
    dat_movimento: str | None = Field(default=None, alias="datMovimento")
    val_transacao: Decimal | None = Field(default=None, alias="valTransacao")


class RegistroMovimentoReceitaSof(_RegistroSof):
    """Item de ``movimentosReceita``."""

    cod_movimento_receita: int | None = Field(default=None, alias="codMovimentoReceita")
    txt_descricao_movimento_receita: str | None = Field(
        default=None, alias="txtDescricaoMovimentoReceita"
    )
    val_orcado_inicial: Decimal | None = Field(default=None, alias="valOrcadoInicial")
    val_realizado: Decimal | None = Field(default=None, alias="valRealizado")


class RegistroCredorSof(_RegistroSof):
    """Item de ``credores``."""

    num_cpf_cnpj: str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    txt_nome_fantasia: str | None = Field(default=None, alias="txtNomeFantasia")
    txt_tipo_natureza: str | None = Field(default=None, alias="txtTipoNatureza")


class RegistroModalidadeSof(_RegistroSof):
    """Item de ``modalidades``."""

    cod_modalidade: str | None = Field(default=None, alias="codModalidade")
    txt_descricao_modalidade: str | None = Field(default=None, alias="txtDescricaoModalidade")


class RegistroContaReceitaSof(_RegistroSof):
    """Item de ``contasReceita``."""

    cod_receita: str | None = Field(default=None, alias="codReceita")
    txt_descricao_receita: str | None = Field(default=None, alias="txtDescricaoReceita")


class RegistroFuncaoSof(_RegistroSof):
    """Item de ``funcoes``."""

    cod_funcao: str | None = Field(default=None, alias="codFuncao")
    txt_descricao_funcao: str | None = Field(default=None, alias="txtDescricaoFuncao")


class RegistroElementoSof(_RegistroSof):
    """Item de ``elementos``."""

    cod_elemento: str | None = Field(default=None, alias="codElemento")
    txt_descricao_elemento: str | None = Field(default=None, alias="txtDescricaoElemento")


class RegistroGrupoSof(_RegistroSof):
    """Item de ``grupos``."""

    cod_grupo: str | None = Field(default=None, alias="codGrupo")
    txt_descricao_grupo: str | None = Field(default=None, alias="txtDescricaoGrupo")


class RegistroCategoriaSof(_RegistroSof):
    """Item de ``categorias``."""

    cod_categoria: str | None = Field(default=None, alias="codCategoria")
    txt_descricao_categoria: str | None = Field(default=None, alias="txtDescricaoCategoria")


class RegistroCredorContratoSof(_RegistroSof):
    """Item de ``credoresDeContrato``."""

    num_cpf_cnpj: str | None = Field(default=None, alias="numCpfCnpj")
    txt_razao_social: str | None = Field(default=None, alias="txtRazaoSocial")
    txt_tipo_natureza: str | None = Field(default=None, alias="txtTipoNatureza")


class RegistroSubElementoSof(_RegistroSof):
    """Item de ``subElementos``."""

    sub_elemento: str | None = Field(default=None, alias="SubElemento")
    txt_descricao_sub_elemento: str | None = Field(default=None, alias="txtDescricaoSubElemento")


class RegistroProgramaSof(_RegistroSof):
    """Item de ``programas``."""

    cod_programa: str | None = Field(default=None, alias="codPrograma")
    txt_descricao_programa: str | None = Field(default=None, alias="txtDescricaoPrograma")


class RegistroFonteRecursoSof(_RegistroSof):
    """Item de ``fonteRecursos``."""

    cod_fonte_recurso: str | None = Field(default=None, alias="codFonteRecurso")
    txt_descricao_fonte_recurso: str | None = Field(default=None, alias="txtDescricaoFonteRecurso")


class RegistroProjetoAtividadeSof(_RegistroSof):
    """Item de ``projetosAtividades``."""

    cod_projeto_atividade: str | None = Field(default=None, alias="codProjetoAtividade")
    txt_descricao_projeto_atividade: str | None = Field(
        default=None, alias="txtDescricaoProjetoAtividade"
    )


class RegistroEmpresaSof(_RegistroSof):
    """Item de ``empresas``."""

    cod_empresa: str | None = Field(default=None, alias="codEmpresa")
    nom_empresa: str | None = Field(default=None, alias="nomEmpresa")


class RegistroSubFuncaoSof(_RegistroSof):
    """Item de ``subFuncoes``."""

    cod_sub_funcao: str | None = Field(default=None, alias="codSubFuncao")
    txt_descricao_sub_funcao: str | None = Field(default=None, alias="txtDescricaoSubFuncao")


class RegistroOrgaoSof(_RegistroSof):
    """Item de ``orgaos``."""

    cod_orgao: str | None = Field(default=None, alias="codOrgao")
    txt_descricao_orgao: str | None = Field(default=None, alias="txtDescricaoOrgao")


class RegistroItemDespesaSof(_RegistroSof):
    """Item de ``itensDespesa``."""

    cod_item_despesa: int | None = Field(default=None, alias="codItemDespesa")
    txt_descricao_item_despesa: str | None = Field(default=None, alias="txtDescricaoItemDespesa")


class RegistroUnidadeSof(_RegistroSof):
    """Item de ``unidades``."""

    cod_unidade: str | None = Field(default=None, alias="codUnidade")
    txt_descricao_unidade: str | None = Field(default=None, alias="txtDescricaoUnidade")


class RegistroMovimentoCartaoDespesaSof(_RegistroSof):
    """Item de ``movimentoCartoesDeDespesa``."""

    nm_portador: str | None = Field(default=None, alias="nmPortador")
    cnpj_estabelecimento: str | None = Field(default=None, alias="cnpjEstabelecimento")
    nm_unidade_faturamento: str | None = Field(default=None, alias="nmUnidadeFaturamento")
    dat_transacao: str | None = Field(default=None, alias="datTransacao")
    tp_transacao: str | None = Field(default=None, alias="tpTransacao")
    cod_convenio: str | None = Field(default=None, alias="codConvenio")
    nm_centro_custo: str | None = Field(default=None, alias="nmCentroCusto")
    nm_convenio: str | None = Field(default=None, alias="nmConvenio")
    nm_estabelecimento: str | None = Field(default=None, alias="nmEstabelecimento")
    vlr_transacao: str | None = Field(default=None, alias="vlrTransacao")
    nm_moeda: str | None = Field(default=None, alias="nmMoeda")


class RegistroCartaoDespesaSof(_RegistroSof):
    """Item de ``cartoesDeDespesas``."""

    nm_portador: str | None = Field(default=None, alias="nmPortador")
    cnpj_estabelecimento: str | None = Field(default=None, alias="cnpjEstabelecimento")
    nm_unidade_faturamento: str | None = Field(default=None, alias="nmUnidadeFaturamento")
    cod_convenio: str | None = Field(default=None, alias="codConvenio")
    nm_centro_custo: str | None = Field(default=None, alias="nmCentroCusto")
    cod_centro_custo: str | None = Field(default=None, alias="codCentroCusto")
    nm_convenio: str | None = Field(default=None, alias="nmConvenio")
    nm_estabelecimento: str | None = Field(default=None, alias="nmEstabelecimento")
    nm_orgao: str | None = Field(default=None, alias="nmOrgao")
    cod_orgao: str | None = Field(default=None, alias="codOrgao")


class RegistroCompromissoPagarSof(_RegistroSof):
    """Item de ``compromissosPagar``."""

    identificador_empenho: int | None = Field(default=None, alias="identificadorEmpenho")
    numero_empenho: int | None = Field(default=None, alias="numeroEmpenho")
    ano_empenho: int | None = Field(default=None, alias="anoEmpenho")
    processo_empenho: int | None = Field(default=None, alias="processoEmpenho")
    numero_documento: int | None = Field(default=None, alias="numeroDocumento")
    codigo_orgao: int | None = Field(default=None, alias="codigoOrgao")
    data_emissao: str | None = Field(default=None, alias="dataEmissao")
    data_vencimento: str | None = Field(default=None, alias="dataVencimento")
    cpf_cnpj_credor: int | None = Field(default=None, alias="cpfCnpjCredor")
    razao_social_credor: str | None = Field(default=None, alias="razaoSocialCredor")
    valor_documento: str | None = Field(default=None, alias="valorDocumento")
    valor_cancelado: str | None = Field(default=None, alias="valorCancelado")
    valor_pago: str | None = Field(default=None, alias="valorPago")
    tipo_documento: str | None = Field(default=None, alias="tipoDocumento")
    tipo_pagamento: str | None = Field(default=None, alias="tipoPagamento")
    nr_nlp: int | None = Field(default=None, alias="nrNLP")
    ano_nlp: int | None = Field(default=None, alias="anoNLP")
    codigo_empresa: int | None = Field(default=None, alias="codigoEmpresa")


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
        Endpoint.MOVIMENTO_CARTOES_DE_DESPESA: RegistroMovimentoCartaoDespesaSof,
        Endpoint.CARTOES_DE_DESPESAS: RegistroCartaoDespesaSof,
        Endpoint.COMPROMISSOS_PAGAR: RegistroCompromissoPagarSof,
    }
)
"""Modelo de item por endpoint cuja origem é a API-SOF."""
