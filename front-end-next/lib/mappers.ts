import type {
  CartaoKpi,
  NoNaturezaDespesa,
  NoProjetoAtividade,
  ProjetoAtividadeDashboard,
  RespostaKpisDashboard,
} from '@/lib/api'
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
  const numerador = paraNumero(parte)
  const denominador = paraNumero(base)
  if (numerador === null || denominador === null || denominador === 0) return '—'
  return formatPercent((numerador / denominador) * 100)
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

const brl = (v: number) => new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v)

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
// Import removed

export function buildProcessos(empenhosRows: any[]) {
  const processos = new Map<string, any>();
  for (const e of (empenhosRows || [])) {
    if (!e.processo || e.processo.trim() === '') continue;
    if (!processos.has(e.processo)) {
      processos.set(e.processo, {
        numero: e.processo,
        orgao: e.orgao || 'SMDHC',
        unidade: e.coordenacao || '',
        fornecedor: e.fornecedor || '',
        objeto: e.objeto || '',
        politica: e.politica || ''
      });
    }
  }
  return Array.from(processos.values());
}

export function buildFornecedores(empenhosRows: any[]) {
  const f = new Map<string, any>();
  for (const e of (empenhosRows || [])) {
    if (!e.fornecedor || e.fornecedor === 'Sem Fornecedor' || e.fornecedor === 'N/A') continue;
    if (!f.has(e.fornecedor)) {
      f.set(e.fornecedor, {
        nome: e.fornecedor,
        cnpj: '', // Not in empenhos JSON unfortunately, maybe in contratos, but leave empty
        orgaos: new Set<string>([e.orgao]),
        empenhos: 0,
        objeto: e.objeto || '',
        tematica: e.politica || '',
        pa: e.acao || '',
        empenhado: 0,
        liquidado: 0,
        pago: 0
      });
    }
    const curr = f.get(e.fornecedor);
    curr.empenhos += 1;
    curr.empenhado += e.empenhado || 0;
    curr.liquidado += e.liquidado || 0;
    curr.pago += e.pago || 0;
    curr.orgaos.add(e.orgao);
  }

  return Array.from(f.values()).map(x => ({
    nome: x.nome,
    cnpj: x.cnpj || 'Não identificado',
    orgao: Array.from(x.orgaos).join(' / ') || 'SMDHC',
    empenhos: x.empenhos,
    objeto: x.objeto,
    tematica: x.tematica,
    pa: x.pa,
    empenhado: brl(x.empenhado),
    liquidado: brl(x.liquidado),
    pago: brl(x.pago)
  })).sort((a, b) => parseFloat(b.empenhado.replace(/[^\d]/g, '')) - parseFloat(a.empenhado.replace(/[^\d]/g, '')));
}
