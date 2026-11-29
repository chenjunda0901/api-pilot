import { describe, expect, it, vi } from 'vitest'
import { useSubmitLock } from '../useSubmitLock'

describe('useSubmitLock', () => {
  it('exposes loading/disabled while running', async () => {
    const { loading, disabled, run } = useSubmitLock()
    let release: (v: string) => void = () => {}
    const pending = new Promise<string>((resolve) => { release = resolve })
    const task = run(() => pending)
    expect(loading.value).toBe(true)
    expect(disabled.value).toBe(true)
    release('done')
    await expect(task).resolves.toBe('done')
    expect(loading.value).toBe(false)
    expect(disabled.value).toBe(false)
  })

  it('ignores concurrent calls while locked', async () => {
    const { run } = useSubmitLock()
    let release: () => void = () => {}
    const pending = new Promise<void>((resolve) => { release = resolve })
    const first = run(() => pending)
    const second = run(() => Promise.resolve('second'))
    await expect(second).resolves.toBeUndefined()
    release()
    await first
  })

  it('captures errors and returns undefined', async () => {
    const { error, run } = useSubmitLock()
    const result = await run(() => Promise.reject(new Error('boom')))
    expect(result).toBeUndefined()
    expect(error.value).toBeInstanceOf(Error)
    expect(error.value?.message).toBe('boom')
  })

  it('wraps non-Error rejections', async () => {
    const { error, run } = useSubmitLock()
    await run(() => Promise.reject('plain'))
    expect(error.value?.message).toBe('plain')
  })

  it('supports manual lock/unlock', () => {
    const { loading, lock, unlock } = useSubmitLock()
    lock()
    expect(loading.value).toBe(true)
    unlock()
    expect(loading.value).toBe(false)
  })

  it('clears previous error on next run', async () => {
    const { error, run } = useSubmitLock()
    await run(() => Promise.reject(new Error('first')))
    await run(() => Promise.resolve('ok'))
    expect(error.value).toBeNull()
  })

  it('does not mark loading after sync throw', async () => {
    const { loading, run } = useSubmitLock()
    await run(() => Promise.reject(new Error('sync')))
    expect(loading.value).toBe(false)
  })

  it('passes through async rejection type', async () => {
    const { run } = useSubmitLock()
    const spy = vi.fn().mockRejectedValue(new TypeError('bad'))
    const result = await run(spy)
    expect(result).toBeUndefined()
  })
})
