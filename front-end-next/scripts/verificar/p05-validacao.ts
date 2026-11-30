// Property 5: validação estrita aceita todo spec bem formado e rejeita toda violação
// isolada de regra. Casos determinísticos (sem fast-check): specs válidos cobrindo os
// 9 tipos de bloco, e mutações de uma regra por vez.
// Executar em front-end-next/:
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/p05-validacao.ts
//
// Validates: Requirements 10.1, 10.5, 10.6, 10.10, 10.11, 10.12

import { isDeepStrictEqual } from 'node:util'
import {
  CATALOGO_BLOCOS,
  LIMITES,
  blocoInicial,
  relatorioInicial,
  validarRelatorioSpec,
  versaoDoSpec,
} from '@/lib/relatorios'
import { falhar, finalizar, registrarCaso } from './_comum'

type Json = Record<string, unknown>

/** Cópia profunda por JSON: gera um valor "bruto", como o que vem de JSON.parse. */
function clonar<T>(valor: T): T {
  return JSON.parse(JSON.stringify(valor)) as T
}

function aceita(descricao: string, bruto: unknown): void {
  const copia = clonar(bruto)
  const r = validarRelatorioSpec(bruto)
  registrarCaso(`aceita: ${descricao}`, r !== null, 'foi rejeitado')
  if (r !== null) {
    registrarCaso(
      `aceita e devolve igual: ${descricao}`,
      isDeepStrictEqual(r, copia),
      `devolvido ${JSON.stringify(r)}`,
    )
  }
  registrarCaso(
    `não altera a entrada: ${descricao}`,
    isDeepStrictEqual(bruto, copia),
  )
}

function rejeita(descricao: string, bruto: unknown): void {
  const r = validarRelatorioSpec(bruto)
  registrarCaso(`rejeita: ${descricao}`, r === null, `foi aceito: ${JSON.stringify(r)}`)
}

// ---------------------------------------------------------------------------
// Specs válidos (um por tipo, mais um com todos os tipos e variantes)
// ---------------------------------------------------------------------------

function specCom(blocos: unknown[]): Json {
  return {
    v: 1,
    titulo: 'Relatório de teste',
    subtitulo: 'Subtítulo',
    recorte: { ano: 2025, mes: 6, orgaos: ['16000', '23000'] },
    blocos,
  }
}

const todosOsBlocos: unknown[] = [
  ...CATALOGO_BLOCOS.map((t) => clonar(blocoInicial(t))),
  { tipo: 'execucao_orcamentaria', visual: 'funil' },
  { tipo: 'ranking_fornecedores', metrica: 'pago', limite: 20 },
  { tipo: 'ranking_fornecedores', metrica: 'liquidado', limite: 10 },
  { tipo: 'composicao_grupo', metrica: 'orcamento_inicial' },
]

const metricasComposicao = [
  'orcamento_inicial',
  'congelado',
  'disponivel',
  'atualizado',
  'empenhado',
  'liquidado',
  'pago',
  'saldo',
]

function mutar(base: Json, aplicar: (copia: Json) => void): Json {
  const copia = clonar(base)
  aplicar(copia)
  return copia
}

function blocosDe(spec: Json): Json[] {
  return spec.blocos as Json[]
}

function recorteDe(spec: Json): Json {
  return spec.recorte as Json
}

function verificarValidos(): void {
  aceita('relatorioInicial', relatorioInicial(2025))
  aceita('relatorioInicial com ano de dotação', relatorioInicial(2000))

  for (const tipo of CATALOGO_BLOCOS) {
    aceita(`bloco inicial ${tipo}`, specCom([clonar(blocoInicial(tipo))]))
  }
  // todosOsBlocos tem 13 itens; os 12 primeiros (máximo) incluem os 9 tipos.
  aceita('os 9 tipos e variantes juntos, 12 blocos (máximo)', specCom(todosOsBlocos.slice(0, 12)))

  for (const visual of ['barras', 'funil']) {
    aceita(`execucao_orcamentaria ${visual}`, specCom([{ tipo: 'execucao_orcamentaria', visual }]))
  }
  for (const metrica of metricasComposicao) {
    aceita(`composicao_grupo ${metrica}`, specCom([{ tipo: 'composicao_grupo', metrica }]))
  }
  for (const metrica of ['empenhado', 'liquidado', 'pago']) {
    for (const limite of [10, 20]) {
      aceita(
        `ranking_fornecedores ${metrica}/${limite}`,
        specCom([{ tipo: 'ranking_fornecedores', metrica, limite }]),
      )
    }
  }

  // ano
  for (const ano of [2000, 2025, 2100]) {
    aceita(`ano ${ano}`, mutar(specCom([]), (s) => { recorteDe(s).ano = ano }))
  }
  // mes
  for (const mes of [null, 1, 6, 12]) {
    aceita(`mes ${mes}`, mutar(specCom([]), (s) => { recorteDe(s).mes = mes }))
  }
  // orgaos: quantidade
  for (const n of [0, 1, 20]) {
    const orgaos = Array.from({ length: n }, (_, i) => `O${i}`)
    aceita(`${n} órgãos`, mutar(specCom([]), (s) => { recorteDe(s).orgaos = orgaos }))
  }
  // orgaos: tamanho do código
  for (const n of [1, 20]) {
    aceita(
      `código de órgão com ${n} caractere(s)`,
      mutar(specCom([]), (s) => { recorteDe(s).orgaos = ['x'.repeat(n)] }),
    )
  }
  // limites de texto
  const limitesTexto: Array<[string, number, (s: Json, t: string) => void]> = [
    ['título do relatório', LIMITES.MAX_TITULO, (s, t) => { s.titulo = t }],
    ['subtítulo', LIMITES.MAX_SUBTITULO, (s, t) => { s.subtitulo = t }],
    ['título do bloco', LIMITES.MAX_TITULO, (s, t) => {
      s.blocos = [{ tipo: 'texto_analise', titulo: t, texto: 'x' }]
    }],
    ['texto do bloco', LIMITES.MAX_TEXTO_BLOCO, (s, t) => {
      s.blocos = [{ tipo: 'texto_analise', titulo: 'x', texto: t }]
    }],
  ]
  for (const [nome, max, aplicar] of limitesTexto) {
    for (const n of [0, max]) {
      aceita(`${nome} com ${n} caracteres`, mutar(specCom([]), (s) => aplicar(s, 'a'.repeat(n))))
    }
    rejeita(`${nome} com ${max + 1} caracteres`, mutar(specCom([]), (s) => aplicar(s, 'a'.repeat(max + 1))))
  }
}

// ---------------------------------------------------------------------------
// Mutações de uma regra por vez
// ---------------------------------------------------------------------------

function verificarMutacoes(): void {
  const completo = specCom(todosOsBlocos.slice(0, 12))

  // Entradas que não são objeto
  for (const [nome, valor] of [
    ['null', null],
    ['undefined', undefined],
    ['número', 1],
    ['texto', 'abc'],
    ['lista', []],
    ['lista com o spec', [specCom([])]],
    ['booleano', true],
  ] as Array<[string, unknown]>) {
    rejeita(`raiz ${nome}`, valor)
  }

  // v
  for (const v of [0, 2, -1, 1.5, '1', null, true, [1], {}, Number.NaN]) {
    rejeita(`v = ${JSON.stringify(v)}`, mutar(completo, (s) => { s.v = v }))
  }
  rejeita('v ausente', mutar(completo, (s) => { delete s.v }))
  aceita('v = 1', mutar(completo, (s) => { s.v = 1 }))

  // Campos obrigatórios ausentes (chave a menos) em cada nível
  for (const chave of ['titulo', 'subtitulo', 'recorte', 'blocos']) {
    rejeita(`raiz sem ${chave}`, mutar(completo, (s) => { delete s[chave] }))
  }
  for (const chave of ['ano', 'mes', 'orgaos']) {
    rejeita(`recorte sem ${chave}`, mutar(completo, (s) => { delete recorteDe(s)[chave] }))
  }

  // Campo desconhecido em cada nível (raiz, recorte, cada bloco)
  rejeita('campo desconhecido na raiz', mutar(completo, (s) => { s.extra = 1 }))
  rejeita('campo desconhecido na raiz (valor null)', mutar(completo, (s) => { s.extra = null }))
  rejeita('campo desconhecido no recorte', mutar(completo, (s) => { recorteDe(s).extra = 1 }))
  rejeita(
    'chave __proto__ própria na raiz',
    JSON.parse('{"v":1,"titulo":"t","subtitulo":"","recorte":{"ano":2025,"mes":null,"orgaos":[]},"blocos":[],"__proto__":{"x":1}}'),
  )
  rejeita(
    'chave __proto__ própria no recorte',
    JSON.parse('{"v":1,"titulo":"t","subtitulo":"","recorte":{"ano":2025,"mes":null,"orgaos":[],"__proto__":{}},"blocos":[]}'),
  )

  const blocos = blocosDe(completo)
  blocos.forEach((bloco, i) => {
    const rotulo = `bloco ${i} (${String(bloco.tipo)})`
    rejeita(`campo desconhecido no ${rotulo}`, mutar(completo, (s) => { blocosDe(s)[i].extra = 1 }))
    rejeita(
      `campo desconhecido isolado no ${rotulo} em spec de 1 bloco`,
      mutar(specCom([clonar(bloco)]), (s) => { blocosDe(s)[0].extra = 'x' }),
    )
    // Cada chave própria do bloco, exceto tipo, removida
    for (const chave of Object.keys(bloco).filter((c) => c !== 'tipo')) {
      rejeita(`${rotulo} sem ${chave}`, mutar(completo, (s) => { delete blocosDe(s)[i][chave] }))
    }
    rejeita(`${rotulo} sem tipo`, mutar(completo, (s) => { delete blocosDe(s)[i].tipo }))
    // tipo fora do catálogo
    for (const tipo of ['desconhecido', '', 'RESUMO_EXECUTIVO', 'resumo_executivo ', 'texto', 7, null, ['mapa_pas']]) {
      rejeita(
        `${rotulo} com tipo ${JSON.stringify(tipo)}`,
        mutar(completo, (s) => { blocosDe(s)[i].tipo = tipo }),
      )
    }
  })

  // Item de blocos que não é objeto
  for (const item of [null, 1, 'resumo_executivo', [], undefined]) {
    rejeita(`item de blocos = ${JSON.stringify(item)}`, mutar(specCom([]), (s) => { s.blocos = [item] }))
  }
  rejeita('blocos não é lista', mutar(completo, (s) => { s.blocos = { tipo: 'mapa_pas' } }))
  rejeita('blocos = null', mutar(completo, (s) => { s.blocos = null }))

  // Mudar o tipo de um bloco mantendo as chaves do tipo anterior (chaves incompatíveis)
  rejeita(
    'tipo resumo_executivo com chave de outro tipo',
    specCom([{ tipo: 'resumo_executivo', visual: 'barras' }]),
  )
  rejeita(
    'execucao_orcamentaria com chaves de composicao_grupo',
    specCom([{ tipo: 'execucao_orcamentaria', metrica: 'pago' }]),
  )

  // Valores fora do conjunto, por tipo
  for (const visual of ['linha', '', 'BARRAS', null, 1, undefined]) {
    rejeita(
      `execucao_orcamentaria visual ${JSON.stringify(visual)}`,
      specCom([{ tipo: 'execucao_orcamentaria', visual }]),
    )
  }
  for (const metrica of ['total', '', 'PAGO', 'orcado', null, 1, undefined]) {
    rejeita(
      `composicao_grupo metrica ${JSON.stringify(metrica)}`,
      specCom([{ tipo: 'composicao_grupo', metrica }]),
    )
  }
  for (const metrica of ['saldo', 'atualizado', 'orcamento_inicial', 'congelado', 'disponivel', '', null, 1]) {
    rejeita(
      `ranking_fornecedores metrica ${JSON.stringify(metrica)}`,
      specCom([{ tipo: 'ranking_fornecedores', metrica, limite: 10 }]),
    )
  }
  for (const limite of [0, 5, 9, 11, 15, 19, 21, 100, '10', '20', null, 10.5, Number.NaN, undefined]) {
    rejeita(
      `ranking_fornecedores limite ${JSON.stringify(limite)}`,
      specCom([{ tipo: 'ranking_fornecedores', metrica: 'empenhado', limite }]),
    )
  }
  for (const [chave, valor] of [
    ['titulo', 1],
    ['titulo', null],
    ['texto', 1],
    ['texto', null],
    ['texto', ['a']],
  ] as Array<[string, unknown]>) {
    rejeita(
      `texto_analise ${chave} = ${JSON.stringify(valor)}`,
      specCom([{ tipo: 'texto_analise', titulo: 'a', texto: 'b', [chave]: valor }]),
    )
  }

  // Quantidade de blocos
  rejeita('13 blocos', specCom(Array.from({ length: 13 }, () => ({ tipo: 'resumo_executivo' }))))
  aceita('12 blocos iguais', specCom(Array.from({ length: 12 }, () => ({ tipo: 'resumo_executivo' }))))
  aceita('0 blocos', specCom([]))

  // ano
  for (const ano of [1999, 2101, 0, -2025, 2025.5, '2025', null, Number.NaN, undefined, 99999]) {
    rejeita(`ano ${String(ano)}`, mutar(completo, (s) => { recorteDe(s).ano = ano }))
  }
  // mes
  for (const mes of [0, 13, -1, 1.5, '6', '', undefined, Number.NaN, 100]) {
    rejeita(`mes ${String(mes)}`, mutar(completo, (s) => { recorteDe(s).mes = mes }))
  }

  // orgaos
  const orgaosInvalidos: Array<[string, unknown]> = [
    ['21 itens', Array.from({ length: 21 }, (_, i) => `O${i}`)],
    ['item vazio', ['']],
    ['item vazio entre válidos', ['A', '', 'B']],
    ['item de 21 caracteres', ['x'.repeat(21)]],
    ['item de 21 caracteres entre válidos', ['A', 'x'.repeat(21)]],
    ['código repetido adjacente', ['A', 'A']],
    ['código repetido distante', ['A', 'B', 'C', 'A']],
    ['repetição de 20 itens + 1 repetido', [...Array.from({ length: 19 }, (_, i) => `O${i}`), 'O0']],
    ['item numérico', [16000]],
    ['item null', [null]],
    ['item objeto', [{ cod: 'A' }]],
    ['item lista', [['A']]],
    ['orgaos = null', null],
    ['orgaos = texto', '16000'],
    ['orgaos = objeto', { 0: 'A' }],
    ['orgaos = número', 1],
    ['orgaos ausente (undefined)', undefined],
  ]
  for (const [nome, orgaos] of orgaosInvalidos) {
    rejeita(`orgaos: ${nome}`, mutar(completo, (s) => { recorteDe(s).orgaos = orgaos }))
  }
  // Códigos que diferem só por caixa não são repetição
  aceita('códigos com caixa diferente', mutar(completo, (s) => { recorteDe(s).orgaos = ['a', 'A'] }))

  // título e subtítulo: tipo errado e excesso
  for (const valor of [1, null, undefined, ['a'], {}]) {
    rejeita(`titulo = ${JSON.stringify(valor)}`, mutar(completo, (s) => { s.titulo = valor }))
    rejeita(`subtitulo = ${JSON.stringify(valor)}`, mutar(completo, (s) => { s.subtitulo = valor }))
  }
  rejeita('recorte = null', mutar(completo, (s) => { s.recorte = null }))
  rejeita('recorte = lista', mutar(completo, (s) => { s.recorte = [] }))
  rejeita('recorte = texto', mutar(completo, (s) => { s.recorte = '2025' }))
}

// ---------------------------------------------------------------------------
// versaoDoSpec (distingue "versão não suportada" de "link inválido", Req. 10.6)
// ---------------------------------------------------------------------------

function verificarVersao(): void {
  const base = specCom([])
  registrarCaso('versaoDoSpec(v=1) = 1', versaoDoSpec(base) === 1)
  registrarCaso('versaoDoSpec(v=2) = 2', versaoDoSpec(mutar(base, (s) => { s.v = 2 })) === 2)
  registrarCaso('versaoDoSpec(v=0) = 0', versaoDoSpec(mutar(base, (s) => { s.v = 0 })) === 0)
  registrarCaso('versaoDoSpec(v texto) = null', versaoDoSpec(mutar(base, (s) => { s.v = '2' })) === null)
  registrarCaso('versaoDoSpec(sem v) = null', versaoDoSpec(mutar(base, (s) => { delete s.v })) === null)
  registrarCaso('versaoDoSpec(null) = null', versaoDoSpec(null) === null)
  registrarCaso('versaoDoSpec(lista) = null', versaoDoSpec([]) === null)
}

async function main(): Promise<void> {
  verificarValidos()
  verificarMutacoes()
  verificarVersao()
  finalizar('p05-validacao')
}

main().catch((erro: unknown) => {
  falhar('exceção não tratada', erro instanceof Error ? erro.stack ?? erro.message : String(erro))
  finalizar('p05-validacao')
})
