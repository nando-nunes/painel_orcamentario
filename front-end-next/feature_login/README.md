# feature_login

Código de autenticação, perfil e organização retirado do painel e guardado aqui para uso futuro.
Esta pasta não está ligada ao app: as rotas de `app/` daqui não são servidas pelo Next, porque ficam fora de `./app`.

Conteúdo:
- `lib/AuthContext.tsx`: `AuthProvider` e `useAuth` (modo desenvolvimento, usuário fixo com papel `admin`).
- `lib/api.auth.ts`: funções de membros, convites, organização e sessões (ainda stubs).
- `components/Can.tsx`: renderiza o conteúdo conforme o papel do usuário.
- `components/OrgSwitcher.tsx`: seletor de organização e botão Sair.
- `features/Perfil.tsx` e `features/Organizacao.tsx`: telas de perfil e de organização.
- `app/perfil/page.tsx` e `app/admin/organizacao/page.tsx`: as duas rotas.

Para reativar:
1. Mover `app/perfil` para `app/(dashboard)/perfil` e `app/admin/organizacao` para `app/(dashboard)/admin/organizacao`.
2. Envolver o conteúdo de `app/providers.tsx` com `<AuthProvider>`.
3. Em `components/Header.tsx`, voltar o `<OrgSwitcher />`, o link `/perfil`, a aba `organizacao` (com `TabKey` incluindo `'organizacao' | 'perfil'`) e o `<Can roles={['admin']}>` em volta de `ADMIN_TABS`.
4. Voltar o `<Can>` nas páginas `admin/etl` e `admin/cadastros` e nos dois botões de remover em `features/Contratos.tsx` (excluir contrato e remover aditamento).
5. Quando o sistema hospedeiro definir a autenticação (o `lib/api.ts` cita Entra ID), trocar o usuário fixo do `AuthContext` pela identidade real.

Os tipos `Neon*` continuam em `data/schema.ts`.
