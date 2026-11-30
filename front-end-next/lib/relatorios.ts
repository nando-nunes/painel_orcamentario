// Modelo do Relatorio_Spec: tipos, constantes e operações puras.
//
// Este módulo não importa React, localStorage nem o codec da URL. Só usa `import type`
// e nenhum `enum`, para o Node carregá-lo (via transpilação) nos scripts de verificação.

export const CATALOGO_BLOCOS = [
  'resumo_executivo',
  'texto_analise',
  'execucao_orcamentaria',
  'composicao_grupo',
  'execucao_orgao',
  'mapa_pas',
  'ranking_fornecedores',
  'elementos_despesa',
  'evolucao_anual',
] as const

export type TipoBloco = (typeof CATALOGO_BLOCOS)[number]

export type Metrica =
  | 'orcamento_inicial'
  | 'congelado'
  | 'disponivel'
  | 'atualizado'
  | 'empenhado'
  | 'liquidado'
  | 'pago'
  | 'saldo'

export type Bloco =
  | { tipo: 'resumo_executivo' }
  | { tipo: 'texto_analise'; titulo: string; texto: string }
  | { tipo: 'execucao_orcamentaria'; visual: 'barras' | 'funil' }
  | { tipo: 'composicao_grupo'; metrica: Metrica }
  | { tipo: 'execucao_orgao' }
  | { tipo: 'mapa_pas' }
  | {
      tipo: 'ranking_fornecedores'
      metrica: 'empenhado' | 'liquidado' | 'pago'
      limite: 10 | 20
    }
  | { tipo: 'elementos_despesa' }
  | { tipo: 'evolucao_anual' }

export type RecorteGlobal = {
  ano: number
  mes: number | null
  orgaos: readonly string[]
}

export type RelatorioSpec = {
  v: 1
  titulo: string
  subtitulo: string
  recorte: RecorteGlobal
  blocos: readonly Bloco[]
}

export const LIMITES = {
  MAX_BLOCOS: 12,
  MAX_URL: 4000,
  MAX_TITULO: 120,
  MAX_SUBTITULO: 200,
  MAX_TEXTO_BLOCO: 2000,
  MAX_ORGAOS: 20,
  MAX_COD_ORGAO: 20,
  MAX_JSON_BYTES: 32768,
} as const

/** Relatório de partida (Requirement 2.5). `ano` vem do ano mais recente de /v1/dashboard/filtros. */
export function relatorioInicial(ano: number): RelatorioSpec {
  return {
    v: 1,
    titulo: 'Novo relatório',
    subtitulo: '',
    recorte: { ano, mes: null, orgaos: [] },
    blocos: [],
  }
}

/** Bloco com os valores iniciais do Requirement 3.12. */
export function blocoInicial(tipo: TipoBloco): Bloco {
  switch (tipo) {
    case 'resumo_executivo':
      return { tipo }
    case 'texto_analise':
      return {
        tipo,
        titulo: 'Análise',
        texto: 'Escreva aqui o contexto da análise.',
      }
    case 'execucao_orcamentaria':
      return { tipo, visual: 'barras' }
    case 'composicao_grupo':
      return { tipo, metrica: 'empenhado' }
    case 'execucao_orgao':
      return { tipo }
    case 'mapa_pas':
      return { tipo }
    case 'ranking_fornecedores':
      return { tipo, metrica: 'empenhado', limite: 10 }
    case 'elementos_despesa':
      return { tipo }
    case 'evolucao_anual':
      return { tipo }
  }
}

// ---------------------------------------------------------------------------
// Operações sobre a lista de blocos. Nunca alteram a lista recebida: devolvem
// sempre uma nova lista. Com o máximo de blocos atingido (adicionar/duplicar)
// ou com índice inválido, a nova lista é uma cópia sem mudanças.
// ---------------------------------------------------------------------------

function indiceValido(blocos: readonly Bloco[], indice: number): boolean {
  return Number.isInteger(indice) && indice >= 0 && indice < blocos.length
}

/** Acrescenta um bloco inicial do tipo escolhido ao fim da lista (Requirement 4.1). */
export function adicionarBloco(
  blocos: readonly Bloco[],
  tipo: TipoBloco,
): readonly Bloco[] {
  if (blocos.length >= LIMITES.MAX_BLOCOS) return [...blocos]
  return [...blocos, blocoInicial(tipo)]
}

/** Insere uma cópia do bloco logo depois dele (Requirement 4.4). */
export function duplicarBloco(
  blocos: readonly Bloco[],
  indice: number,
): readonly Bloco[] {
  if (blocos.length >= LIMITES.MAX_BLOCOS || !indiceValido(blocos, indice)) {
    return [...blocos]
  }
  const copia: Bloco = { ...blocos[indice] }
  return [...blocos.slice(0, indice + 1), copia, ...blocos.slice(indice + 1)]
}

/** Exclui o bloco do índice (Requirement 4.5). */
export function removerBloco(
  blocos: readonly Bloco[],
  indice: number,
): readonly Bloco[] {
  if (!indiceValido(blocos, indice)) return [...blocos]
  return [...blocos.slice(0, indice), ...blocos.slice(indice + 1)]
}

/** Troca o bloco com o vizinho: `direcao` -1 sobe, 1 desce (Requirement 4.3). */
export function moverBloco(
  blocos: readonly Bloco[],
  indice: number,
  direcao: -1 | 1,
): readonly Bloco[] {
  const destino = indice + direcao
  if (!indiceValido(blocos, indice) || !indiceValido(blocos, destino)) {
    return [...blocos]
  }
  const nova = [...blocos]
  nova[indice] = blocos[destino]
  nova[destino] = blocos[indice]
  return nova
}

// ---------------------------------------------------------------------------
// Limites de tamanho e contagem (Requirement 9.9, 9.10, 9.11).
// ---------------------------------------------------------------------------

export type ResultadoLimites = { ok: true } | { ok: false; motivo: string }

const formatoInteiro = (n: number): string =>
  String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.')

/**
 * Confere só os limites de contagem e de tamanho. Não valida formato nem valores
 * permitidos (isso é da Validacao_Estrita). `urlCompleta` é o Link_Compartilhavel
 * já montado, quando existe. Devolve o primeiro limite excedido, com o campo identificado.
 */
export function validarLimites(
  spec: RelatorioSpec,
  urlCompleta?: string,
): ResultadoLimites {
  if (spec.blocos.length > LIMITES.MAX_BLOCOS) {
    return {
      ok: false,
      motivo: `O relatório tem ${spec.blocos.length} blocos; o máximo é ${LIMITES.MAX_BLOCOS} blocos.`,
    }
  }
  if (spec.titulo.length > LIMITES.MAX_TITULO) {
    return {
      ok: false,
      motivo: `O título do relatório tem ${spec.titulo.length} caracteres; o máximo é ${LIMITES.MAX_TITULO}.`,
    }
  }
  if (spec.subtitulo.length > LIMITES.MAX_SUBTITULO) {
    return {
      ok: false,
      motivo: `O subtítulo do relatório tem ${spec.subtitulo.length} caracteres; o máximo é ${LIMITES.MAX_SUBTITULO}.`,
    }
  }
  if (spec.recorte.orgaos.length > LIMITES.MAX_ORGAOS) {
    return {
      ok: false,
      motivo: `O relatório tem ${spec.recorte.orgaos.length} órgãos selecionados; o máximo é ${LIMITES.MAX_ORGAOS}.`,
    }
  }
  for (let i = 0; i < spec.blocos.length; i++) {
    const bloco = spec.blocos[i]
    if (bloco.tipo !== 'texto_analise') continue
    const posicao = i + 1
    if (bloco.titulo.length > LIMITES.MAX_TITULO) {
      return {
        ok: false,
        motivo: `O título do bloco ${posicao} tem ${bloco.titulo.length} caracteres; o máximo é ${LIMITES.MAX_TITULO}.`,
      }
    }
    if (bloco.texto.length > LIMITES.MAX_TEXTO_BLOCO) {
      return {
        ok: false,
        motivo: `O texto do bloco ${posicao} tem ${formatoInteiro(bloco.texto.length)} caracteres; o máximo é ${formatoInteiro(LIMITES.MAX_TEXTO_BLOCO)}.`,
      }
    }
  }
  if (urlCompleta !== undefined && urlCompleta.length > LIMITES.MAX_URL) {
    return {
      ok: false,
      motivo: `O link gerado tem ${formatoInteiro(urlCompleta.length)} caracteres; o máximo é ${formatoInteiro(LIMITES.MAX_URL)}.`,
    }
  }
  return { ok: true }
}

// ---------------------------------------------------------------------------
// Bloqueio de CPF em textos livres (Requirement 16). Fora de `validarRelatorioSpec` e de
// `validarLimites`: um link recebido não é rejeitado por conter CPF; o bloqueio vale na
// geração do link (`PainelLink`, via `Construtor`).
// ---------------------------------------------------------------------------

// Decisão (requirements, design e tasks): "11 dígitos seguidos" é qualquer sequência de 11
// dígitos, sem lookarounds. Prioridade à segurança (LGPD): falso positivo é preferível a vazar um
// CPF. Logo, números de 12 ou mais dígitos e um CNPJ sem pontuação (14 dígitos), que contêm uma
// sequência de 11 dígitos, SÃO bloqueados (falso positivo documentado no design). Números de
// 10 dígitos e o CNPJ pontuado (12.345.678/0001-90) não casam.
const RE_CPF_11_DIGITOS = /\d{11}/
const RE_CPF_PONTUADO = /\d{3}\.\d{3}\.\d{3}-\d{2}/

/** Verdadeiro se o texto parece conter um CPF: 11 dígitos seguidos ou CPF pontuado. */
export function contemCpf(texto: string): boolean {
  return RE_CPF_11_DIGITOS.test(texto) || RE_CPF_PONTUADO.test(texto)
}

/**
 * Campos de texto livre com CPF, em português, na ordem do relatório: `Título do relatório`,
 * `Subtítulo do relatório` e, em cada Bloco `texto_analise`, `Título do bloco N` e `Texto do bloco N`
 * (N é a posição do bloco na lista, a partir de 1, como em `validarLimites`).
 */
export function camposComCpf(spec: RelatorioSpec): string[] {
  const campos: string[] = []
  if (contemCpf(spec.titulo)) campos.push('Título do relatório')
  if (contemCpf(spec.subtitulo)) campos.push('Subtítulo do relatório')
  spec.blocos.forEach((bloco, i) => {
    if (bloco.tipo !== 'texto_analise') return
    if (contemCpf(bloco.titulo)) campos.push(`Título do bloco ${i + 1}`)
    if (contemCpf(bloco.texto)) campos.push(`Texto do bloco ${i + 1}`)
  })
  return campos
}

// ---------------------------------------------------------------------------
// Validacao_Estrita (Requirement 10). Escrita à mão, sem biblioteca. Aceita só o
// formato exato do Relatorio_Spec: chave ausente ou desconhecida em qualquer nível
// rejeita. Devolve uma cópia nova, montada campo a campo, nunca o objeto recebido.
// ---------------------------------------------------------------------------

type Objeto = Record<string, unknown>

const METRICAS: readonly Metrica[] = [
  'orcamento_inicial',
  'congelado',
  'disponivel',
  'atualizado',
  'empenhado',
  'liquidado',
  'pago',
  'saldo',
]

const METRICAS_RANKING: readonly string[] = ['empenhado', 'liquidado', 'pago']

const ANO_MIN = 2000
const ANO_MAX = 2100

function ehObjeto(valor: unknown): valor is Objeto {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor)
}

/** Verdadeiro se o objeto tem exatamente as chaves indicadas (sem faltar nem sobrar). */
function temChavesExatas(objeto: Objeto, chaves: readonly string[]): boolean {
  const presentes = Object.keys(objeto)
  return (
    presentes.length === chaves.length &&
    chaves.every((chave) => Object.prototype.hasOwnProperty.call(objeto, chave))
  )
}

function ehInteiroEntre(valor: unknown, min: number, max: number): valor is number {
  return typeof valor === 'number' && Number.isInteger(valor) && valor >= min && valor <= max
}

function validarRecorte(valor: unknown): RecorteGlobal | null {
  if (!ehObjeto(valor) || !temChavesExatas(valor, ['ano', 'mes', 'orgaos'])) return null
  const { ano, mes, orgaos } = valor
  if (!ehInteiroEntre(ano, ANO_MIN, ANO_MAX)) return null
  if (mes !== null && !ehInteiroEntre(mes, 1, 12)) return null
  if (!Array.isArray(orgaos) || orgaos.length > LIMITES.MAX_ORGAOS) return null
  const codigos: string[] = []
  for (const item of orgaos as unknown[]) {
    if (typeof item !== 'string') return null
    if (item.length < 1 || item.length > LIMITES.MAX_COD_ORGAO) return null
    if (codigos.includes(item)) return null
    codigos.push(item)
  }
  return { ano, mes: mes as number | null, orgaos: codigos }
}

function validarBloco(valor: unknown): Bloco | null {
  if (!ehObjeto(valor)) return null
  const tipo = valor.tipo
  if (typeof tipo !== 'string') return null
  if (!(CATALOGO_BLOCOS as readonly string[]).includes(tipo)) return null

  switch (tipo as TipoBloco) {
    case 'resumo_executivo':
      return temChavesExatas(valor, ['tipo']) ? { tipo: 'resumo_executivo' } : null
    case 'texto_analise': {
      if (!temChavesExatas(valor, ['tipo', 'titulo', 'texto'])) return null
      const { titulo, texto } = valor
      if (typeof titulo !== 'string' || typeof texto !== 'string') return null
      if (titulo.length > LIMITES.MAX_TITULO) return null
      if (texto.length > LIMITES.MAX_TEXTO_BLOCO) return null
      return { tipo: 'texto_analise', titulo, texto }
    }
    case 'execucao_orcamentaria': {
      if (!temChavesExatas(valor, ['tipo', 'visual'])) return null
      const { visual } = valor
      if (visual !== 'barras' && visual !== 'funil') return null
      return { tipo: 'execucao_orcamentaria', visual }
    }
    case 'composicao_grupo': {
      if (!temChavesExatas(valor, ['tipo', 'metrica'])) return null
      const { metrica } = valor
      if (typeof metrica !== 'string') return null
      if (!METRICAS.includes(metrica as Metrica)) return null
      return { tipo: 'composicao_grupo', metrica: metrica as Metrica }
    }
    case 'execucao_orgao':
      return temChavesExatas(valor, ['tipo']) ? { tipo: 'execucao_orgao' } : null
    case 'mapa_pas':
      return temChavesExatas(valor, ['tipo']) ? { tipo: 'mapa_pas' } : null
    case 'ranking_fornecedores': {
      if (!temChavesExatas(valor, ['tipo', 'metrica', 'limite'])) return null
      const { metrica, limite } = valor
      if (typeof metrica !== 'string' || !METRICAS_RANKING.includes(metrica)) return null
      if (limite !== 10 && limite !== 20) return null
      return {
        tipo: 'ranking_fornecedores',
        metrica: metrica as 'empenhado' | 'liquidado' | 'pago',
        limite,
      }
    }
    case 'elementos_despesa':
      return temChavesExatas(valor, ['tipo']) ? { tipo: 'elementos_despesa' } : null
    case 'evolucao_anual':
      return temChavesExatas(valor, ['tipo']) ? { tipo: 'evolucao_anual' } : null
  }
}

/**
 * Validacao_Estrita: devolve o Relatorio_Spec validado ou `null`. Rejeita campo
 * desconhecido ou ausente em qualquer nível, `v` diferente de 1, valores fora do
 * catálogo e qualquer excesso dos limites de contagem e de tamanho de texto.
 * O limite da URL não entra aqui: depende do link montado (ver `validarLimites`).
 */
export function validarRelatorioSpec(valor: unknown): RelatorioSpec | null {
  if (!ehObjeto(valor)) return null
  if (!temChavesExatas(valor, ['v', 'titulo', 'subtitulo', 'recorte', 'blocos'])) return null
  if (valor.v !== 1) return null

  const { titulo, subtitulo, blocos: blocosBrutos } = valor
  if (typeof titulo !== 'string' || titulo.length > LIMITES.MAX_TITULO) return null
  if (typeof subtitulo !== 'string' || subtitulo.length > LIMITES.MAX_SUBTITULO) return null

  const recorte = validarRecorte(valor.recorte)
  if (recorte === null) return null

  if (!Array.isArray(blocosBrutos) || blocosBrutos.length > LIMITES.MAX_BLOCOS) return null
  const blocos: Bloco[] = []
  for (const bruto of blocosBrutos as unknown[]) {
    const bloco = validarBloco(bruto)
    if (bloco === null) return null
    blocos.push(bloco)
  }

  return { v: 1, titulo, subtitulo, recorte, blocos }
}

/**
 * Versão declarada por um valor já interpretado do JSON, ou `null` se o valor não é
 * um objeto com `v` numérico. Permite ao chamador distinguir "Versão do link não
 * suportada" (`versaoDoSpec(valor)` diferente de `null` e de 1, com a validação
 * falhando) de "Link inválido" (Requirement 10.6).
 */
export function versaoDoSpec(valor: unknown): number | null {
  if (!ehObjeto(valor)) return null
  if (!Object.prototype.hasOwnProperty.call(valor, 'v')) return null
  return typeof valor.v === 'number' ? valor.v : null
}
