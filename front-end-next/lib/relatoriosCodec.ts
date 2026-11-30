// Codec_Url: serializa o Relatorio_Spec no parâmetro `r` do Link_Compartilhavel e faz o caminho inverso.
//
// Formato de `r`: o 1º caractere é o modo ('z' = deflate-raw + base64url, 'r' = JSON em base64url
// puro, sem compressão); o resto é o payload em base64url (alfabeto A-Za-z0-9-_, sem padding).
//
// Este módulo não importa React nem biblioteca de compressão, e só usa `import type` (sem `enum`),
// para o Node carregá-lo (via transpilação) nos scripts de verificação.
//
// `decodificarRelatorio` NUNCA chama `validarRelatorioSpec`: devolve o valor interpretado como
// `unknown`, e quem chama aplica a Validacao_Estrita.

import type { RelatorioSpec } from './relatorios'

export type Modo = 'z' | 'r'

/** Mesmo valor de LIMITES.MAX_JSON_BYTES em lib/relatorios.ts (Requirement 10.9). */
const MAX_JSON_BYTES = 32768

// ---------------------------------------------------------------------------
// Serialização com ordem fixa de chaves (Requirement 9.13).
// ---------------------------------------------------------------------------

const ORDEM_SPEC = ['v', 'titulo', 'subtitulo', 'recorte', 'blocos'] as const
const ORDEM_RECORTE = ['ano', 'mes', 'orgaos'] as const
// Todos os campos possíveis de um Bloco, na ordem em que aparecem nos tipos.
const ORDEM_BLOCO = ['tipo', 'titulo', 'texto', 'visual', 'metrica', 'limite'] as const

/**
 * Copia o objeto com as chaves conhecidas na ordem dada, seguidas das demais em ordem alfabética.
 * Chave fora da lista não se perde; a Validacao_Estrita é quem a rejeita na leitura.
 */
function ordenarObjeto(
  objeto: Record<string, unknown>,
  ordem: readonly string[],
): Record<string, unknown> {
  const saida: Record<string, unknown> = {}
  for (const chave of ordem) {
    if (Object.prototype.hasOwnProperty.call(objeto, chave)) saida[chave] = objeto[chave]
  }
  const restantes = Object.keys(objeto)
    .filter((chave) => !ordem.includes(chave))
    .sort()
  for (const chave of restantes) saida[chave] = objeto[chave]
  return saida
}

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor)
}

/** Serializa o spec sempre com a mesma ordem de campos, qualquer que seja a ordem de `Object.keys`. */
function serializarSpec(spec: RelatorioSpec): string {
  const bruto = spec as unknown as Record<string, unknown>
  const ordenado = ordenarObjeto(bruto, ORDEM_SPEC)
  if (ehObjeto(ordenado.recorte)) {
    ordenado.recorte = ordenarObjeto(ordenado.recorte, ORDEM_RECORTE)
  }
  if (Array.isArray(ordenado.blocos)) {
    ordenado.blocos = (ordenado.blocos as unknown[]).map((bloco) =>
      ehObjeto(bloco) ? ordenarObjeto(bloco, ORDEM_BLOCO) : bloco,
    )
  }
  return JSON.stringify(ordenado)
}

// ---------------------------------------------------------------------------
// base64url sem padding (Requirement 9.1).
// ---------------------------------------------------------------------------

function bytesParaBase64Url(bytes: Uint8Array): string {
  let binario = ''
  const passo = 0x8000
  for (let i = 0; i < bytes.length; i += passo) {
    binario += String.fromCharCode(...bytes.subarray(i, i + passo))
  }
  return btoa(binario).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

function base64UrlParaBytes(texto: string): Uint8Array<ArrayBuffer> {
  // Só o alfabeto base64url, sem padding. Resto 1 módulo 4 nunca ocorre num base64 válido.
  if (!/^[A-Za-z0-9_-]*$/.test(texto) || texto.length % 4 === 1) {
    throw new Error('Conteúdo de `r` fora do alfabeto base64url')
  }
  const base64 = texto.replace(/-/g, '+').replace(/_/g, '/')
  const binario = atob(base64 + '='.repeat((4 - (base64.length % 4)) % 4))
  const bytes = new Uint8Array(binario.length)
  for (let i = 0; i < binario.length; i++) bytes[i] = binario.charCodeAt(i)
  return bytes
}

// ---------------------------------------------------------------------------
// Compressão e descompressão por streams nativos do navegador (Requirements 9.2, 10.9).
// ---------------------------------------------------------------------------

async function comprimir(bytes: Uint8Array<ArrayBuffer>): Promise<Uint8Array<ArrayBuffer>> {
  const fluxo = new CompressionStream('deflate-raw')
  const escritor = fluxo.writable.getWriter()
  // Escreve e lê ao mesmo tempo, para o fluxo não travar por contrapressão.
  const escrita = escritor.write(bytes).then(() => escritor.close())
  escrita.catch(() => undefined)
  const leitor = fluxo.readable.getReader()
  const pedacos: Uint8Array<ArrayBuffer>[] = []
  let total = 0
  for (;;) {
    const { done, value } = await leitor.read()
    if (done) break
    pedacos.push(value)
    total += value.length
  }
  await escrita
  return juntar(pedacos, total)
}

/** Descomprime e interrompe assim que o total passar de MAX_JSON_BYTES (Requirement 10.9). */
async function descomprimir(bytes: Uint8Array<ArrayBuffer>): Promise<Uint8Array<ArrayBuffer>> {
  if (typeof DecompressionStream === 'undefined') {
    throw new Error('DecompressionStream indisponível neste navegador')
  }
  const fluxo = new DecompressionStream('deflate-raw')
  const escritor = fluxo.writable.getWriter()
  const escrita = escritor.write(bytes).then(() => escritor.close())
  escrita.catch(() => undefined)
  const leitor = fluxo.readable.getReader()
  const pedacos: Uint8Array<ArrayBuffer>[] = []
  let total = 0
  for (;;) {
    const { done, value } = await leitor.read()
    if (done) break
    total += value.length
    if (total > MAX_JSON_BYTES) {
      await leitor.cancel().catch(() => undefined)
      escritor.abort().catch(() => undefined)
      throw new Error('JSON descomprimido excede o limite de bytes')
    }
    pedacos.push(value)
  }
  await escrita
  return juntar(pedacos, total)
}

function juntar(pedacos: Uint8Array<ArrayBuffer>[], total: number): Uint8Array<ArrayBuffer> {
  const saida = new Uint8Array(total)
  let posicao = 0
  for (const pedaco of pedacos) {
    saida.set(pedaco, posicao)
    posicao += pedaco.length
  }
  return saida
}

// ---------------------------------------------------------------------------
// API pública.
// ---------------------------------------------------------------------------

/**
 * Serializa (ordem fixa de chaves), comprime com `CompressionStream('deflate-raw')` quando
 * existe e codifica em base64url sem padding. O 1º caractere do resultado é o modo:
 * 'z' (comprimido) ou 'r' (base64url puro, sem `CompressionStream`).
 */
export async function codificarRelatorio(spec: RelatorioSpec): Promise<string> {
  const json = new TextEncoder().encode(serializarSpec(spec))
  if (typeof CompressionStream !== 'undefined') {
    return 'z' + bytesParaBase64Url(await comprimir(json))
  }
  return 'r' + bytesParaBase64Url(json)
}

/**
 * Lê o modo, decodifica o base64url, descomprime (modo 'z') respeitando MAX_JSON_BYTES, aplica
 * o mesmo limite ao modo 'r' e faz `JSON.parse`. Qualquer falha lança erro, e quem chama trata o
 * link como Link_Invalido. Não valida o formato do Relatorio_Spec.
 */
export async function decodificarRelatorio(r: string): Promise<unknown> {
  if (typeof r !== 'string' || r.length < 1) throw new Error('Parâmetro `r` vazio')
  const modo = r[0]
  const bytes = base64UrlParaBytes(r.slice(1))

  let json: Uint8Array<ArrayBuffer>
  if (modo === 'z') {
    json = await descomprimir(bytes)
  } else if (modo === 'r') {
    if (bytes.length > MAX_JSON_BYTES) throw new Error('JSON excede o limite de bytes')
    json = bytes
  } else {
    throw new Error('Modo desconhecido no parâmetro `r`')
  }

  const texto = new TextDecoder('utf-8', { fatal: true }).decode(json)
  return JSON.parse(texto) as unknown
}
