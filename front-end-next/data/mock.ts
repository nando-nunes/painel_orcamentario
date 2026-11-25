/* Static data extracted from the Figma design ---------------------------- */
import { buildDotacoesTree, buildKpis, buildProcessos, buildFornecedores } from '../lib/mappers'
export const kpis = buildKpis()

export type Dotacao = {
  descricao: string
  tema: string
  temaLabel: string
  codigo: string
  orcado: string
  empenhado: string
  pct: number
  saldo: string
  status: 'danger' | 'ok' | 'warn'
  children?: { descricao: string; codigo: string; orcado: string; empenhado: string; pct: number; saldo: string; status: 'ok' | 'warn' }[]
}

export const dotacoes: Dotacao[] = buildDotacoesTree()

export const barData = Array.from({ length: 12 }, (_, i) => ({
  label: ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'][i],
  a: 40 + Math.round(Math.abs(Math.sin(i)) * 55),
  b: 25 + Math.round(Math.abs(Math.cos(i)) * 45),
}))

/* Processo SEI ------------------------------------------------------------ */
export type ProcessoSei = {
  numero: string
  orgao: string
  unidade: string
  fornecedor: string
  objeto: string
  politica: string
}

/* Catálogo usado para busca preditiva (autocomplete) no consulta de processos */
export const processosSei: ProcessoSei[] = buildProcessos()

export const notasEmpenho = [
  { cod: '38062', data: '31/08/2026', proj: 'ADM', emp: 'R$ 800.000,00', liq: 'R$ 800.000,00', pago: 'R$ 800.000,00', sit: 'Pago Total', tone: 'green' as const },
  { cod: '38063', data: '31/08/2026', proj: 'ADM', emp: 'R$ 600.000,00', liq: 'R$ 600.000,00', pago: 'R$ 400.000,00', sit: 'Pago Parcial', tone: 'amber' as const },
  { cod: '28797', data: '31/08/2026', proj: 'CPM - Equipamentos', emp: 'R$ 500.000,00', liq: 'R$ 500.000,00', pago: 'R$ 0,00', sit: 'Liquidado', tone: 'blue' as const },
  { cod: '28794', data: '31/08/2026', proj: 'CPM - Equipamentos', emp: 'R$ 350.000,00', liq: 'R$ 0,00', pago: 'R$ 0,00', sit: 'Apenas Empenhado', tone: 'blue' as const },
  { cod: '28797', data: '31/08/2026', proj: 'CPM - Equipamentos', emp: 'R$ 200.000,00', liq: 'R$ 0,00', pago: 'R$ 0,00', sit: 'Apenas Empenhado', tone: 'blue' as const },
  { cod: '28797', data: '31/08/2026', proj: 'CPM - Equipamentos', emp: 'R$ 500.000,00', liq: 'R$ 500.000,00', pago: 'R$ 0,00', sit: 'Liquidado', tone: 'blue' as const },
]

/* Fornecedores ------------------------------------------------------------ */
export const fornecedores = [
  { nome: 'TechServ Informática S.A.', cnpj: '98.765.432/0001-55' },
  { nome: 'TechSecurity Sistemas de Defesa Ltda', cnpj: '45.111.222/0001-99' },
  { nome: 'TechGlobal Serviços Terceirizados', cnpj: '21.999.888/0001-77' },
]

export const fornecedoresDashboard = buildFornecedores()

export const modalidades = [
  { label: 'Pregão Eletrônico', value: 8.3, display: 'R$ 8,3M', pct: '45%', color: '#1e3a8a' },
  { label: 'Inexigibilidade', value: 4.0, display: 'R$ 4,0M', pct: '22%', color: '#3b82f6' },
  { label: 'Dispensa', value: 3.3, display: 'R$ 3,3M', pct: '18%', color: '#8b5cf6' },
  { label: 'Adesão a Ata', value: 2.7, display: 'R$ 2,7M', pct: '15%', color: '#f59e0b' },
]

export const empenhosOrgao = [
  { label: 'Min. da Saúde', value: 8.5, display: 'R$ 8,50M' },
  { label: 'Min. da Educação', value: 4.1, display: 'R$ 4,10M' },
  { label: 'Min. da Defesa', value: 2.75, display: 'R$ 2,75M' },
  { label: 'Min. Meio Ambiente', value: 1.8, display: 'R$ 1,80M' },
  { label: 'Outros', value: 1.3, display: 'R$ 1,30M' },
]

export const contratos = [
  { n: '2024/0089', orgao: 'Min. da Saúde', objeto: 'Serviço de manutenção de servidores locais e suporte técnico', valor: 'R$ 4.500.000,00', vig: '12/03/25', status: 'Vigente', tone: 'green' as const },
  { n: '2023/0411', orgao: 'Min. da Educação', objeto: 'Aquisição de licenças de software acadêmico para federais', valor: 'R$ 3.820.000,00', vig: '30/11/24', status: 'Vigente', tone: 'green' as const },
  { n: '2022/0115', orgao: 'Min. da Defesa', objeto: 'Instalação de rede de telecomunicações de alta segurança', valor: 'R$ 5.100.000,00', vig: '14/08/24', status: 'Finalizado', tone: 'blue' as const },
  { n: '2024/0022', orgao: 'Min. Ciência & Tec.', objeto: 'Serviços especializados de processamento de dados', valor: 'R$ 2.430.000,00', vig: '05/02/25', status: 'Em análise', tone: 'amber' as const },
  { n: '2021/0512', orgao: 'Min. Meio Ambiente', objeto: 'Consultoria e suporte em monitoramento por satélite', valor: 'R$ 1.800.000,00', vig: '21/12/23', status: 'Encerrado', tone: 'slate' as const },
]

/* Emendas ----------------------------------------------------------------- */
export const emendasConsolidado = [
  { cod: '4318', pol: 'Construção de Unidades Básicas de Saúde (UBS)', atual: 'R$ 66.500.000,00', emp: 'R$ 52.330.000,00', pago: 'R$ 38.100.000,00', pct: 97 },
  { cod: '2105', pol: 'Expansão da Rede de Atenção Psicossocial', atual: 'R$ 28.400.000,00', emp: 'R$ 19.880.000,00', pago: 'R$ 14.200.000,00', pct: 85 },
  { cod: '3742', pol: 'Programa Nacional de Alimentação Escolar', atual: 'R$ 31.200.000,00', emp: 'R$ 24.960.000,00', pago: 'R$ 18.720.000,00', pct: 80 },
  { cod: '1587', pol: 'Infraestrutura Rodoviária Federal', atual: 'R$ 42.800.000,00', emp: 'R$ 28.490.000,00', pago: 'R$ 21.400.000,00', pct: 67 },
  { cod: '5031', pol: 'Saneamento Básico em Municípios Prioritários', atual: 'R$ 18.600.000,00', emp: 'R$ 13.020.000,00', pago: 'R$ 9.300.000,00', pct: 70 },
  { cod: '0894', pol: 'Programa de Aquisição de Alimentos (PAA)', atual: 'R$ 12.500.000,00', emp: 'R$ 10.000.000,00', pago: 'R$ 8.750.000,00', pct: 80 },
  { cod: '6210', pol: 'Modernização de Hospitais Universitários', atual: 'R$ 24.000.000,00', emp: 'R$ 16.800.000,00', pago: 'R$ 9.600.000,00', pct: 70 },
  { cod: '7463', pol: 'Programa Minha Casa Minha Vida - Faixa 1', atual: 'R$ 19.500.000,00', emp: 'R$ 13.650.000,00', pago: 'R$ 7.800.000,00', pct: 70 },
  { cod: '2890', pol: 'Fortalecimento da Defesa Agropecuária', atual: 'R$ 8.200.000,00', emp: 'R$ 5.740.000,00', pago: 'R$ 4.100.000,00', pct: 70 },
  { cod: '4056', pol: 'Programa Bolsa Família - Gestão Descentralizada', atual: 'R$ 15.300.000,00', emp: 'R$ 6.120.000,00', pago: 'R$ 4.590.000,00', pct: 40 },
  { cod: '1123', pol: 'Apoio à Educação Básica - FUNDEB', atual: 'R$ 9.800.000,00', emp: 'R$ 4.900.000,00', pago: 'R$ 3.920.000,00', pct: 50 },
  { cod: '8501', pol: 'Programa de Cisternas no Semiárido', atual: 'R$ 7.700.000,00', emp: 'R$ 2.450.000,00', pago: 'R$ 2.380.000,00', pct: 32 },
]

export const emendaTimeline = [
  { titulo: 'Dotação Autorizada', data: 'Data: 15/03/2024', valor: 'R$ 84.500.000,00', state: 'done' as const },
  { titulo: 'Empenho Realizado', data: 'Data: 22/04/2024', valor: 'R$ 82.200.000,00', state: 'done' as const },
  { titulo: 'Liquidação', data: 'Data: 10/07/2024', valor: 'R$ 65.300.000,00', state: 'active' as const },
  { titulo: 'Pagamento', data: 'Estimado: Nov/2024', valor: 'R$ 58.100.000,00', state: 'todo' as const },
  { titulo: 'Prestação de Contas', data: 'Estimado: Dez/2024', valor: '', state: 'todo' as const },
]

export const emendaNotas = [
  { cod: '55344', data: '12/03/2024', emp: 'R$ 800.000,00', liq: 'R$ 800.000,00', pago: 'R$ 800.000,00', sit: 'Pago Total', tone: 'green' as const },
  { cod: '52411', data: '28/04/2024', emp: 'R$ 600.000,00', liq: 'R$ 600.000,00', pago: 'R$ 400.000,00', sit: 'Pago Parcial', tone: 'blue' as const },
  { cod: '52648', data: '15/06/2024', emp: 'R$ 500.000,00', liq: 'R$ 490.000,00', pago: 'R$ 0,00', sit: 'Liquidado', tone: 'green' as const },
  { cod: '13256', data: '05/08/2024', emp: 'R$ 350.000,00', liq: 'R$ 0,00', pago: 'R$ 0,00', sit: 'Apenas Empenhado', tone: 'amber' as const },
  { cod: '20189', data: '21/09/2024', emp: 'R$ 200.000,00', liq: 'R$ 0,00', pago: 'R$ 0,00', sit: 'Em processamento', tone: 'slate' as const },
]

/* Emendas recebidas ------------------------------------------------------- */
export const recebidasKpis = [
  { label: 'Total Recebido', value: 'R$ 32.800.000,00', sub: '100%', subLabel: 'valor consolidado' },
  { label: 'Empenhado', value: 'R$ 28.150.000,00', sub: '85,8%', subLabel: 'do total recebido' },
  { label: 'Liquidado', value: 'R$ 21.400.000,00', sub: '65,2%', subLabel: 'do total recebido' },
  { label: 'Pago', value: 'R$ 17.220.000,00', sub: '52,5%', subLabel: 'do total recebido' },
  { label: 'Saldo a Executar', value: 'R$ 4.650.000,00', sub: '14,2%', subLabel: 'saldo restante' },
]

export const parlamentares = [
  {
    nome: 'Dep. Ana Oliveira', partido: 'PSB', temas: ['Saúde', 'Cultura'], execucao: 78,
    linhas: [
      { orgao: 'SMS', coord: 'CPPI - Pessoa Idosa', proj: 'Programa Nacional de Imunização', cod: '21.301.200', orcado: 'R$ 8.000.000,00', emp: 'R$ 7.200.000,00', pago: 'R$ 6.600.000,00', pct: 90, saldo: 'R$ 800.000,00', status: 'ok' as const },
      { orgao: 'SMC', coord: 'EDH - Educação em Direitos Humanos', proj: 'Revitalização de Centros Culturais', cod: '13.482.310', orcado: 'R$ 4.000.000,00', emp: 'R$ 2.640.000,00', pago: 'R$ 2.100.000,00', pct: 66, saldo: 'R$ 1.360.000,00', status: 'warn' as const },
    ],
  },
  {
    nome: 'Dep. Marcos Lima', partido: 'PSB', temas: ['Educação'], execucao: 71,
    linhas: [
      { orgao: 'SME', coord: 'CPCA - Criança e Adolescente', proj: 'Ampliação de Creches Municipais', cod: '12.365.410', orcado: 'R$ 5.000.000,00', emp: 'R$ 3.550.000,00', pago: 'R$ 2.700.000,00', pct: 71, saldo: 'R$ 1.450.000,00', status: 'ok' as const },
    ],
  },
  {
    nome: 'Sen. Pedro Almeida', partido: 'MDB', temas: ['Infraestrutura'], execucao: 62,
    linhas: [
      { orgao: 'SMS', coord: 'CPPI - Pessoa Idosa', proj: 'Modernização de Equipamentos Hospitalares', cod: '10.302.150', orcado: 'R$ 4.800.000,00', emp: 'R$ 2.976.000,00', pago: 'R$ 2.200.000,00', pct: 62, saldo: 'R$ 1.824.000,00', status: 'warn' as const },
    ],
  },
  {
    nome: 'Dep. Luciana Ferreira', partido: 'PT', temas: ['Assistência Social'], execucao: 55,
    linhas: [
      { orgao: 'SMADS', coord: 'CPPSR - População em Situação de Rua', proj: 'Fortalecimento da Rede SUAS Municipal', cod: '08.244.310', orcado: 'R$ 4.000.000,00', emp: 'R$ 2.200.000,00', pago: 'R$ 1.400.000,00', pct: 55, saldo: 'R$ 1.800.000,00', status: 'warn' as const },
    ],
  },
  {
    nome: 'Dep. Rafael Souza', partido: 'PT', temas: ['Saúde'], execucao: 83,
    linhas: [
      { orgao: 'SMS', coord: 'CPM - Mulheres', proj: 'Atenção Básica em Saúde da Família', cod: '10.301.220', orcado: 'R$ 7.000.000,00', emp: 'R$ 5.810.000,00', pago: 'R$ 4.300.000,00', pct: 83, saldo: 'R$ 1.190.000,00', status: 'ok' as const },
    ],
  },
]

export const mosaico = [
  { label: 'EDH - Educação em Direitos Humanos', value: 'R$ 12.500.000,00', size: 'lg', tone: 0 },
  { label: 'SESANA - Segurança Alimentar', value: 'R$ 7.200.000,00', size: 'md', tone: 1 },
  { label: 'CPCA - Crianças e Adolescentes', value: 'R$ 5.800.000,00', size: 'md', tone: 2 },
  { label: 'CPPI - Idoso', value: 'R$ 4.100.000,00', size: 'md', tone: 3 },
  { label: 'CPJ - Juventude', value: 'R$ 2.000.000,00', size: 'md', tone: 4 },
  { label: 'CPPSR - População em Situação de Rua', value: 'R$ 1.200.000,00', size: 'sm', tone: 5 },
  { label: 'CPM - Mulheres', value: 'R$ 1.000.000,00', size: 'sm', tone: 6 },
]

/* Contratos (cadastro completo) ------------------------------------------- */
export type Aditamento = {
  /* índice de reajuste anual aplicado, em % */
  indice: number
}

export type ContratoCadastrado = {
  id: string
  /* Identificação e classificação */
  coordenacao: string
  tipo: string
  categoria: string
  processo: string
  dotacao: string
  numeroElemento: string
  elementoDespesa: string
  /* Dados do contrato */
  fornecedor: string
  cnpj: string
  contrato: string
  prazoMeses: number
  produto: string
  dataAssinatura: string /* dd/mm/aaaa */
  contratoExiste: 'Existe' | 'Sem contrato' | 'Em licitação'
  dataVigencia: string
  /* Valores (em reais) */
  valorAssinado: number
  /* Reajuste e aditamentos */
  aditamentos: Aditamento[]
  /* Objeto e observação */
  objeto: string
  observacao: string
}

export const CONTRATO_COORDENACOES = [
  'CT', 'CPM', 'ADM', 'CMB', 'SESANA', 'CPIR', 'CPLGBTI', 'DTIC', 'CPCA',
  'CPPSR', 'ODH', 'CPDDH', 'CPJ', 'COPIND', 'CPIPTD', 'EDH', 'ADM/DTIC',
  'CENTRO PÚBLICO', 'CPM/CMB', 'CPPI', 'Egressos', 'FAASP',
]

export const contratosCadastrados: ContratoCadastrado[] = [
  {
    id: 'ct-lang',
    coordenacao: 'ADM',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2025/0005906-2',
    dotacao: '34.00.14.122.3024.2100.33903900.00.1.50',
    numeroElemento: '33903900',
    elementoDespesa: 'Motofrete',
    fornecedor: 'LANG SERVIÇOS LTDA',
    cnpj: '',
    contrato: '175/SMDHC/2025',
    prazoMeses: 12,
    produto: 'Motofrete',
    dataAssinatura: '04/08/2025',
    contratoExiste: 'Existe',
    dataVigencia: '',
    valorAssinado: 360000,
    aditamentos: [{ indice: 5.35 }, { indice: 3.25 }],
    objeto: 'Serviços de motofrete para entrega e coleta de pequenas cargas',
    observacao: 'Contrato encerrado.',
  },
  {
    id: 'ct-jk',
    coordenacao: 'SESANA',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2025/0003395-0',
    dotacao: '34.00.14.422.3013.6169.33903900.00.1.50',
    numeroElemento: '33903900',
    elementoDespesa: 'Locação de veículos',
    fornecedor: 'JK TRANSPORTES, LOCAÇÕES E SERVIÇOS LTDA',
    cnpj: '12.345.678/0001-90',
    contrato: '300/SMDHC/2025',
    prazoMeses: 12,
    produto: 'Locação de veículos',
    dataAssinatura: '03/12/2024',
    contratoExiste: 'Existe',
    dataVigencia: '03/12/2026',
    valorAssinado: 111466.67,
    aditamentos: [{ indice: 4.62 }],
    objeto: 'Locação de veículos para transporte de equipes de campo da SESANA',
    observacao: '',
  },
  {
    id: 'ct-localiza',
    coordenacao: 'ADM',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2022/0007992-0',
    dotacao: '34.00.14.122.3024.2100.33903900.00.1.50',
    numeroElemento: '33903900',
    elementoDespesa: 'Locação de veículos',
    fornecedor: 'LOCALIZA VEÍCULOS ESPECIAIS S.A',
    cnpj: '16.670.085/0001-55',
    contrato: '325/SMDHC/2022',
    prazoMeses: 24,
    produto: 'Locação de frota',
    dataAssinatura: '15/09/2022',
    contratoExiste: 'Existe',
    dataVigencia: '',
    valorAssinado: 156457.08,
    aditamentos: [{ indice: 6.1 }, { indice: 4.4 }],
    objeto: 'Locação de frota de veículos para a administração central',
    observacao: '',
  },
  {
    id: 'ct-3corp',
    coordenacao: 'ADM',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2024/0002608-1',
    dotacao: '34.00.14.126.3011.2171.33904000.00.1.50',
    numeroElemento: '33904000',
    elementoDespesa: 'Serviços de tecnologia',
    fornecedor: '3CORP TECHNOLOGY INFRA. DE TELECOM LTDA',
    cnpj: '09.088.610/0001-83',
    contrato: '437/SMDHC/2024',
    prazoMeses: 12,
    produto: 'Links de comunicação de dados',
    dataAssinatura: '12/12/2024',
    contratoExiste: 'Existe',
    dataVigencia: '12/12/2026',
    valorAssinado: 36703.2,
    aditamentos: [{ indice: 3.9 }],
    objeto: 'Fornecimento de links dedicados de comunicação de dados',
    observacao: '',
  },
  {
    id: 'ct-sagaz',
    coordenacao: 'ADM',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2021/0002331-1',
    dotacao: '34.00.14.126.3011.2171.33904000.00.1.50',
    numeroElemento: '33904000',
    elementoDespesa: 'Serviços de tecnologia',
    fornecedor: 'SAGAZ SERV DE TECNOLOGIA',
    cnpj: '28.911.442/0001-10',
    contrato: '350/SMDHC/2021',
    prazoMeses: 24,
    produto: 'Sustentação de sistemas',
    dataAssinatura: '15/12/2021',
    contratoExiste: 'Existe',
    dataVigencia: '15/12/2026',
    valorAssinado: 458449.43,
    aditamentos: [{ indice: 5.8 }, { indice: 4.1 }, { indice: 3.6 }],
    objeto: 'Serviços especializados de sustentação e desenvolvimento de sistemas',
    observacao: '',
  },
  {
    id: 'ct-transquerqui',
    coordenacao: 'ADM',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2020/0003431-1',
    dotacao: '34.00.14.122.3024.2100.33903900.00.1.50',
    numeroElemento: '33903900',
    elementoDespesa: 'Transporte',
    fornecedor: 'TRANSQUERQUI LTDA',
    cnpj: '61.204.101/0001-40',
    contrato: '074/SMDHC/2020',
    prazoMeses: 24,
    produto: 'Transporte',
    dataAssinatura: '24/11/2020',
    contratoExiste: 'Existe',
    dataVigencia: '24/11/2026',
    valorAssinado: 154560,
    aditamentos: [{ indice: 5.2 }, { indice: 4.0 }],
    objeto: 'Serviços de transporte de materiais e documentos entre unidades',
    observacao: '',
  },
  {
    id: 'ct-paineiras',
    coordenacao: 'SESANA',
    tipo: 'Contrato',
    categoria: 'Contratos vigentes',
    processo: '6074.2023/0002763-9',
    dotacao: '34.00.14.422.3013.6169.33903700.00.1.50',
    numeroElemento: '33903700',
    elementoDespesa: 'Limpeza e conservação',
    fornecedor: 'PAINEIRAS LIMPEZA E SERVIÇOS GERAIS LTDA.',
    cnpj: '46.518.804/0001-16',
    contrato: '314/SMDHC/2023',
    prazoMeses: 12,
    produto: 'Limpeza e conservação',
    dataAssinatura: '23/10/2023',
    contratoExiste: 'Existe',
    dataVigencia: '23/10/2026',
    valorAssinado: 118010.24,
    aditamentos: [{ indice: 4.9 }],
    objeto: 'Serviços de limpeza, asseio e conservação predial das unidades',
    observacao: '',
  },
  {
    id: 'ct-lic-adm',
    coordenacao: 'ADM',
    tipo: 'Aquisição',
    categoria: 'Em licitação',
    processo: '6074.2026/0002284-5',
    dotacao: '',
    numeroElemento: '',
    elementoDespesa: '',
    fornecedor: 'Em licitação',
    cnpj: '',
    contrato: 'Sem contrato',
    prazoMeses: 0,
    produto: '',
    dataAssinatura: '',
    contratoExiste: 'Em licitação',
    dataVigencia: '',
    valorAssinado: 53250,
    aditamentos: [],
    objeto: 'Aquisição de materiais de escritório para a administração',
    observacao: '',
  },
]
