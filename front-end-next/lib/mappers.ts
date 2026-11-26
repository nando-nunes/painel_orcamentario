// Import removed
import type { Dotacao } from '../data/mock'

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

function pautaDe(l: any): string {
  if (l.pa === "2803") return l.orgao === "FMID" ? "Pessoa Idosa" : "Criança e Adolescente";
  if (l.pa === "3002") return l.orgao === "FAASP" ? "Segurança Alimentar e Nutricional" : "Gestão e Suporte Administrativo";
  if (l.pa === "1220") return l.orgao === "FUMCAD" ? "Criança e Adolescente" : "Gestão e Suporte Administrativo";
  return pautaPorNome(l.paNome) || "Outras";
}

const brl = (v: number) => new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v)

export function buildDotacoesTree(linhas: any[]): Dotacao[] {
  const pas = new Map<string, any>();

  for (const l of linhas) {
    if (!pas.has(l.pa)) {
      pas.set(l.pa, {
        descricao: l.paNome || 'Projeto/Atividade',
        tema: pautaDe(l).toLowerCase().replace(/ /g, '-'),
        temaLabel: pautaDe(l),
        codigo: l.pa,
        orcado: 0,
        empenhado: 0,
        saldo: 0,
        children: new Map<string, any>()
      });
    }
    const p = pas.get(l.pa);
    p.orcado += l.atualizado || 0;
    p.empenhado += l.empenhado || 0;
    p.saldo += (l.atualizado || 0) - (l.empenhado || 0);

    if (!p.children.has(l.rubrica)) {
      p.children.set(l.rubrica, {
        descricao: l.rubricaNome || 'Rubrica',
        codigo: l.rubrica,
        orcado: 0,
        empenhado: 0,
        saldo: 0
      });
    }
    const r = p.children.get(l.rubrica);
    r.orcado += l.atualizado || 0;
    r.empenhado += l.empenhado || 0;
    r.saldo += (l.atualizado || 0) - (l.empenhado || 0);
  }

  const formatNode = (n: any): Dotacao => {
    const pct = n.orcado ? Math.round((n.empenhado / n.orcado) * 100) : 0;
    return {
      descricao: n.descricao,
      tema: n.tema,
      temaLabel: n.temaLabel,
      codigo: n.codigo,
      orcado: brl(n.orcado),
      empenhado: brl(n.empenhado),
      saldo: brl(n.saldo),
      pct,
      status: pct > 90 ? 'danger' : pct > 70 ? 'warn' : 'ok',
      children: n.children ? (Array.from(n.children.values()).map(formatNode) as Dotacao['children']) : undefined
    };
  };

  return Array.from(pas.values()).map(formatNode);
}

export function buildKpis(linhas: any[]) {
  let inicial = 0, atualizado = 0, liquidado = 0, pago = 0, empenhado = 0, congelado = 0;
  for (const l of linhas) {
    inicial += l.inicial || 0;
    atualizado += l.atualizado || 0;
    liquidado += l.liquidado || 0;
    pago += l.pago || 0;
    empenhado += l.empenhado || 0;
    congelado += l.congelado || 0;
  }
  const saldo = atualizado - empenhado;
  return [
    { label: 'Orçamento Inicial', value: brl(inicial) },
    { label: 'Orçamento Atualizado', value: brl(atualizado) },
    { label: 'Pago', value: brl(pago) },
    { label: 'Liquidado', value: brl(liquidado) },
    { label: 'Saldo de Dotação', value: brl(saldo) },
    { label: 'Empenhado', value: brl(empenhado) },
    { label: 'Congelado / Descongelado', value: brl(congelado) },
  ]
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
