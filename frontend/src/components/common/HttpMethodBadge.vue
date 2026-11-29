<template>
  <span
    class="http-method"
    :class="[normalized.toLowerCase(), `size-${size}`]"
    :aria-label="`HTTP ${normalized}`"
  >{{ normalized }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  method?: string
  /** sm 用于表格行，md 用于详情页标题 */
  size?: 'sm' | 'md'
}>(), {
  method: 'GET',
  size: 'md',
})

const normalized = computed(() => (props.method || 'GET').toUpperCase())
</script>

<style scoped>
.http-method {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 48px;
  height: 22px;
  padding: 0 var(--space-2);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: var(--weight-bold);
  font-variant-numeric: tabular-nums;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  line-height: 1;
  flex-shrink: 0;
  white-space: nowrap;
}

.http-method.size-sm {
  min-width: 44px;
  height: 20px;
  font-size: var(--font-size-xs);
}

.http-method.get { background: var(--method-get-bg); color: var(--method-get-text); }
.http-method.post { background: var(--method-post-bg); color: var(--method-post-text); }
.http-method.put { background: var(--method-put-bg); color: var(--method-put-text); }
.http-method.patch { background: var(--method-patch-bg); color: var(--method-patch-text); }
.http-method.delete { background: var(--method-delete-bg); color: var(--method-delete-text); }
.http-method.head { background: var(--method-head-bg); color: var(--method-head-text); }
.http-method.options { background: var(--method-options-bg); color: var(--method-options-text); }
</style>
