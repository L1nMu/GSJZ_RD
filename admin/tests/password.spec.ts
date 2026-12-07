import { describe, expect, it } from 'vitest'

import { isStrongPassword } from '@/utils/password'

describe('password rule（与后端一致）', () => {
  it.each([
    ['Hazard2026', true],
    ['abcdefg1', true],
    ['12345678', false],
    ['abcdefgh', false],
    ['Ab1', false],
    ['a1'.repeat(33), false],
  ])('%s → %s', (value, ok) => {
    expect(isStrongPassword(value)).toBe(ok)
  })
})
