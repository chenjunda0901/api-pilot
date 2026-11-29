import { describe, expect, it, vi } from 'vitest'
import { safeGet, safeJSONParse, safeJSONStringify, safeCall, safeArrayGet } from '../safeAccess'

describe('safeGet', () => {
  const obj = { a: { b: [{ c: 42 }] }, list: [1, 2] }

  it('reads nested path', () => {
    expect(safeGet(obj, 'a.b.0.c', null)).toBe(42)
  })

  it('returns fallback for missing path', () => {
    expect(safeGet(obj, 'a.x.y', 'fallback')).toBe('fallback')
    expect(safeGet(null, 'a.b', 0)).toBe(0)
    expect(safeGet(undefined, 'a', 'd')).toBe('d')
  })
})

describe('safeCall', () => {
  it('returns result or fallback on throw', () => {
    expect(safeCall(() => 1, 0)).toBe(1)
    expect(safeCall(() => { throw new Error('boom') }, 0)).toBe(0)
  })
})

describe('safeJSONParse / safeJSONStringify', () => {
  it('parses and falls back', () => {
    expect(safeJSONParse('{"a":1}', {})).toEqual({ a: 1 })
    expect(safeJSONParse('{bad', { ok: false })).toEqual({ ok: false })
  })

  it('stringifies and falls back on circular', () => {
    expect(safeJSONStringify({ a: 1 })).toBe('{"a":1}')
    const circular: Record<string, unknown> = {}
    circular.self = circular
    expect(safeJSONStringify(circular, '{}')).toBe('{}')
  })
})

describe('safeArrayGet', () => {
  it('handles index boundaries', () => {
    const arr = ['a', 'b']
    expect(safeArrayGet(arr, 0, 'x')).toBe('a')
    expect(safeArrayGet(arr, 5, 'x')).toBe('x')
    expect(safeArrayGet(arr, -1, 'x')).toBe('x')
  })
})

describe('retry util contract via spy', () => {
  it('a spy can simulate transient failure', async () => {
    const fn = vi.fn().mockRejectedValueOnce(new Error('transient')).mockResolvedValue('ok')
    await expect(fn()).rejects.toThrow('transient')
    await expect(fn()).resolves.toBe('ok')
    expect(fn).toHaveBeenCalledTimes(2)
  })
})
