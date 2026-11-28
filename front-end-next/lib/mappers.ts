import type {
  CartaoKpi,
  NoNaturezaDespesa,
  NoProjetoAtividade,
  ProjetoAtividadeDashboard,
  RespostaKpisDashboard,
} from '@/lib/api'
import type { components } from '@/lib/api-types'
import { formatBRL, formatPercent, paraNumero } from '@/lib/decimal'

/* Temática dos PAs: classificação provisória ------------------------------- */
/* Não existe temática no banco. A temática sai do nome do PA (pautaPorNome) e, em três
   PAs que mudam de tema conforme o fundo, do órgão (pautaDe). */

function pautaPorNome(paNome?: string): string {
  const t = (paNome || "").toLowerCase();
  if (!t) return "";
  const tem = (...termos: string[]) => termos.some((x) => t.includes(x));

  if (tem("conselho tutelar", "conselhos tutelares", "conselheiros tutelares")) return "Conselhos Tutelares";
  if (tem("educação em direitos humanos", "educacao em direitos humanos")) return "Educação em Direitos Humanos";
  if (tem("ouvidoria", "observatório", "observatorio")) return "Ouvidoria e Observatório";
  if (tem("povos indígenas", "povos indigenas", "indígena", "indigena")) return "Povos Indígenas";
  if (tem("igualdade racial", "antirracista", "antirracismo", "racial", "gordofobia")) return "Igualdade Racial";
  if (tem("lgbt")) return "LGBTI";
  if (tem("juventude", "jovens", "jovem")) return "Juventude";
  if (tem("situação de rua", "população de rua", "pop rua", "chapelaria")) return "População em Situação de Rua";
  if (tem("segurança alimentar", "cozinha", "banco de alimentos", "cresan", "horta")) return "Segurança Alimentar e Nutricional";
  if (tem("imigrante", "migrante", "refugiad", "trabalho decente")) return "Direitos Humanos e Cidadania";
  if (tem("idosa", "idoso", "terceira idade", "3ª idade", "jomi", "velhice")) return "Pessoa Idosa";
  if (tem("criança", "crianca", "adolescente", "menores", "gestante", "socioeducativ")) return "Criança e Adolescente";
  if (tem("mulher", "mulheres", "feminic", "casa da mulher")) return "Mulheres";
  if (tem("memória", "verdade", "desaparecid", "egresso", "álcool", "drogas", "economia solidária", "direitos humanos")) return "Direitos Humanos e Cidadania";
  if (tem("administração", "estágio", "ciee", "tecnologia", "capacitação", "suporte", "prédios administrativos")) return "Gestão e Suporte Administrativo";
  return "";
}

/* A regra antiga citava as siglas FMID, FAASP e FUMCAD. As views não têm sigla_orgao, então
   vale o cod_orgao de cada fundo. */
const ORGAO_FMID = '08' // Fundo Municipal do Idoso
const ORGAO_FAASP = '78' // Fundo de Abastecimento Alimentar de São Paulo
const ORGAO_FUMCAD = '90' // Fundo Municipal dos Direitos da Criança e do Adolescente

type PaParaTema = Pick<ProjetoAtividadeDashboard, 'cod_projeto_atividade' | 'desc_projeto_atividade'>

function pautaDe(pa: PaParaTema, codOrgao: string | null): string {
  if (pa.cod_projeto_atividade === "2803") return codOrgao === ORGAO_FMID ? "Pessoa Idosa" : "Criança e Adolescente";
  if (pa.cod_projeto_atividade === "3002") return codOrgao === ORGAO_FAASP ? "Segurança Alimentar e Nutricional" : "Gestão e Suporte Administrativo";
  if (pa.cod_projeto_atividade === "1220") return codOrgao === ORGAO_FUMCAD ? "Criança e Adolescente" : "Gestão e Suporte Administrativo";
  return pautaPorNome(pa.desc_projeto_atividade ?? undefined) || "Outras";
}

/**
 * Temáticas de um PA nos órgãos considerados: os da seleção ou, sem seleção, todos em que o PA
 * tem dotação. Um PA presente em dois fundos pode ter duas temáticas. Sem órgão em comum com a
 * seleção, o PA fica sem temática (e fora das opções).
 */
export function temasDoProjeto(pa: ProjetoAtividadeDashboard, orgaosSelecionados: readonly string[]): string[] {
  const orgaos = orgaosSelecionados.length
    ? pa.cod_orgaos.filter((orgao) => orgaosSelecionados.includes(orgao))
    : pa.cod_orgaos
  if (orgaos.length === 0) return orgaosSelecionados.length ? [] : [pautaDe(pa, null)]
  return Array.from(new Set(orgaos.map((orgao) => pautaDe(pa, orgao)))).sort((a, b) => a.localeCompare(b, 'pt-BR'))
}

/* Árvore de dotações -------------------------------------------------------- */

export type StatusExecucao = 'danger' | 'warn' | 'ok' | 'neutro'

/** Linha da tabela de dotações: um PA (com as naturezas em `filhos`) ou uma natureza. */
export type LinhaDotacao = {
  chave: string
  descricao: string
  codigo: string
  temas: string[]
  orcado: string
  empenhado: string
  liquidado: string
  pago: string
  saldo: string
  /** % de execução (empenhado / orçado atualizado), ou null quando o orçado é zero. */
  pct: number | null
  status: StatusExecucao
  filhos: LinhaDotacao[]
}

/** Acima de 90% é crítico, acima de 70% é atenção; sem percentual, neutro. */
export function statusDaExecucao(pct: number | null): StatusExecucao {
  if (pct === null) return 'neutro'
  if (pct > 90) return 'danger'
  if (pct > 70) return 'warn'
  return 'ok'
}

function linhaDoNo(
  no: NoProjetoAtividade | NoNaturezaDespesa,
  chave: string,
  descricao: string,
  codigo: string,
  temas: string[],
  filhos: LinhaDotacao[],
): LinhaDotacao {
  const pct = paraNumero(no.percentual_execucao)
  return {
    chave,
    descricao,
    codigo,
    temas,
    orcado: formatBRL(no.orcado_atualizado),
    empenhado: formatBRL(no.empenhado),
    liquidado: formatBRL(no.liquidado),
    pago: formatBRL(no.pago),
    saldo: formatBRL(no.saldo),
    pct,
    status: statusDaExecucao(pct),
    filhos,
  }
}

/** Converte a árvore da API em linhas de exibição. Só formata: os valores vêm somados da API. */
export function mapearArvore(projetos: NoProjetoAtividade[], temasPorPa: ReadonlyMap<string, string[]>): LinhaDotacao[] {
  return projetos.map((pa) => {
    const codigoPa = pa.cod_projeto_atividade ?? '—'
    const filhos = pa.naturezas.map((natureza) =>
      linhaDoNo(
        natureza,
        `${codigoPa}:${natureza.cod_cta_desp_sof ?? '—'}`,
        natureza.desc_natureza ?? 'Natureza não informada',
        natureza.cod_cta_desp_sof ?? '—',
        [],
        [],
      ),
    )
    return linhaDoNo(
      pa,
      codigoPa,
      pa.desc_projeto_atividade ?? 'Projeto/atividade não informado',
      codigoPa,
      temasPorPa.get(codigoPa) ?? [],
      filhos,
    )
  })
}

/* Cartões ------------------------------------------------------------------- */

export const TEXTO_INDISPONIVEL_ANOS_ANTERIORES = 'Indisponível para anos anteriores'

export type CartaoVisual = {
  chave: CartaoKpi['chave']
  titulo: string
  disponivel: boolean
  total: string
  /** Por que o total não existe (vem da API), para o title do cartão. */
  motivo: string | null
  quebra: { atividades: string; folha: string; emendas: string } | null
  extras: { rotulo: string; valor: string }[]
  destaque: boolean
}

/** Percentual só para exibição: parte / base x 100, ou "—" sem base. */
function proporcao(parte: string | null | undefined, base: string | null | undefined): string {
  return formatPercent(percentual(parte, base))
}

/** Os oito cartões, na ordem da API, com os valores formatados e as proporções de apoio. */
export function mapearCartoes(resposta: RespostaKpisDashboard): CartaoVisual[] {
  const total = (chave: CartaoKpi['chave']) => resposta.cartoes.find((cartao) => cartao.chave === chave)?.total ?? null
  const inicial = total('orcamento_inicial')
  const atualizado = total('atualizado')
  const empenhado = total('empenhado')

  const extrasDe = (cartao: CartaoKpi): { rotulo: string; valor: string }[] => {
    switch (cartao.chave) {
      case 'orcamento_inicial':
        return [{ rotulo: 'Proporção base', valor: proporcao(cartao.total, inicial) }]
      case 'congelado':
        return [{ rotulo: 'Proporção vs Atualizado', valor: proporcao(cartao.total, atualizado) }]
      case 'disponivel':
      case 'atualizado':
        return [{ rotulo: 'Proporção em relação ao Inicial', valor: proporcao(cartao.total, inicial) }]
      case 'empenhado':
        return [{ rotulo: 'Executado vs Atualizado', valor: proporcao(cartao.total, atualizado) }]
      case 'liquidado':
        return [{ rotulo: 'Proporção vs Empenhado', valor: proporcao(cartao.total, empenhado) }]
      case 'pago':
        return [{ rotulo: 'Proporção vs Atualizado', valor: proporcao(cartao.total, atualizado) }]
      case 'saldo':
        return [
          { rotulo: 'vs Inicial', valor: proporcao(cartao.total, inicial) },
          { rotulo: 'vs Atualizado', valor: proporcao(cartao.total, atualizado) },
        ]
    }
  }

  return resposta.cartoes.map((cartao) => {
    const disponivel = cartao.total !== null
    return {
      chave: cartao.chave,
      titulo: cartao.titulo,
      disponivel,
      total: disponivel ? formatBRL(cartao.total) : TEXTO_INDISPONIVEL_ANOS_ANTERIORES,
      motivo: cartao.motivo_indisponivel,
      quebra: cartao.quebra
        ? {
            atividades: formatBRL(cartao.quebra.atividades),
            folha: formatBRL(cartao.quebra.folha),
            emendas: formatBRL(cartao.quebra.emendas),
          }
        : null,
      extras: disponivel ? extrasDe(cartao) : [],
      destaque: cartao.chave === 'orcamento_inicial',
    }
  })
}

/* Fornecedores: apresentação ------------------------------------------------ */
/* Funções puras sobre o que a API devolve. Nenhuma soma dinheiro: totais, resumo e valores por
   órgão chegam somados da API. Aqui só há formatação, proporção para gráficos e ordenação. */

type Schemas = components['schemas']

export type SituacaoVigencia = Schemas['SituacaoVigencia']

/** "00000000019100" ou "00.000.000/0191-00" viram "00.000.000/0191-00". Sem 14 dígitos (nulo, CPF, texto), "—". */
export function formatarCnpj(cnpj: string | null | undefined): string {
  const digitos = (cnpj ?? '').replace(/\D/g, '')
  if (digitos.length !== 14) return '—'
  return `${digitos.slice(0, 2)}.${digitos.slice(2, 5)}.${digitos.slice(5, 8)}/${digitos.slice(8, 12)}-${digitos.slice(12)}`
}

/** Cor do selo de urgência. `neutro` vale para contrato encerrado ou sem data. */
export type FaixaUrgencia = 'vermelho' | 'ambar' | 'verde' | 'neutro'

export type UrgenciaContrato = { texto: string; faixa: FaixaUrgencia }

/** Até 30 dias faltando é vermelho, até 60 é âmbar e acima de 60 é verde. */
const LIMITE_DIAS_VERMELHO = 30
const LIMITE_DIAS_AMBAR = 60

const textoDias = (dias: number): string => (dias === 1 ? '1 dia' : `${dias} dias`)

/**
 * Texto e cor do selo de urgência da vigência de um contrato, a partir de `dias_restantes` e
 * `situacao_vigencia` da API. "Vence hoje" (0 dia) usa o vermelho, a faixa mais urgente.
 */
export function urgenciaContrato(
  diasRestantes: number | null | undefined,
  situacaoVigencia: SituacaoVigencia,
): UrgenciaContrato {
  const dias = diasRestantes != null && Number.isInteger(diasRestantes) ? diasRestantes : null

  if (situacaoVigencia === 'sem_data' || (situacaoVigencia === 'vigente' && dias === null)) {
    return { texto: 'Sem data de vigência', faixa: 'neutro' }
  }
  if (dias !== null && dias < 0) return { texto: `Encerrado há ${textoDias(Math.abs(dias))}`, faixa: 'neutro' }
  if (situacaoVigencia === 'encerrado' || dias === null) return { texto: 'Encerrado', faixa: 'neutro' }
  if (dias === 0) return { texto: 'Vence hoje', faixa: 'vermelho' }

  const texto = dias === 1 ? 'Falta 1 dia' : `Faltam ${dias} dias`
  if (dias <= LIMITE_DIAS_VERMELHO) return { texto, faixa: 'vermelho' }
  if (dias <= LIMITE_DIAS_AMBAR) return { texto, faixa: 'ambar' }
  return { texto, faixa: 'verde' }
}

const ROTULOS_SITUACAO_VIGENCIA: Record<SituacaoVigencia, string> = {
  vigente: 'Vigente',
  encerrado: 'Encerrado',
  sem_data: 'Sem data',
}

export function rotuloSituacaoVigencia(situacao: SituacaoVigencia): string {
  return ROTULOS_SITUACAO_VIGENCIA[situacao] ?? situacao
}

export type ChaveOrdemContrato = 'valor' | 'dias'
export type DirecaoOrdem = 'asc' | 'desc'

/**
 * Cópia ordenada dos contratos por `valor_atual` ou por `dias_restantes`. Contrato sem valor
 * numérico (ou sem `dias_restantes`) fica por último nas duas direções. Empates mantêm a ordem
 * recebida.
 */
export function ordenarContratos<T extends Pick<Schemas['ContratoFornecedor'], 'valor_atual' | 'dias_restantes'>>(
  contratos: readonly T[],
  chave: ChaveOrdemContrato,
  direcao: DirecaoOrdem = 'desc',
): T[] {
  const sentido = direcao === 'asc' ? 1 : -1
  const chaveDe = (contrato: T): number | null => {
    if (chave === 'valor') return paraNumero(contrato.valor_atual)
    const dias = contrato.dias_restantes
    return dias != null && Number.isFinite(dias) ? dias : null
  }
  return [...contratos].sort((a, b) => {
    const va = chaveDe(a)
    const vb = chaveDe(b)
    if (va === null || vb === null) return va === vb ? 0 : va === null ? 1 : -1
    return (va - vb) * sentido
  })
}

/** `parte / base x 100`, ou `null` quando um dos dois não é numérico ou a base é zero. Nunca `NaN`. */
export function percentual(parte: string | null | undefined, base: string | null | undefined): number | null {
  const numerador = paraNumero(parte)
  const denominador = paraNumero(base)
  if (numerador === null || denominador === null || denominador === 0) return null
  const resultado = (numerador / denominador) * 100
  return Number.isFinite(resultado) ? resultado : null
}

/** Segmentos da barra empenhado, liquidado e pago do cartão, em % do empenhado (0 a 100). */
export type ProporcaoBarra = {
  /** Segmento verde e rótulo "Pago". */
  pago: number
  /** Rótulo "Liq": liquidado contando o que já foi pago. Nunca fica abaixo de `pago`. */
  liquidado: number
  /** Segmento azul: liquidado e ainda não pago. */
  liquidadoAPagar: number
  /** Segmento cinza: empenhado ainda não liquidado. */
  aLiquidar: number
}

/**
 * Proporção da barra de um cartão de fornecedor. `pago + liquidadoAPagar + aLiquidar` é 100.
 * Devolve `null` (a tela mostra a barra vazia ou "—") quando `empenhado` é zero, negativo ou
 * qualquer um dos três valores não é numérico.
 */
export function proporcaoBarra(
  empenhado: string | null | undefined,
  liquidado: string | null | undefined,
  pago: string | null | undefined,
): ProporcaoBarra | null {
  const base = paraNumero(empenhado)
  const pagoBruto = percentual(pago, empenhado)
  const liquidadoBruto = percentual(liquidado, empenhado)
  if (base === null || base <= 0 || pagoBruto === null || liquidadoBruto === null) return null

  const limitar = (pct: number) => Math.min(100, Math.max(0, pct))
  const pagoPct = limitar(pagoBruto)
  const liquidadoPct = Math.max(pagoPct, limitar(liquidadoBruto))
  return {
    pago: pagoPct,
    liquidado: liquidadoPct,
    liquidadoAPagar: liquidadoPct - pagoPct,
    aLiquidar: 100 - liquidadoPct,
  }
}

export type RecorteFornecedores = {
  /** Ano filtrado; `null` consulta todos os anos. */
  ano: number | null | undefined
  /** Tags selecionadas. Vazio, ou todas selecionadas (a tela repassa `[]`), é "Todos os tipos". */
  tags: readonly Pick<Schemas['TagElemento'], 'cod_elemento' | 'desc_elemento'>[]
  /** Texto da busca em uso; vazio é omitido. */
  busca?: string | null
}

/** Linha de descrição do recorte aplicado: `Ano 2026 · Todos os tipos · busca “texto”`. */
export function descreverRecorte({ ano, tags, busca }: RecorteFornecedores): string {
  const partes = [
    ano == null ? 'Todos os anos' : `Ano ${ano}`,
    tags.length === 0
      ? 'Todos os tipos'
      : tags.map((tag) => tag.desc_elemento.trim() || tag.cod_elemento).join(', '),
  ]
  const termo = (busca ?? '').trim().replace(/\s+/g, ' ')
  if (termo) partes.push(`busca “${termo}”`)
  return partes.join(' · ')
}


export function buildEmendas(linhas: any[]) {
  const pas = new Map<string, any>();

  for (const l of linhas) {
    if (!/^9\d{3}$/.test(l.pa)) continue;
    if (!pas.has(l.pa)) {
      pas.set(l.pa, {
        sk_emenda: parseInt(l.pa, 10),
        sk_parlamentar: 0,
        cod_emenda: l.pa,
        desc_dotacao: l.paNome || 'Emenda Parlamentar',
        vl_autorizado: 0,
        vl_empenhado: 0,
        vl_pago: 0,
        sk_dotacao: 0,
        nom_parlamentar: l.vincPmsp ? l.vincPmsp.replace(/Emenda(s)? Parlamentar(es)? -/i, '').trim() : 'Não identificado',
        sigla_partido: null,
        cod_dotacao: l.rubrica || '',
        sigla_orgao: l.orgaoNome || l.orgao || '',
        coordenacao: l.orgao || ''
      });
    }
    const p = pas.get(l.pa);
    p.vl_autorizado += l.atualizado || 0;
    p.vl_empenhado += l.empenhado || 0;
    p.vl_pago += l.pago || 0;
  }

  return Array.from(pas.values());
}
