import { api, post, put } from '../shared/http/client'
import type { Account, Role } from './accountTypes'

export type RoleFilter = Role | 'all'
export type AccountStatus = 'all' | 'active' | 'blocked'
export type AccountChange = { role: Role } | { isActive: boolean }
export function login(credentials: FormData) {
  return api<Account>('auth/login', post(Object.fromEntries(credentials)))
}
export function logout() {
  return api('auth/logout', post())
}
export function currentAccount() {
  return api<Account>('auth/me')
}
export const profilePath = 'auth/profile'

export function createAccount(fields: FormData) {
  return api<Account>('accounts', post(Object.fromEntries(fields)))
}
export function updateAccount(id: string, changes: AccountChange) {
  const setting = 'role' in changes ? 'role' : 'access'
  return api(`accounts/${id}/${setting}`, put(changes))
}

export type AccountPage = {
  items: Account[]
  total: number
  page: number
  pageCount: number
  students: number
  employees: number
  administrators: number
}

export function accountsUrl(page: number, filter: RoleFilter, status: AccountStatus, search: string) {
  const params = new URLSearchParams({ page: String(page) })
  if (filter !== 'all') params.set('role', filter)
  if (status !== 'all') params.set('isActive', String(status === 'active'))
  if (search.trim()) params.set('search', search.trim())
  return 'accounts?' + params
}
