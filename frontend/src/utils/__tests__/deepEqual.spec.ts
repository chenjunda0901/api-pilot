import { describe, expect, it } from 'vitest'
import { deepClone, deepDiff, deepEqual } from '../deepEqual'

describe('deepEqual', () => {
  it('compares primitives and NaN', () => {
    expect(deepEqual(1, 1)).toBe(true)
    expect(deepEqual('a', 'a')).toBe(true)
    expect(deepEqual(NaN, NaN)).toBe(true)
    expect(deepEqual(1, '1')).toBe(false)
  })

  it('compares nested objects ignoring key order', () => {
    expect(deepEqual({ a: 1, b: { c: [1, 2] } }, { b: { c: [1, 2] }, a: 1 })).toBe(true)
    expect(deepEqual({ a: [1, 2] }, { a: [2, 1] })).toBe(false)
  })

  it('handles null and undefined distinctly', () => {
    expect(deepEqual(null, null)).toBe(true)
    expect(deepEqual(null, undefined)).toBe(false)
  })
})

describe('deepClone', () => {
  it('clones nested structures without sharing references', () => {
    const src = { a: 1, b: { c: [1, 2] } }
    const copy = deepClone(src)
    expect(copy).toEqual(src)
    copy.b.c.push(3)
    expect(src.b.c).toEqual([1, 2])
  })

  it('clones Date instances', () => {
    const d = new Date('2026-11-29T00:00:00Z')
    const copy = deepClone(d)
    expect(copy).not.toBe(d)
    expect(copy.getTime()).toBe(d.getTime())
  })
})

describe('deepDiff', () => {
  it('returns null for equal values', () => {
    expect(deepDiff({ a: 1 }, { a: 1 })).toBeNull()
  })

  it('reports changed keys', () => {
    const diff = deepDiff({ a: 1, b: 2 }, { a: 1, b: 3 })
    expect(diff).not.toBeNull()
    expect(diff?.b).toBeDefined()
  })
})
