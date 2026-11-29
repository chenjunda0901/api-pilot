import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useTabsStore } from '../tabsStore'
import type { TabItem } from '../../types'

function tab(key: string, overrides: Partial<TabItem> = {}): TabItem {
  return {
    key,
    label: key,
    type: 'api',
    closable: true,
    ...overrides,
  }
}

describe('tabsStore', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('adds a tab and makes it active', () => {
    const store = useTabsStore()
    store.addTab(tab('api-1'))
    expect(store.tabs).toHaveLength(1)
    expect(store.activeTab).toBe('api-1')
  })

  it('updates an existing tab instead of duplicating', () => {
    const store = useTabsStore()
    store.addTab(tab('api-1', { label: 'old' }))
    store.addTab(tab('api-1', { label: 'new' }))
    expect(store.tabs).toHaveLength(1)
    expect(store.tabs[0].label).toBe('new')
  })

  it('removes a tab and activates a neighbour', () => {
    const store = useTabsStore()
    store.addTab(tab('a'))
    store.addTab(tab('b'))
    store.addTab(tab('c'))
    expect(store.removeTab('b')).toBe(false)
    expect(store.activeTab).toBe('c')
    expect(store.tabs.map((t) => t.key)).toEqual(['a', 'c'])
  })

  it('does not remove non-closable tabs', () => {
    const store = useTabsStore()
    store.addTab(tab('pinned', { closable: false }))
    expect(store.removeTab('pinned')).toBe(false)
    expect(store.tabs).toHaveLength(1)
  })

  it('closeOthers keeps pinned tabs', () => {
    const store = useTabsStore()
    store.addTab(tab('a'))
    store.addTab(tab('b'))
    store.addTab(tab('pinned', { pinned: true }))
    store.closeOthers('a')
    expect(store.tabs.map((t) => t.key)).toEqual(['a', 'pinned'])
    expect(store.activeTab).toBe('a')
  })

  it('closeRight keeps tabs to the left and pinned ones', () => {
    const store = useTabsStore()
    store.addTab(tab('a'))
    store.addTab(tab('b'))
    store.addTab(tab('c'))
    store.addTab(tab('pinned', { pinned: true }))
    store.closeRight('a')
    expect(store.tabs.map((t) => t.key)).toEqual(['a', 'pinned'])
  })

  it('tracks dirty state and moves it when key changes', () => {
    const store = useTabsStore()
    store.addTab(tab('draft'))
    store.markDirty('draft')
    expect(store.isDirty('draft')).toBe(true)
    store.updateTabKey('draft', 'saved', { label: 'saved' })
    expect(store.isDirty('draft')).toBe(false)
    expect(store.isDirty('saved')).toBe(true)
    expect(store.activeTab).toBe('saved')
  })

  it('closing the last tab sets the cleared marker', () => {
    const store = useTabsStore()
    store.addTab(tab('only'))
    expect(store.removeTab('only')).toBe(true)
    expect(localStorage.getItem('api_pilot_tabs_cleared')).toBe('1')
  })
})
