// Helpers mínimos para os scripts de verificação das propriedades do design.
// Sem framework de teste: cada script conta casos, lista as falhas e termina com
// código diferente de zero se houve alguma.

let total = 0
const falhas: string[] = []

/** Registra um caso. Se `condicao` for falsa, guarda a falha com a descrição. */
export function registrarCaso(descricao: string, condicao: boolean, detalhe?: string): void {
  total += 1
  if (!condicao) {
    falhas.push(detalhe ? `${descricao} -> ${detalhe}` : descricao)
  }
}

/** Registra uma falha incondicional (conta como um caso). */
export function falhar(descricao: string, detalhe?: string): void {
  registrarCaso(descricao, false, detalhe)
}

/** Imprime o total e as falhas; termina o processo com código 1 se houve falha. */
export function finalizar(nome = 'verificação'): void {
  console.log(`${nome}: ${total} caso(s), ${falhas.length} falha(s)`)
  for (const f of falhas) {
    console.error(`  FALHA: ${f}`)
  }
  process.exit(falhas.length === 0 ? 0 : 1)
}
