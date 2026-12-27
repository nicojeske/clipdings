import { describe, expect, it } from 'vitest'
import { loginPath, safeNext } from './nextPath'

describe('the login page', () => {
  it('leads on to what was asked for, with its query', () => {
    const path = loginPath({ pathname: '/settings', search: '?tab=lore&suggestion=a1' })
    expect(path).toBe('/login?next=%2Fsettings%3Ftab%3Dlore%26suggestion%3Da1')
    expect(safeNext(new URLSearchParams(path.split('?')[1]).get('next'))).toBe('/settings?tab=lore&suggestion=a1')
  })
  it('stays plain for the start page', () => {
    expect(loginPath({ pathname: '/', search: '' })).toBe('/login')
  })
  it('never leads to another site', () => {
    for (const other of [null, '', 'https://other.example', 'other', '//other.example', '/\\other.example', '/\t/other.example', '/\n/other.example', 'javascript:alert(1)'])
      expect(safeNext(other)).toBeNull()
  })
})
