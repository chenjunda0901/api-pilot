import { describe, expect, it } from 'vitest'
import { combine, isApiPath, isJson, minLength, pattern, required } from '../validation'

describe('validation rules', () => {
  it('required returns element-plus compatible rule', () => {
    const rule = required()
    expect(rule.required).toBe(true)
    expect(rule.trigger).toEqual(['blur', 'change'])
  })

  it('minLength builds message with threshold', () => {
    expect(minLength(6).message).toContain('6')
  })

  it('isApiPath accepts path params and rejects bare words', () => {
    const rule = isApiPath()
    expect(rule.pattern.test('/api/users/{id}')).toBe(true)
    expect(rule.pattern.test('api/users')).toBe(false)
  })

  it('pattern passes regex through', () => {
    const rule = pattern(/^\d+$/, 'digits only')
    expect(rule.pattern.test('123')).toBe(true)
    expect(rule.message).toBe('digits only')
  })

  it('isJson validates JSON strings', () => {
    const rule = isJson()
    const validator = rule.validator
    let error: Error | undefined
    validator({}, '{"a":1}', (e) => { error = e })
    expect(error).toBeUndefined()

    validator({}, '{bad', (e) => { error = e })
    expect(error).toBeInstanceOf(Error)
  })

  it('isJson lets empty values pass (required handles them)', () => {
    const rule = isJson()
    const validator = rule.validator
    let error: Error | undefined
    validator({}, '', (e) => { error = e })
    expect(error).toBeUndefined()
  })

  it('combine flattens rule lists', () => {
    const rules = combine(required(), minLength(3))
    expect(rules).toHaveLength(2)
  })
})
