# Plano: Navegação estilo abas do Chrome

## Contexto

O cabeçalho atual (`src/components/Header.tsx`) exibe as quatro abas (Visão Executiva, Processo SEI, Fornecedores, Emendas) como botões simples com borda superior arredondada. Falta o visual de "aba do Chrome": as abas ficam assentadas sobre a borda inferior do header, com cantos arredondados apenas no topo, e a aba ativa parece "elevar" o conteúdo — sua borda inferior some, fundindo-se com a área de conteúdo abaixo.

## O que muda visualmente

| Característica | Atual | Chrome-like |
|---|---|---|
| Fundo da aba ativa | transparente | branco (igual ao `bg-canvas` abaixo) |
| Borda inferior da aba ativa | presente | ausente (funde com o conteúdo) |
| Cantos | `rounded-t-xl` | `rounded-t-lg` com pseudo-elementos para "orelhas" côncavas |
| Espaçamento entre abas | `gap-2` | sem gap (abas coladas) |
| Aba inativa hover | tint leve | fundo levemente acinzentado, borda sutil |
| Borda do header | `border-b border-brand` | linha completa que passa por baixo das abas inativas, interrompida na ativa |

## Abordagem recomendada

Usar a técnica clássica de CSS de "borda negativa": a nav fica com `border-b` e a aba ativa recebe `border-b-white` (ou `border-b-canvas`) com `mb-[-1px]` para cobrir a linha inferior do header. Os cantos côncavos externos do Chrome podem ser aproximados com `box-shadow` colorido ou pseudo-elementos — para simplicidade e manutenibilidade, usaremos apenas `border-radius` no topo + a técnica de borda negativa, que já dá 90% do efeito.

## Arquivo crítico

`src/components/Header.tsx` — único arquivo a modificar.

## Implementação detalhada

### 1. Header container

```tsx
<header className="sticky top-0 z-30 bg-white">
  {/* linha de borda fica no <nav>, não no <header> */}
```

Remover `border-b border-brand` do `<header>`. A borda será gerenciada pela `<nav>`.

### 2. Nav container

```tsx
<nav className="mx-auto flex max-w-[1440px] border-b border-brand px-6 lg:px-16" ...>
```

Adicionar `border-b border-brand` aqui, e remover o `gap-2`.

### 3. Aba ativa

```tsx
className={cn(
  'relative -mb-px rounded-t-lg border border-brand border-b-white bg-white px-5 py-2.5 font-archivo text-sm text-brand-ghost',
)}
```

- `-mb-px`: empurra a aba 1px para baixo, cobrindo a borda do nav
- `border-b-white`: borda inferior branca apaga a linha do nav naquele segmento
- `bg-white`: fundo branco da aba

### 4. Aba inativa

```tsx
className={cn(
  'rounded-t-lg px-5 py-2.5 font-archivo text-sm font-medium text-ink-soft',
  'hover:bg-slate-100 hover:text-ink transition-colors',
)}
```

Sem borda, fundo transparente, hover cinza claro.

## Verificação

1. Visualizar no preview: as abas devem parecer "encaixadas" na linha divisória do header
2. Aba ativa deve ter fundo branco e sem separação visual com o conteúdo abaixo
3. Clicar entre abas e confirmar que a transição funciona corretamente
4. Testar em tela estreita (mobile) que as abas não transbordam
