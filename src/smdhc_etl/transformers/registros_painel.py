"""Modelos de entrada para os 4 JSONs do PAINEL."""

from pydantic import BaseModel


class RegistroDotacaoSOF(BaseModel):
    """Modelo de entrada para gestao_orcamentaria_dotacoes.json."""

    COD_IDT_DOTA: int
    COD_ORG_EMP: int
    TXT_ORG_EMP: str
    COD_UNID_ORCM_SOF: int
    TXT_UNID_ORCM: str
    COD_FCAO_GOVR: int
    TXT_FCAO_GOVR: str
    COD_SUB_FCAO_GOVR: int
    TXT_SUB_FCAO_GOVR: str
    COD_PGM_GOVR: int
    TXT_PGM_GOVR: str
    COD_PROJ_ATVD_SOF: int
    TXT_PROJ_ATVD: str
    COD_CTA_DESP: int
    TXT_CTA_DESP: str
    COD_FONT_REC: int | str
    TXT_FONT_REC: str
    COD_EX_FONT_REC: int
    COD_DSTN_REC: int
    COD_VINC_REC_PMSP: int
    COD_TIP_CRED_ORCM: int
    IND_ACTC_REDC: str
    IND_CNTR_COTA_PESL: str
    IND_COTA_PESL: str
    IND_DOTA_LQDD_PAGO: str
    DT_CRIA_DOTA: str
    VAL_DOTA_AUTR: int | str
    VAL_TOT_CRED_SPLM: int | str
    VAL_TOT_CRED_ESPC: int | str
    VAL_TOT_CRED_EXT: int | str
    VAL_TOT_REDC: int | str
    ORCADO_ATUAL: int | str
    VAL_TOT_CNGL: int | str
    VAL_TOT_BLOQ_DECR: int | str
    ORCADO_DISPONIVEL: int | str
    VAL_SLDO_RESV_DOTA: int | str
    SALDO_DOTACAO: int | str
    VAL_TOT_EPH: int | str
    VAL_TOT_CANC_EPH: int | str
    SALDO_EMPENHADO: int | str
    VAL_TOT_LQDC_EPH: int | str
    VAL_TOT_PGTO_DOTA: int | str
    IND_EMND_ORCM: str
    DOTACAO_FORMATADA: str
    IND_DVDA_PUBC: str
    IND_LANC_RCTA: str
    CRIADO_EM: str
    DOTACAO_FORMATADA_RESUMIDA: str
    DOTACAO_ORIGEM: str
    DOTACAO_RESUMIDA: str


class RegistroReservaSOF(BaseModel):
    """Modelo de entrada para gestao_orcamentaria_reservas.json."""

    COD_RESV_DOTA_SOF: int
    DT_EFET_RESV: str
    ANO_RESV: int
    DOTACAO_FORMATADA: str
    COD_NRO_PCSS_SOF: str
    HIST_RESV: str
    VL_RESV: int | str
    VL_TRANSF_RESV: int | str
    VL_CANC_RESV: int | str
    VL_EPH: int | str
    VL_SALDO_RESV: int | str
    COD_ORG_EMP: int
    COD_UNID_ORCM_SOF: int
    ORGDESC: str
    TXT_UNID_ORCM: str
    COD_ORG_EMP_EXEC: int
    COD_UNID_ORCM_SOF_EXEC: int
    TXT_ORG_EMP_EXECT: str
    TXT_UNID_ORCM_EXECT: str
    COD_CATG_ECMC: int
    COD_GRUP_DESP: int
    COD_MODL_APLC: int
    COD_ELEM_DESP: int
    COD_SUB_ELEM_CONTA_DESP: int
    COD_FCAO_GOVR: int
    TXT_FCAO_GOVR: str
    COD_SUB_FCAO_GOVR: int
    TXT_SUB_FCAO_GOVR: str
    COD_PGM_GOVR: int
    TXT_PGM_GOVR: str
    COD_PROJ_ATVD_SOF: int
    COD_CTA_DESP: int
    COD_FONT_REC: str
    CRIADO_EM: str
    FONTE_RELATORIO: str
    DOTACAO_FORMATADA_RESUMIDA: str
    DOTACAO_ORIGEM: str
    DOTACAO_RESUMIDA: str
    PROCESSO_SOF: int
    EIXO_TEMATICO: str


class RegistroEmpenhoSOF(BaseModel):
    """Modelo de entrada para gestao_orcamentaria_empenhos.json."""

    COD_IDT_EPH: int
    DT_EPH: str
    COD_EPH: int
    ANO_EPH: int
    COD_TIP_EPH_SOF: str
    COD_NRO_PCSS_SOF: str
    COD_TIP_DOC: str
    COD_IDT_MODL_LICI: int
    TXT_OBS_EPH: str
    VAL_TOT_EPH: int | str
    VAL_TOT_CANC_EPH: int | str
    VAL_TOT_LQDC_EPH: int | str
    VAL_TOT_PAGO_EPH: int | str
    VAL_TOT_A_LIQ_EPH: int | str
    VAL_TOT_A_PAG_EPH: int | str
    COD_IDT_CRDR_SOF: int
    NOM_RZAO_SOCI_SOF: str
    COD_NAT_CRDR: str
    COD_CPF_CNPJ_SOF: str
    COD_IDT_ITEM_DESP: int
    COD_ITEM_DESP_SOF: int
    TXT_ITEM_DESP: str
    COD_IDT_SUB_ELEM: int
    COD_SUB_ELEM_DESP: int
    TXT_SUB_ELEM: str
    COD_IDT_CTA_DESP: int
    IND_CTA_SINT_ANLT: str
    COD_CATG_ECMC: int
    COD_GRUP_DESP: int
    COD_MODL_APLC: int
    COD_ELEM_DESP: int
    COD_SUB_ELEM_CONTA_DESP: int
    COD_IDT_FCAO_GOVR: int
    COD_IDT_SUB_FCAO: int
    COD_IDT_PGM_GOVR: int
    COD_IDT_PROJ_ATVD: int
    COD_ORG_EMP_EXECT: int
    TXT_ORG_EMP_EXECT: str
    COD_UNID_ORCM_SOF_EXECT: int
    TXT_UNID_ORCM_EXECT: str
    TXT_DOTACAO_FMT: str
    COD_FCAO_GOVR: int
    TXT_FCAO_GOVR: str
    COD_PGM_GOVR: int
    TXT_PGM_GOVR: str
    COD_SUB_FCAO_GOVR: int
    TXT_SUB_FCAO_GOVR: str
    COD_PROJ_ATVD_SOF: int
    TXT_PROJ_ATVD: str
    VAL_TOT_A_PAG: int | str
    COD_IDT_EPH_SOF: int
    COD_IDT_RESV_DOTA: int
    COD_IDT_CRDR: int
    CRIADO_EM: str
    FONTE_RELATORIO: str
    DOTACAO_FORMATADA_RESUMIDA: str
    DOTACAO_ORIGEM: str
    DOTACAO_RESUMIDA: str
    PROCESSO_SOF: int
    EIXO_TEMATICO: str


class RegistroLiquidacaoSOF(BaseModel):
    """Modelo de entrada para gestao_orcamentaria_liquidacoes.json."""

    COD_IDT_LIQ: int
    DT_LIQ: str
    COD_EPH: int
    ANO_EPH: int
    COD_LIQ: int
    COD_TIP_LIQ: str
    COD_NRO_PCSS_SOF: str
    VAL_TOT_LIQ: int | str
    COD_IDT_CRDR_SOF: int
    NOM_RZAO_SOCI_SOF: str
    COD_CPF_CNPJ_SOF: str
    COD_IDT_ITEM_DESP: int
    COD_ITEM_DESP_SOF: int
    TXT_ITEM_DESP: str
    COD_IDT_SUB_ELEM: int
    COD_SUB_ELEM_DESP: int
    TXT_SUB_ELEM: str
    COD_IDT_CTA_DESP: int
    IND_CTA_SINT_ANLT: str
    COD_CATG_ECMC: int
    COD_GRUP_DESP: int
    COD_MODL_APLC: int
    COD_ELEM_DESP: int
    COD_SUB_ELEM_CONTA_DESP: int
    COD_IDT_FCAO_GOVR: int
    COD_IDT_SUB_FCAO: int
    COD_IDT_PGM_GOVR: int
    COD_IDT_PROJ_ATVD: int
    COD_ORG_EMP_EXECT: int
    TXT_ORG_EMP_EXECT: str
    COD_UNID_ORCM_SOF_EXECT: int
    TXT_UNID_ORCM_EXECT: str
    TXT_DOTACAO_FMT: str
    COD_FCAO_GOVR: int
    TXT_FCAO_GOVR: str
    COD_PGM_GOVR: int
    TXT_PGM_GOVR: str
    COD_SUB_FCAO_GOVR: int
    TXT_SUB_FCAO_GOVR: str
    COD_PROJ_ATVD_SOF: int
    TXT_PROJ_ATVD: str
    COD_IDT_EPH_SOF: int
    CRIADO_EM: str
    FONTE_RELATORIO: str
    DOTACAO_FORMATADA_RESUMIDA: str
    DOTACAO_ORIGEM: str
    DOTACAO_RESUMIDA: str
    PROCESSO_SOF: int
    EIXO_TEMATICO: str
