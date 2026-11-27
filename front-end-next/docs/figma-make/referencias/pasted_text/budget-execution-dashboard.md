{
  "dashboard_name": "Painel de Execução Orçamentária",
  "global_best_practices": [
    {
      "category": "Performance e Arquitetura",
      "actions": [
        "Implementar Code Splitting e Lazy Loading para carregar os componentes de cada página apenas quando acessados.",
        "Utilizar bibliotecas de gerenciamento de estado e cache (ex: React Query, SWR) para evitar re-fetches desnecessários e manter dados atualizados em background.",
        "Adotar uma arquitetura baseada em Atomic Design, padronizando componentes reutilizáveis (botões, inputs, cards) e Design Tokens (variáveis do Figma) para consistência visual."
      ]
    },
    {
      "category": "UX e Acessibilidade",
      "actions": [
        "Garantir conformidade com as diretrizes WCAG 2.1 (contraste de cores adequado, suporte a navegação por teclado e atributos ARIA em componentes complexos).",
        "Substituir spinners de carregamento tradicionais por Skeleton Screens, reduzindo a percepção de tempo de espera (Lazy Loading Aparente).",
        "Fornecer feedback visual imediato (Microinterações e Toast Notifications) para ações de sucesso, erro ou carregamento de dados."
      ]
    }
  ],
  "pages": [
    {
      "name": "Visão Executiva",
      "description": "Valores gerais da execução orçamentária e detalhes de dotações por temática/projeto.",
      "verification_checklist": [
        "A hierarquia visual destaca os KPIs primários (Total Empenhado, Liquidado, Pago) no topo da página (Above the fold)?",
        "Os gráficos complexos mantêm a legibilidade quando a tela é redimensionada para resoluções menores?",
        "As tipografias que exibem valores monetários utilizam fontes tabulares (tabular-nums) para garantir o alinhamento perfeito dos dígitos?"
      ],
      "advanced_improvements": [
        "Implementar navegação de 'Drill-down' interativa: ao clicar em uma temática no gráfico, a interface expande dinamicamente exibindo os projetos-atividade correspondentes sem mudar de página.",
        "Utilizar renderização baseada em Canvas (via bibliotecas como Apache ECharts) em vez de SVG puro, caso o volume de dados cruzados seja muito alto, evitando travamentos no DOM.",
        "Adicionar tooltips customizados avançados nos gráficos, exibindo não apenas o valor isolado, mas a representação percentual em relação ao orçamento total no hover."
      ]
    },
    {
      "name": "Processo SEI",
      "description": "Pesquisa e localização de processos específicos.",
      "verification_checklist": [
        "O campo de busca possui máscaras (input masks) para forçar o padrão numérico do SEI, prevenindo erros de formatação?",
        "Existem 'Empty States' (estados vazios) ilustrados e amigáveis orientando o usuário caso a pesquisa não retorne resultados?",
        "O layout lida adequadamente com nomes ou descrições de processos excessivamente longos (uso de text-overflow: ellipsis)?"
      ],
      "advanced_improvements": [
        "Aplicar a técnica de 'Debounce' (atraso de resposta na digitação, ex: 300ms) no input de pesquisa para otimizar chamadas à API do backend.",
        "Implementar busca preditiva (Autocomplete) que sugere números de processos recentes ou correspondências parciais antes mesmo de o usuário pressionar Enter.",
        "Ao selecionar um processo, abrir os detalhes em um painel lateral deslizante (Slide-over/Drawer) em vez de uma nova aba, mantendo o contexto da pesquisa original."
      ]
    },
    {
      "name": "Fornecedores",
      "description": "Informações financeiras e contratos relacionados a credores.",
      "verification_checklist": [
        "A tabela principal suporta ordenação em múltiplas colunas (ex: ordenar por maior valor pago e, secundariamente, por ordem alfabética)?",
        "A transição de dados entre a visão 'Todos os Fornecedores' e 'Fornecedor Específico' é fluida?",
        "A formatação da moeda e das datas está utilizando a API nativa de internacionalização do navegador (Intl.NumberFormat)?"
      ],
      "advanced_improvements": [
        "Implementar Virtualização de Listas (ex: @tanstack/react-virtual) para Data Grids. Isso permite renderizar tabelas com milhares de credores em 60fps sem travar o navegador.",
        "Adicionar 'Micro-visualizações' dentro da própria tabela: barras de progresso inline na célula comparando a proporção de valor Empenhado vs Liquidado vs Pago.",
        "Disponibilizar exportação de dados granulares (CSV/XLSX) processada via Web Workers, garantindo que a interface não congele durante a geração do arquivo."
      ]
    },
    {
      "name": "Emendas",
      "description": "Acompanhamento de emendas parlamentares e seus respectivos projetos/atividades.",
      "verification_checklist": [
        "É possível identificar de forma imediata quais parlamentares concentram o maior volume financeiro ou quantitativo de emendas?",
        "Os filtros de cruzamento de dados (Parlamentar + Projeto) são intuitivos e indicam claramente quando estão ativos?",
        "Há clareza na distinção visual entre emendas já aprovadas, em tramitação ou executadas?"
      ],
      "advanced_improvements": [
        "Desenvolver um painel de Filtros Facetados (Faceted Search), permitindo a seleção múltipla de parlamentares, status e projetos de forma simultânea e dinâmica.",
        "Implementar visualizações interativas de agrupamento, como 'Treemaps' ou 'Bubble Charts', para demonstrar o peso e a distribuição orçamentária de cada parlamentar no cenário total.",
        "Adicionar sincronização de estado na URL (URL Syncing) para os filtros aplicados. Isso permite que um gestor copie o link do dashboard filtrado e compartilhe a visão exata com outros membros da equipe."
      ]
    }
  ]
}