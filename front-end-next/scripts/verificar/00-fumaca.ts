// Fumaça: confirma que o hook carrega .ts, o alias @/ e imports sem extensão.
// Executar em front-end-next/:
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/00-fumaca.ts

import { CATALOGO_BLOCOS } from '@/lib/relatorios'
import { falhar, finalizar, registrarCaso } from './_comum'

async function main(): Promise<void> {
  registrarCaso(
    'CATALOGO_BLOCOS tem 9 itens',
    CATALOGO_BLOCOS.length === 9,
    `encontrado ${CATALOGO_BLOCOS.length}`,
  )
  registrarCaso(
    'CompressionStream existe em globalThis',
    typeof (globalThis as { CompressionStream?: unknown }).CompressionStream === 'function',
  )
  registrarCaso(
    'DecompressionStream existe em globalThis',
    typeof (globalThis as { DecompressionStream?: unknown }).DecompressionStream === 'function',
  )
  finalizar('00-fumaca')
}

main().catch((erro: unknown) => {
  falhar('exceção não tratada', erro instanceof Error ? erro.stack ?? erro.message : String(erro))
  finalizar('00-fumaca')
})
