'use client'

import { createContext, useContext, type ReactNode } from 'react'

export type NeonUser = {
  id: string
  name: string
  email: string
  emailVerified: boolean
  image: string | null
  role: string
  banned: boolean
}

export type NeonOrganization = {
  id: string
  name: string
  slug: string
  logo: string | null
  metadata: string | null
}

export type NeonSession = {
  id: string
  token: string
  userId: string
  expiresAt: string
  activeOrganizationId: string
}

export type AuthState = {
  user: NeonUser | null
  organization: NeonOrganization | null
  organizations: NeonOrganization[]
  session: NeonSession | null
}

export type LoginData = Partial<AuthState> & { token?: string }

type AuthContextValue = AuthState & {
  login: (data: LoginData) => void
  logout: () => void
  switchOrganization: (organizationId: string) => void
}

const DEV_USER: NeonUser = {
  id: 'dev-user-1',
  name: 'Desenvolvedor',
  email: 'dev@smdhc.sp.gov.br',
  emailVerified: true,
  image: null,
  role: 'admin',
  banned: false,
}

const DEV_ORGS: NeonOrganization[] = [
  { id: 'dev-org-1', name: 'SMDHC', slug: 'smdhc', logo: null, metadata: null },
  { id: 'dev-org-2', name: 'FAASP', slug: 'faasp', logo: null, metadata: null },
  { id: 'dev-org-3', name: 'FMID', slug: 'fmid', logo: null, metadata: null },
]

const DEV_STATE: AuthState = {
  user: DEV_USER,
  organization: DEV_ORGS[0],
  organizations: DEV_ORGS,
  session: {
    id: 'dev-session-1',
    token: 'dev-token',
    userId: DEV_USER.id,
    expiresAt: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(),
    activeOrganizationId: DEV_ORGS[0].id,
  },
}

// Exportados para manter compatibilidade com a tela de login em desenvolvimento.
export const DEV_MODE = true
export const injectDevelopmentSession = (): LoginData => ({ ...DEV_STATE, token: DEV_STATE.session?.token })

const AuthContext = createContext<AuthContextValue>({
  ...DEV_STATE,
  login: () => {},
  logout: () => {},
  switchOrganization: () => {},
})

export function AuthProvider({ children }: { children: ReactNode }) {
  // Modo desenvolvimento: nenhuma chamada de rede ou leitura de armazenamento do navegador.
  // O usuário é sempre o mesmo — role 'admin' — para destravar todas as telas do painel.
  return (
    <AuthContext.Provider
      value={{ ...DEV_STATE, login: () => {}, logout: () => {}, switchOrganization: () => {} }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
