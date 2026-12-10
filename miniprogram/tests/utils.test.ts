import { describe, expect, it } from 'vitest'

import { checkNewPassword, isStrongPassword } from '@/utils/password'
import { canHandle, roleText } from '@/utils/roles'
import { currentRoute, goBind, goChangePassword } from '@/utils/routes'

import { makeUser } from './fixtures'
import { fakeUni, pageStack } from './setup'

describe('password', () => {
  it('与后端规则一致', () => {
    expect(isStrongPassword('abc12345')).toBe(true)
    expect(isStrongPassword('abcdefgh')).toBe(false)
    expect(isStrongPassword('1234567a'.slice(0, 7))).toBe(false)
  })

  it('checkNewPassword', () => {
    expect(checkNewPassword('short1', 'short1')).toContain('8–64')
    expect(checkNewPassword('abc12345', 'abc12346')).toBe('两次输入的新密码不一致')
    expect(checkNewPassword('abc12345', 'abc12345', 'abc12345')).toBe('新密码不能与原密码相同')
    expect(checkNewPassword('abc12345', 'abc12345', 'old')).toBeNull()
  })
})

describe('roles', () => {
  it('只有处置人员显示处置入口', () => {
    expect(canHandle(null)).toBe(false)
    expect(canHandle(makeUser())).toBe(false)
    expect(canHandle(makeUser({ roles: ['reporter', 'handler'] }))).toBe(true)
  })

  it('小程序只展示上报人、处置人员角色', () => {
    expect(roleText(makeUser({ roles: ['reporter', 'handler', 'dispatcher'] }))).toBe('上报人、处置人员')
  })
})

describe('routes', () => {
  it('已在绑定页时不重复跳转', () => {
    goBind()
    goBind()
    expect(fakeUni().reLaunch).toHaveBeenCalledOnce()
    expect(currentRoute()).toBe('/pages/bind/index')
  })

  it('普通改密码可返回，强制改密码清空页面栈', () => {
    pageStack.push('/pages/mine/index')
    goChangePassword()
    expect(fakeUni().navigateTo).toHaveBeenCalledWith({ url: '/pages/change-password/index' })
    goChangePassword(true) // 已在改密码页
    expect(fakeUni().reLaunch).not.toHaveBeenCalled()
  })
})
