// Requirement 16: detecção de CPF em textos livres (`contemCpf` e `camposComCpf`).
// Exemplos concretos, sem propriedade.
// Executar em front-end-next/:
//   node --import ./scripts/verificar/registrar.mjs scripts/verificar/ex16-cpf.ts
//
// Decisão registrada (ver `lib/relatorios.ts`): "11 dígitos seguidos" é `/\d{11}/`, sem lookarounds.
// Logo, números de 12 ou mais dígitos e um CNPJ sem pontuação (14 dígitos) SÃO bloqueados (falso
// positivo documentado no design, por segurança LGPD). 10 dígitos e CNPJ pontuado NÃO são.
//
// Validates: Requirements 16.1, 16.2, 16.3, 16.4

import { camposComCpf, contemCpf } from '@/lib/relatorios'
import type { Bloco, RelatorioSpec } from '@/lib/relatorios'
import { finalizar, registrarCaso } from './_comum'

function verdadeiro(descricao: string, texto: string): void {
  registrarCaso(`bloqueia: ${descricao}`, contemCpf(texto) === true, `contemCpf(${JSON.stringify(texto)}) devolveu false`)
}

function falso(descricao: string, texto: string): void {
  registrarCaso(`não bloqueia: ${descricao}`, contemCpf(texto) === false, `contemCpf(${JSON.stringify(texto)}) devolveu true`)
}

// contemCpf: casos que bloqueiam
verdadeiro('11 dígitos', '12345678901')
verdadeiro('CPF pontuado', '123.456.789-01')
verdadeiro('11 dígitos no meio de texto', 'Fornecedor 12345678901 recebeu o pagamento')
verdadeiro('CPF pontuado no meio de texto', 'Beneficiário: 123.456.789-01, conforme processo')
verdadeiro('11 dígitos entre pontuação', 'CPF: 12345678901.')
verdadeiro('mistura: número curto e depois CPF', 'Processo 2024 e CPF 123.456.789-01')
verdadeiro('12 dígitos (falso positivo documentado)', '123456789012')
verdadeiro('10 e 12 dígitos separados por espaço', '1234567890 123456789012')
verdadeiro('CNPJ sem pontuação, 14 dígitos (falso positivo documentado)', '12345678000190')

// contemCpf: casos que não bloqueiam
falso('texto vazio', '')
falso('10 dígitos', '1234567890')
falso('CPF incompleto 123.456.789', '123.456.789')
falso('texto sem números', 'Execução orçamentária do exercício, sem números.')
falso('valor monetário', 'R$ 800.000.000,00')
falso('CNPJ pontuado', '12.345.678/0001-90')
falso('CNPJ pontuado no meio de texto', 'Fornecedor 12.345.678/0001-90 foi o maior')

// camposComCpf
const CPF = '123.456.789-01'

function spec(parcial: Partial<RelatorioSpec>): RelatorioSpec {
  return {
    v: 1,
    titulo: 'Relatório',
    subtitulo: '',
    recorte: { ano: 2025, mes: null, orgaos: [] },
    blocos: [],
    ...parcial,
  }
}

function textoAnalise(titulo: string, texto: string): Bloco {
  return { tipo: 'texto_analise', titulo, texto }
}

function campos(descricao: string, s: RelatorioSpec, esperado: string[]): void {
  const obtido = camposComCpf(s)
  registrarCaso(`camposComCpf: ${descricao}`, JSON.stringify(obtido) === JSON.stringify(esperado), `obtido ${JSON.stringify(obtido)}`)
}

campos('spec sem CPF', spec({ blocos: [textoAnalise('Análise', 'Texto sem números')] }), [])
campos('spec sem blocos de texto', spec({ blocos: [{ tipo: 'resumo_executivo' }, { tipo: 'mapa_pas' }] }), [])
campos('só o título', spec({ titulo: `Relatório ${CPF}` }), ['Título do relatório'])
campos('só o subtítulo', spec({ subtitulo: '12345678901' }), ['Subtítulo do relatório'])
campos('só o título do bloco', spec({ blocos: [textoAnalise(CPF, 'ok')] }), ['Título do bloco 1'])
campos('só o texto do bloco', spec({ blocos: [textoAnalise('ok', `ver ${CPF}`)] }), ['Texto do bloco 1'])
campos(
  'os quatro campos, com a posição do bloco na lista',
  spec({
    titulo: CPF,
    subtitulo: '12345678901',
    blocos: [{ tipo: 'resumo_executivo' }, textoAnalise(CPF, '12345678901')],
  }),
  ['Título do relatório', 'Subtítulo do relatório', 'Título do bloco 2', 'Texto do bloco 2'],
)
campos(
  'vários blocos de texto, só os afetados',
  spec({ blocos: [textoAnalise('a', 'b'), textoAnalise('c', CPF), textoAnalise(CPF, 'd')] }),
  ['Texto do bloco 2', 'Título do bloco 3'],
)
campos(
  'CNPJ pontuado nos quatro campos não é bloqueado',
  spec({
    titulo: '12.345.678/0001-90',
    subtitulo: '12.345.678/0001-90',
    blocos: [textoAnalise('12.345.678/0001-90', '12.345.678/0001-90')],
  }),
  [],
)
campos(
  'CNPJ sem pontuação (14 dígitos) é bloqueado nos quatro campos',
  spec({
    titulo: '12345678000190',
    subtitulo: '12345678000190',
    blocos: [textoAnalise('12345678000190', '12345678000190')],
  }),
  ['Título do relatório', 'Subtítulo do relatório', 'Título do bloco 1', 'Texto do bloco 1'],
)

finalizar('ex16-cpf')
