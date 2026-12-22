import { requestJson, buildPostOptions, buildPutOptions } from '../shared/http/client'
import type { Account, Role } from './accountTypes'

export type RoleFilter = Role | 'all'
export type AccountStatus = 'all' | 'active' | 'blocked'
export type AccountChange = { role: Role } | { isActive: boolean }
export function login(credentials: FormData) {
  return requestJson<Account>('auth/login', buildPostOptions(Object.fromEntries(credentials)))
}
export function logout() {
  return requestJson('auth/logout', buildPostOptions())
}
export function fetchCurrentAccount() {
  return requestJson<Account>('auth/me')
}
export const profilePath = 'auth/profile'

export function createAccount(fields: FormData) {
  return requestJson<Account>('accounts', buildPostOptions(Object.fromEntries(fields)))
}
export function updateAccount(id: string, changes: AccountChange) {
  const setting = 'role' in changes ? 'role' : 'access'
  return requestJson(`accounts/${id}/${setting}`, buildPutOptions(changes))
}

export type AccountDirectoryPage = {
  items: Account[]
  total: number
  page: number
  pageCount: number
  students: number
  employees: number
  administrators: number
}

export function buildAccountsUrl(page: number, filter: RoleFilter, status: AccountStatus, search: string) {
  const params = new URLSearchParams({ page: String(page) })
  if (filter !== 'all') params.set('role', filter)
  if (status !== 'all') params.set('isActive', String(status === 'active'))
  if (search.trim()) params.set('search', search.trim())
  return 'accounts?' + params
}
