'use client'

import type { ReactNode } from 'react'
import { useAuth } from '@/feature_login/lib/AuthContext'

type CanProps = {
  roles: readonly string[]
  children: ReactNode
}

/** Renderiza o conteúdo somente para usuários com uma das permissões informadas. */
export function Can({ roles, children }: CanProps) {
  const { user } = useAuth()
  return user && roles.includes(user.role) ? <>{children}</> : null
}
