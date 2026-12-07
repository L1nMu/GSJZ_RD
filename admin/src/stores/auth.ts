import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as authApi from '@/api/auth'
import type { Role, TokenResponse, User } from '@/api/types'
import { readJSON, remove, writeJSON } from '@/utils/storage'

const STORAGE_KEY = 'hazard-admin-auth'

interface Persisted {
  token: string
  user: User
}

export const useAuthStore = defineStore('auth', () => {
  const saved = readJSON<Persisted>(STORAGE_KEY)
  const token = ref<string | null>(saved?.token ?? null)
  const user = ref<User | null>(saved?.user ?? null)

  const isLoggedIn = computed(() => Boolean(token.value && user.value))
  const mustChangePassword = computed(() => Boolean(user.value?.must_change_password))
  const roles = computed<Role[]>(() => user.value?.roles ?? [])

  function hasAnyRole(wanted: readonly Role[] | undefined): boolean {
    if (!wanted || wanted.length === 0) return true
    return wanted.some((r) => roles.value.includes(r))
  }

  function apply(resp: TokenResponse): void {
    token.value = resp.access_token
    user.value = resp.user
    writeJSON(STORAGE_KEY, { token: resp.access_token, user: resp.user } satisfies Persisted)
  }

  async function login(staffNo: string, password: string): Promise<User> {
    apply(await authApi.login(staffNo, password))
    return user.value as User
  }

  async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
    // 改密后旧凭证失效，后端返回新凭证
    apply(await authApi.changePassword(oldPassword, newPassword))
  }

  async function refreshUser(): Promise<void> {
    const me = await authApi.fetchMe()
    user.value = me
    if (token.value) writeJSON(STORAGE_KEY, { token: token.value, user: me } satisfies Persisted)
  }

  function logout(): void {
    token.value = null
    user.value = null
    remove(STORAGE_KEY)
  }

  return {
    token,
    user,
    isLoggedIn,
    mustChangePassword,
    roles,
    hasAnyRole,
    login,
    changePassword,
    refreshUser,
    logout,
  }
})
