// Hook de módulos para executar .ts/.tsx nos scripts de verificação, sem dependência nova.
//
// O node deste ambiente (v22.x) não tem suporte a TypeScript, nem com
// --experimental-strip-types. Este hook usa `module.registerHooks` (síncrono) e o
// `typescript` já instalado (`ts.transpileModule`).
//
// Uso (em front-end-next/):
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/<arquivo>.ts

import { registerHooks } from 'node:module'
import { createRequire } from 'node:module'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import path from 'node:path'

if (typeof registerHooks !== 'function') {
  throw new Error('module.registerHooks não existe neste Node (' + process.version + ').')
}

const require = createRequire(import.meta.url)
const ts = require('typescript')

// scripts/verificar/ -> raiz de front-end-next/
const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')

const EXTENSOES = ['.ts', '.tsx']

function ehArquivo(caminho) {
  try {
    return statSync(caminho).isFile()
  } catch {
    return false
  }
}

// Procura o arquivo real para um caminho sem extensão (ou com extensão).
function completar(caminho) {
  if (ehArquivo(caminho)) return caminho
  for (const ext of EXTENSOES) {
    if (ehArquivo(caminho + ext)) return caminho + ext
  }
  for (const ext of EXTENSOES) {
    const indice = path.join(caminho, 'index' + ext)
    if (ehArquivo(indice)) return indice
  }
  return null
}

registerHooks({
  resolve(specifier, context, nextResolve) {
    let base = null
    if (specifier.startsWith('@/')) {
      base = path.join(RAIZ, specifier.slice(2))
    } else if (
      (specifier.startsWith('./') || specifier.startsWith('../')) &&
      context.parentURL &&
      context.parentURL.startsWith('file:')
    ) {
      base = path.resolve(path.dirname(fileURLToPath(context.parentURL)), specifier)
    }
    if (base !== null) {
      const achado = completar(base)
      if (achado !== null && EXTENSOES.includes(path.extname(achado))) {
        return { url: pathToFileURL(achado).href, format: 'module', shortCircuit: true }
      }
      if (achado !== null) {
        return nextResolve(pathToFileURL(achado).href, context)
      }
    }
    return nextResolve(specifier, context)
  },

  load(url, context, nextLoad) {
    if (url.startsWith('file:')) {
      const caminho = fileURLToPath(url)
      const ext = path.extname(caminho)
      if (EXTENSOES.includes(ext) && !caminho.includes(path.sep + 'node_modules' + path.sep) && existsSync(caminho)) {
        const fonte = readFileSync(caminho, 'utf8')
        const saida = ts.transpileModule(fonte, {
          fileName: caminho,
          compilerOptions: {
            module: ts.ModuleKind.ESNext,
            target: ts.ScriptTarget.ES2022,
            jsx: ts.JsxEmit.ReactJSX,
            esModuleInterop: true,
            isolatedModules: true,
            sourceMap: false,
          },
        })
        return { format: 'module', source: saida.outputText, shortCircuit: true }
      }
    }
    return nextLoad(url, context)
  },
})
