import { describe, expect, it, vi } from 'vitest'
import { isRetryableError, retryWithBackoff } from '../retry'

describe('retryWithBackoff', () => {
  it('returns the first successful result', async () => {
    const fn = vi.fn().mockResolvedValue('ok')
    await expect(retryWithBackoff(fn, { maxRetries: 2, baseDelay: 1 })).resolves.toBe('ok')
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('retries until success', async () => {
    const fn = vi.fn()
      .mockRejectedValueOnce(new Error('boom'))
      .mockRejectedValueOnce(new Error('boom'))
      .mockResolvedValue('ok')
    await expect(retryWithBackoff(fn, { maxRetries: 3, baseDelay: 1 })).resolves.toBe('ok')
    expect(fn).toHaveBeenCalledTimes(3)
  })

  it('stops when retryOn returns false', async () => {
    const fn = vi.fn().mockRejectedValue(new Error('400'))
    await expect(
      retryWithBackoff(fn, { maxRetries: 5, baseDelay: 1, retryOn: () => false })
    ).rejects.toThrow('400')
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('throws the last error after exhausting retries', async () => {
    const fn = vi.fn().mockRejectedValue(new Error('still down'))
    await expect(retryWithBackoff(fn, { maxRetries: 1, baseDelay: 1 })).rejects.toThrow('still down')
    expect(fn).toHaveBeenCalledTimes(2)
  })
})

describe('isRetryableError', () => {
  it('retries network errors and timeouts', () => {
    expect(isRetryableError({ message: 'Network Error' })).toBe(true)
    expect(isRetryableError({ message: 'timeout of 30000ms exceeded' })).toBe(true)
    expect(isRetryableError({ code: 'ECONNABORTED' })).toBe(true)
  })

  it('retries 5xx but not 4xx', () => {
    expect(isRetryableError({ response: { status: 502 } })).toBe(true)
    expect(isRetryableError({ response: { status: 404 } })).toBe(false)
  })

  it('treats missing status as network failure', () => {
    expect(isRetryableError({})).toBe(true)
  })
})
