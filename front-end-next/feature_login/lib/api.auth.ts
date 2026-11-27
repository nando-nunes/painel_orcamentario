import type { NeonInvitation, NeonMember, NeonOrganization, NeonSession, NeonUser } from '@/data/schema'

export type OrganizationMember = NeonMember & { user: NeonUser }

export const getOrganizationMembers = async (): Promise<OrganizationMember[]> => {
  console.warn('getOrganizationMembers aguardando definição de autenticação (Entra ID).')
  return []
}

export const getOrganizationInvitations = async (): Promise<NeonInvitation[]> => {
  console.warn('getOrganizationInvitations aguardando definição de autenticação (Entra ID).')
  return []
}

export const getOrganization = async (): Promise<NeonOrganization | null> => {
  console.warn('getOrganization aguardando definição de autenticação (Entra ID).')
  return null
}

export const getActiveSessions = async (): Promise<NeonSession[]> => {
  console.warn('getActiveSessions aguardando definição de autenticação (Entra ID).')
  return []
}
