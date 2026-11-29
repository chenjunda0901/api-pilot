import { afterEach, describe, expect, it, vi } from 'vitest'
import { createSWRCache } from '../useSWR'

describe('createSWRCache', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('fetches once and serves from cache', async () => {
    const cache = createSWRCache()
    const fetcher = vi.fn().mockResolvedValue('data')
    await expect(cache.get('k', fetcher)).resolves.toBe('data')
    await expect(cache.get('k', fetcher)).resolves.toBe('data')
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(cache.getCache('k')).toBe('data')
  })

  it('returns stale data then refreshes in background', async () => {
    vi.useFakeTimers()
    const cache = createSWRCache()
    const fetcher = vi.fn()
      .mockResolvedValueOnce('v1')
      .mockResolvedValueOnce('v2')

    await cache.get('k', fetcher, { ttl: 1000 })
    vi.advanceTimersByTime(1500)
    // 过期后先返回 stale，同时触发后台刷新
    await expect(cache.get('k', fetcher, { ttl: 1000 })).resolves.toBe('v1')
    await vi.runAllTimersAsync()
    await Promise.resolve()
    expect(cache.getCache('k')).toBe('v2')
  })

  it('deduplicates concurrent fetches for the same key', async () => {
    const cache = createSWRCache()
    let resolve: (v: string) => void = () => {}
    const fetcher = vi.fn(() => new Promise<string>((r) => { resolve = r }))
    const a = cache.get('k', fetcher)
    const b = cache.get('k', fetcher)
    resolve('shared')
    await expect(Promise.all([a, b])).resolves.toEqual(['shared', 'shared'])
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('mutate writes cache without fetching', () => {
    const cache = createSWRCache()
    cache.mutate('k', { a: 1 })
    expect(cache.getCache('k')).toEqual({ a: 1 })
  })

  it('clear empties cache', async () => {
    const cache = createSWRCache()
    await cache.get('k', () => Promise.resolve(1))
    cache.clear()
    expect(cache.getCache('k')).toBeUndefined()
  })

  it('keeps old data when background refresh fails', async () => {
    vi.useFakeTimers()
    const cache = createSWRCache()
    const fetcher = vi.fn()
      .mockResolvedValueOnce('v1')
      .mockRejectedValueOnce(new Error('network'))

    await cache.get('k', fetcher, { ttl: 10 })
    vi.advanceTimersByTime(50)
    await expect(cache.get('k', fetcher, { ttl: 10 })).resolves.toBe('v1')
    await vi.runAllTimersAsync()
    expect(cache.getCache('k')).toBe('v1')
  })
})
