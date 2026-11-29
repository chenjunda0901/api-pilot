<template>
  <span
    class="status-badge"
    :class="[normalized, `size-${size}`]"
    :title="title || undefined"
  >
    <span v-if="dot" class="status-dot" aria-hidden="true" />
    <slot>{{ label }}</slot>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  /** draft / published / deprecated / success / failed / warning / running / skipped / interrupted */
  variant?: string
  label?: string
  size?: 'sm' | 'md'
  dot?: boolean
  title?: string
}>(), {
  variant: 'draft',
  label: '',
  size: 'md',
  dot: true,
  title: '',
})

const ALIASES: Record<string, string> = {
  pass: 'success',
  passed: 'success',
  ok: 'success',
  error: 'failed',
  fail: 'failed',
  pending: 'draft',
  queued: 'draft',
  running: 'running',
  interrupted: 'interrupted',
  skipped: 'skipped',
}

const normalized = computed(() => {
  const key = (props.variant || 'draft').toLowerCase()
  return ALIASES[key] || key
})
</script>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: var(--radius-full, 999px);
  border: 1px solid transparent;
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
  line-height: 1.5;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.status-badge.size-sm {
  padding: 1px 6px;
  font-size: var(--font-size-xs);
}

.status-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  flex-shrink: 0;
}

.status-badge.draft,
.status-badge.skipped {
  background: var(--color-neutral-alpha-06);
  border-color: var(--border-subtle);
  color: var(--text-muted);
}

.status-badge.published,
.status-badge.success {
  background: var(--color-success-alpha-10);
  border-color: var(--color-success-alpha-20);
  color: var(--success-text);
}

.status-badge.deprecated {
  background: var(--color-neutral-alpha-10);
  border-color: var(--border-subtle);
  color: var(--text-secondary);
}

.status-badge.failed {
  background: var(--color-error-alpha-08);
  border-color: var(--color-error-alpha-12);
  color: var(--error-text);
}

.status-badge.warning,
.status-badge.running,
.status-badge.interrupted {
  background: var(--color-warning-alpha-10);
  border-color: var(--color-warning-alpha-20);
  color: var(--warning-text);
}
</style>
