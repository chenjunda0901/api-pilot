import { describe, expect, it } from 'vitest'
import { parseJsonOrNull, safeJsonParse, safeJsonStringify, tryJsonParse } from '../json'

describe('safeJsonParse', () => {
  it('parses valid JSON', () => {
    expect(safeJsonParse('{"a":1}')).toEqual({ a: 1 })
  })

  it('returns fallback for invalid JSON', () => {
    expect(safeJsonParse('nope', { fallback: true })).toEqual({ fallback: true })
    expect(safeJsonParse(null, null)).toBeNull()
    expect(safeJsonParse(undefined, [])).toEqual([])
  })
})

describe('tryJsonParse', () => {
  it('returns original string when parsing fails', () => {
    expect(tryJsonParse('plain text')).toBe('plain text')
  })

  it('parses arrays', () => {
    expect(tryJsonParse('[1,2]')).toEqual([1, 2])
  })
})

describe('parseJsonOrNull', () => {
  it('handles empty input', () => {
    expect(parseJsonOrNull('')).toBeNull()
    expect(parseJsonOrNull(null)).toBeNull()
    expect(parseJsonOrNull(undefined)).toBeNull()
  })

  it('parses valid payloads', () => {
    expect(parseJsonOrNull('42')).toBe(42)
  })
})

describe('safeJsonStringify', () => {
  it('serializes plain data', () => {
    expect(safeJsonStringify({ a: 1 })).toBe('{"a":1}')
  })

  it('uses fallback for circular structures', () => {
    const circular: Record<string, unknown> = {}
    circular.self = circular
    expect(safeJsonStringify(circular, '{"error":true}')).toBe('{"error":true}')
  })
})
