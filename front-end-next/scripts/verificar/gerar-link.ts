// Gera o parâmetro `r` de um Link_Compartilhavel com um bloco de cada um dos nove tipos,
// para o Teste_HTTP (tarefa 13.5). Imprime só o `r` na saída padrão; o tamanho da URL e
// os avisos vão para a saída de erro. Termina com código 1 se o Relatorio_Spec não for válido
// ou se a URL tiver 4.000 caracteres ou mais.
// Executar em front-end-next/:
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/gerar-link.ts <ano> <mes|null>
//
// Validates: Requirements 15.7
import {
  CATALOGO_BLOCOS,
  LIMITES,
  blocoInicial,
  relatorioInicial,
  validarRelatorioSpec,
  type RelatorioSpec,
} from '@/lib/relatorios'
import { codificarRelatorio } from '@/lib/relatoriosCodec'

const PREFIXO_URL = 'http://127.0.0.1:3000/relatorios/ver?r='

function sair(mensagem: string): never {
  console.error(mensagem)
  process.exit(1)
}

async function principal(): Promise<void> {
  const [anoTexto, mesTexto] = process.argv.slice(2)
  if (anoTexto === undefined || mesTexto === undefined) {
    sair('Uso: gerar-link.ts <ano> <mes|null>')
  }
  const ano = Number(anoTexto)
  const mes = mesTexto === 'null' ? null : Number(mesTexto)
  if (!Number.isInteger(ano)) sair(`Ano inválido: ${anoTexto}`)
  if (mes !== null && !Number.isInteger(mes)) sair(`Mês inválido: ${mesTexto}`)

  const base = relatorioInicial(ano)
  const spec: RelatorioSpec = {
    ...base,
    titulo: 'Relatório de verificação HTTP',
    recorte: { ano, mes, orgaos: [] },
    blocos: CATALOGO_BLOCOS.map((tipo) => blocoInicial(tipo)),
  }

  const validado = validarRelatorioSpec(spec)
  if (validado === null) sair('validarRelatorioSpec rejeitou o relatório gerado.')

  const r = await codificarRelatorio(validado)
  const tamanhoUrl = (PREFIXO_URL + r).length
  console.error(`blocos=${validado.blocos.length} r=${r.length} caracteres, URL=${tamanhoUrl} caracteres`)
  if (tamanhoUrl >= LIMITES.MAX_URL) sair(`URL com ${tamanhoUrl} caracteres; o limite é ${LIMITES.MAX_URL}.`)
  console.log(r)
}

principal().catch((erro: unknown) => {
  console.error(erro)
  process.exit(1)
})
