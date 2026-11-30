// Property 6: ida e volta do Relatorio_Spec pela URL, com e sem compressão.
//   validarRelatorioSpec(await decodificarRelatorio(await codificarRelatorio(spec))) == spec
// Também confere que entradas truncadas, adulteradas, de modo inválido ou que excedem
// 32.768 bytes (zip bomb) fazem `decodificarRelatorio` lançar erro.
// Determinístico, sem fast-check. Executar em front-end-next/:
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/p06-ida-e-volta.ts
//
// Validates: Requirements 9.2, 9.3, 9.4, 10.15

import {
  CATALOGO_BLOCOS,
  LIMITES,
  blocoInicial,
  relatorioInicial,
  validarRelatorioSpec,
  type Bloco,
  type RelatorioSpec,
} from '@/lib/relatorios'
import { codificarRelatorio, decodificarRelatorio } from '@/lib/relatoriosCodec'
import { falhar, finalizar, registrarCaso } from './_comum'

type Globais = {
  CompressionStream?: unknown
  DecompressionStream?: unknown
}
const g = globalThis as unknown as Globais

type Modo = 'z' | 'r'

/** Executa `fn` com os streams de compressão presentes (z) ou removidos (r), e restaura ao final. */
async function comModo<T>(modo: Modo, fn: () => Promise<T>): Promise<T> {
  const cs = g.CompressionStream
  const ds = g.DecompressionStream
  try {
    if (modo === 'r') {
      delete g.CompressionStream
      delete g.DecompressionStream
    }
    return await fn()
  } finally {
    g.CompressionStream = cs
    g.DecompressionStream = ds
  }
}

function igual(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (typeof a !== typeof b || a === null || b === null) return false
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false
    return a.every((item, i) => igual(item, b[i]))
  }
  if (typeof a === 'object') {
    const oa = a as Record<string, unknown>
    const ob = b as Record<string, unknown>
    const ka = Object.keys(oa).sort()
    const kb = Object.keys(ob).sort()
    if (ka.length !== kb.length || ka.some((k, i) => k !== kb[i])) return false
    return ka.every((k) => igual(oa[k], ob[k]))
  }
  return false
}

async function lanca(fn: () => Promise<unknown>): Promise<boolean> {
  try {
    await fn()
    return false
  } catch {
    return true
  }
}

// ---------------------------------------------------------------------------
// Specs de exemplo (todos válidos e dentro dos limites).
// ---------------------------------------------------------------------------

function comBlocos(base: RelatorioSpec, blocos: Bloco[]): RelatorioSpec {
  return { ...base, blocos }
}

const todosOsBlocos: Bloco[] = CATALOGO_BLOCOS.map((t) => blocoInicial(t))

const codigosOrgao20 = Array.from({ length: 20 }, (_, i) => `ORG${String(i).padStart(2, '0')}`)

const specs: Array<[string, RelatorioSpec]> = [
  ['relatório inicial', relatorioInicial(2025)],
  ['um bloco de cada tipo', comBlocos(relatorioInicial(2024), todosOsBlocos)],
  [
    'recorte com mês e órgãos',
    {
      ...relatorioInicial(2000),
      recorte: { ano: 2100, mes: 12, orgaos: ['A', '12345678901234567890'] },
    },
  ],
  [
    '20 órgãos e 12 blocos',
    {
      v: 1,
      titulo: 'Doze blocos',
      subtitulo: 'sub',
      recorte: { ano: 2025, mes: 1, orgaos: codigosOrgao20 },
      blocos: [...todosOsBlocos, ...todosOsBlocos].slice(0, 12),
    },
  ],
  [
    'acentos, emoji e aspas',
    comBlocos(
      {
        ...relatorioInicial(2025),
        titulo: 'Execução orçamentária — "SMDHC" ação',
        subtitulo: "Órgão 'São Paulo' ✓ 📊 çãõéü",
      },
      [
        {
          tipo: 'texto_analise',
          titulo: 'Título com "aspas", \'simples\' e \\barra\\ 🚀',
          texto:
            'Linha 1\nLinha 2\tcom tab\nÁguas, ônibus, coração, naïve, 日本語, العربية, 👩‍👩‍👧‍👦 e 💸.\n"Citação" e </script><b>html</b> & entidades &amp;',
        },
        { tipo: 'resumo_executivo' },
      ],
    ),
  ],
  [
    'texto de 2.000 caracteres e título de 120',
    comBlocos(
      { ...relatorioInicial(2025), titulo: 'T'.repeat(120), subtitulo: 'é'.repeat(200) },
      [
        {
          tipo: 'texto_analise',
          titulo: 'ã'.repeat(120),
          texto: 'á1 😀 '.repeat(2000).slice(0, LIMITES.MAX_TEXTO_BLOCO),
        },
      ],
    ),
  ],
  [
    'métricas e limites do catálogo',
    comBlocos(relatorioInicial(2025), [
      { tipo: 'execucao_orcamentaria', visual: 'funil' },
      { tipo: 'composicao_grupo', metrica: 'saldo' },
      { tipo: 'ranking_fornecedores', metrica: 'pago', limite: 20 },
      { tipo: 'ranking_fornecedores', metrica: 'liquidado', limite: 10 },
    ]),
  ],
]

// ---------------------------------------------------------------------------
// Utilidades para fabricar entradas inválidas.
// ---------------------------------------------------------------------------

function bytesParaBase64Url(bytes: Uint8Array): string {
  return Buffer.from(bytes).toString('base64url')
}

async function deflateRaw(bytes: Uint8Array<ArrayBuffer>): Promise<Uint8Array> {
  const fluxo = new CompressionStream('deflate-raw')
  const escritor = fluxo.writable.getWriter()
  const escrita = escritor.write(bytes).then(() => escritor.close())
  const leitor = fluxo.readable.getReader()
  const pedacos: Uint8Array[] = []
  for (;;) {
    const { done, value } = await leitor.read()
    if (done) break
    pedacos.push(value)
  }
  await escrita
  return new Uint8Array(Buffer.concat(pedacos))
}

/** JSON válido (uma string) com exatamente `bytes` bytes em UTF-8. */
function jsonDeTamanho(bytes: number): Uint8Array<ArrayBuffer> {
  return new TextEncoder().encode('"' + 'a'.repeat(bytes - 2) + '"')
}

async function main(): Promise<void> {
  // 1. Ida e volta, nos dois modos.
  for (const modo of ['z', 'r'] as const) {
    for (const [nome, spec] of specs) {
      const rotulo = `[${modo}] ${nome}`
      try {
        await comModo(modo, async () => {
          registrarCaso(`${rotulo}: spec de exemplo é válido`, validarRelatorioSpec(spec) !== null)
          const r = await codificarRelatorio(spec)
          registrarCaso(`${rotulo}: prefixo do modo`, r[0] === modo, `r=${r.slice(0, 8)}`)
          registrarCaso(
            `${rotulo}: alfabeto base64url, sem padding`,
            /^[A-Za-z0-9_-]+$/.test(r),
          )
          const decodificado = await decodificarRelatorio(r)
          const validado = validarRelatorioSpec(decodificado)
          registrarCaso(`${rotulo}: ida e volta igual ao spec`, validado !== null && igual(validado, spec))
        })
      } catch (erro) {
        falhar(`${rotulo}: exceção`, erro instanceof Error ? erro.message : String(erro))
      }
    }
  }

  // 2. Modos cruzados: o modo 'r' decodifica com ou sem streams; o 'z' exige DecompressionStream.
  {
    const spec = specs[4][1]
    const rz = await comModo('z', () => codificarRelatorio(spec))
    const rr = await comModo('r', () => codificarRelatorio(spec))
    const emZ = await comModo('z', () => decodificarRelatorio(rr))
    registrarCaso('r puro decodifica com streams presentes', igual(validarRelatorioSpec(emZ), spec))
    registrarCaso(
      'z sem DecompressionStream lança erro',
      await comModo('r', () => lanca(() => decodificarRelatorio(rz))),
    )
    registrarCaso('modo z é menor que o puro para texto longo', rz.length < rr.length, `${rz.length} vs ${rr.length}`)
  }

  // 3. Entradas inválidas devem lançar erro (nos dois modos de ambiente).
  const specBase = specs[1][1]
  const rz = await comModo('z', () => codificarRelatorio(specBase))
  const rr = await comModo('r', () => codificarRelatorio(specBase))

  const bomba32769 = jsonDeTamanho(LIMITES.MAX_JSON_BYTES + 1)
  const limiteExato = jsonDeTamanho(LIMITES.MAX_JSON_BYTES)
  const bombaGrande = jsonDeTamanho(5_000_000)

  const invalidas: Array<[string, string]> = [
    ['vazio', ''],
    ['modo inválido "x"', 'x' + rz.slice(1)],
    ['modo inválido maiúsculo "Z"', 'Z' + rz.slice(1)],
    ['modo inválido "1"', '1' + rr.slice(1)],
    ['só o modo z', 'z'],
    ['só o modo r', 'r'],
    ['z truncado pela metade', rz.slice(0, Math.floor(rz.length / 2))],
    ['z sem o último trecho', rz.slice(0, rz.length - 8)],
    ['r truncado pela metade', rr.slice(0, Math.floor(rr.length / 2))],
    ['r sem o último caractere', rr.slice(0, rr.length - 1)],
    ['z com caractere fora do alfabeto (+)', rz.slice(0, 10) + '+' + rz.slice(11)],
    ['z com caractere fora do alfabeto (/)', rz.slice(0, 10) + '/' + rz.slice(11)],
    ['z com padding "="', rz + '='],
    ['z com espaço', rz.slice(0, 10) + ' ' + rz.slice(10)],
    ['r com caractere não ASCII', rr.slice(0, 10) + 'é' + rr.slice(11)],
    ['payload com resto 1 módulo 4', 'r' + 'A'.repeat(5)],
    ['z com bytes que não são deflate (bloco inválido)', 'z' + bytesParaBase64Url(new Uint8Array(64).fill(0xff))],
    ['r com JSON inválido', 'r' + bytesParaBase64Url(new TextEncoder().encode('{"v":1,'))],
    ['r com UTF-8 inválido', 'r' + bytesParaBase64Url(new Uint8Array([0x22, 0xff, 0xfe, 0x22]))],
    ['r com texto que não é JSON', 'r' + bytesParaBase64Url(new TextEncoder().encode('não é json'))],
    ['r excede 32.768 bytes (32.769)', 'r' + bytesParaBase64Url(bomba32769)],
    ['r muito acima do limite', 'r' + bytesParaBase64Url(bombaGrande)],
    ['z com JSON descomprimido de 32.769 bytes', 'z' + bytesParaBase64Url(await comModo('z', () => deflateRaw(bomba32769)))],
    ['zip bomb z de 5 MB descomprimidos', 'z' + bytesParaBase64Url(await comModo('z', () => deflateRaw(bombaGrande)))],
  ]

  for (const ambiente of ['z', 'r'] as const) {
    for (const [nome, entrada] of invalidas) {
      // Nos casos "z" sem streams o erro vem de qualquer forma; todo caso deve lançar.
      const lancou = await comModo(ambiente, () => lanca(() => decodificarRelatorio(entrada)))
      registrarCaso(`[ambiente ${ambiente}] ${nome} lança erro`, lancou)
    }
  }

  // 4. Fronteira do limite: exatamente 32.768 bytes ainda decodifica (modos r e z).
  {
    const valorEsperado = 'a'.repeat(LIMITES.MAX_JSON_BYTES - 2)
    const rExato = 'r' + bytesParaBase64Url(limiteExato)
    const zExato = 'z' + bytesParaBase64Url(await comModo('z', () => deflateRaw(limiteExato)))
    const dr = await comModo('z', () => decodificarRelatorio(rExato))
    registrarCaso('r com exatamente 32.768 bytes decodifica', dr === valorEsperado)
    const dz = await comModo('z', () => decodificarRelatorio(zExato))
    registrarCaso('z com exatamente 32.768 bytes descomprimidos decodifica', dz === valorEsperado)
  }

  // 5. Valores que decodificam mas não são Relatorio_Spec: o codec não valida, a validação rejeita.
  {
    const literais: unknown[] = [null, 42, 'texto', [], {}, { v: 1 }]
    for (const literal of literais) {
      const r = 'r' + bytesParaBase64Url(new TextEncoder().encode(JSON.stringify(literal)))
      const dec = await decodificarRelatorio(r)
      registrarCaso(
        `JSON ${JSON.stringify(literal)} decodifica e é rejeitado pela validação`,
        igual(dec, literal) && validarRelatorioSpec(dec) === null,
      )
    }
  }

  // 6. Os globais foram restaurados.
  registrarCaso('CompressionStream restaurado', typeof g.CompressionStream === 'function')
  registrarCaso('DecompressionStream restaurado', typeof g.DecompressionStream === 'function')

  finalizar('p06-ida-e-volta')
}

main().catch((erro: unknown) => {
  falhar('exceção não tratada', erro instanceof Error ? (erro.stack ?? erro.message) : String(erro))
  finalizar('p06-ida-e-volta')
})
