import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const { errorSpy } = vi.hoisted(() => ({ errorSpy: vi.fn() }))
vi.mock('element-plus', () => ({
  ElMessage: { error: errorSpy, success: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))

import {
  debounce,
  isEmpty,
  isArray,
  isObject,
  retry,
  safe,
  safeArrayGet,
  safeCall,
  safeGet,
  safeInvoke,
  safeJSONParse,
  safeJSONStringify,
  showFriendlyError,
  throttle,
  withDefault,
} from '../safeAccess'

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

  it('handles empty path', () => {
    expect(safeGet({ a: 1 }, '', 'x')).toBe('x')
  })
})

describe('safeCall / safeInvoke', () => {
  it('returns result or fallback on throw', () => {
    expect(safeCall(() => 1, 0)).toBe(1)
    expect(safeCall(() => { throw new Error('boom') }, 0)).toBe(0)
  })

  it('invokes methods safely', () => {
    const obj = { greet: (name: string) => `hi ${name}` }
    expect(safeInvoke(obj, 'greet', ['bob'])).toBe('hi bob')
    expect(safeInvoke(obj, 'missing', [], 'd')).toBe('d')
    expect(safeInvoke(null, 'greet', [], 'd')).toBe('d')
    expect(safeInvoke({ boom: () => { throw new Error('x') } }, 'boom', [], 'd')).toBe('d')
  })
})

describe('isObject / isArray / isEmpty / withDefault', () => {
  it('type guards', () => {
    expect(isObject({})).toBe(true)
    expect(isObject([])).toBe(false)
    expect(isObject(null)).toBe(false)
    expect(isArray([])).toBe(true)
    expect(isArray({})).toBe(false)
  })

  it('isEmpty covers null, blank strings, empty collections', () => {
    expect(isEmpty(null)).toBe(true)
    expect(isEmpty(undefined)).toBe(true)
    expect(isEmpty('   ')).toBe(true)
    expect(isEmpty([])).toBe(true)
    expect(isEmpty({})).toBe(true)
    expect(isEmpty('x')).toBe(false)
    expect(isEmpty([1])).toBe(false)
    expect(isEmpty(0)).toBe(false)
  })

  it('withDefault only replaces null/undefined', () => {
    expect(withDefault(null, 5)).toBe(5)
    expect(withDefault(undefined, 5)).toBe(5)
    expect(withDefault(0, 5)).toBe(0)
    expect(withDefault('', 5)).toBe('')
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

describe('debounce / throttle', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('debounce only fires the last call', () => {
    const fn = vi.fn()
    const wrapped = debounce(fn, 50)
    wrapped(1)
    wrapped(2)
    wrapped(3)
    expect(fn).not.toHaveBeenCalled()
    vi.advanceTimersByTime(60)
    expect(fn).toHaveBeenCalledTimes(1)
    expect(fn).toHaveBeenCalledWith(3)
  })

  it('throttle fires at most once per window', () => {
    const fn = vi.fn()
    const wrapped = throttle(fn, 50)
    wrapped('a')
    wrapped('b')
    expect(fn).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(60)
    wrapped('c')
    expect(fn).toHaveBeenCalledTimes(2)
  })
})

describe('retry', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('retries with increasing delay and reports attempts', async () => {
    const fn = vi.fn()
      .mockRejectedValueOnce(new Error('1'))
      .mockRejectedValueOnce(new Error('2'))
      .mockResolvedValue('ok')
    const onRetry = vi.fn()
    const promise = retry(fn, { maxAttempts: 3, delay: 10, onRetry })
    await vi.runAllTimersAsync()
    await expect(promise).resolves.toBe('ok')
    expect(onRetry).toHaveBeenCalledTimes(2)
  })

  it('throws the last error when exhausted', async () => {
    const fn = vi.fn().mockRejectedValue(new Error('down'))
    const promise = retry(fn, { maxAttempts: 2, delay: 1 })
    const assertion = expect(promise).rejects.toThrow('down')
    await vi.runAllTimersAsync()
    await assertion
    expect(fn).toHaveBeenCalledTimes(2)
  })
})

describe('showFriendlyError', () => {
  beforeEach(() => errorSpy.mockClear())

  it('prefers backend Chinese message', () => {
    showFriendlyError({ response: { data: { message: '接口不存在', code: '404' } } })
    expect(errorSpy).toHaveBeenCalledWith('接口不存在')
  })

  it('uses fallback when backend message is not Chinese', () => {
    showFriendlyError({ response: { data: { message: 'Not Found', code: '404' } } }, '自定义兜底')
    expect(errorSpy).toHaveBeenCalledWith('自定义兜底')
  })

  it('maps TypeError and ReferenceError to friendly copy', () => {
    showFriendlyError(new TypeError('x'))
    expect(errorSpy).toHaveBeenCalledWith('数据处理失败，请刷新页面后重试')
    showFriendlyError(new ReferenceError('y'))
    expect(errorSpy).toHaveBeenCalledWith('系统异常，请刷新页面')
  })

  it('falls back for unknown errors', () => {
    showFriendlyError(new Error('raw'))
    expect(errorSpy).toHaveBeenCalledWith('操作失败，请稍后重试')
  })
})

describe('safe chain', () => {
  it('navigates nested values and calls methods', () => {
    const data = { user: { name: 'ann', greet: () => 'hi' } }
    expect(safe(data).get('user').get('name').valueOf()).toBe('ann')
    expect(safe(data).get('user').call('greet').valueOf()).toBe('hi')
  })

  it('returns undefined instead of throwing', () => {
    const data: { a?: { b?: number } } = {}
    expect(safe(data).get('a').get('b').or(7)).toBe(7)
  })

  it('swallows method exceptions', () => {
    const data = { boom: () => { throw new Error('x') } }
    expect(safe(data).call('boom').valueOf()).toBeUndefined()
  })
})
