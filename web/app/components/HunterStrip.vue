<script setup lang="ts">
/** status line of a hunter page (deals, wohnungen, jobs): is the Hunters backend poller alive, how each portal
 *  is doing (st.health from its /status), plus the page's own numbers in the slot */
const props = defineProps<{ st: any, maxAge: number, pending: boolean }>()
defineEmits<{ reload: [] }>()

// none = no search at all, paused = searches exist but none is switched on (nothing is polled, so nothing can stall)
const state = computed(() => {
  const st = props.st
  if (!st.searches) return 'none'
  if (!st.enabled) return 'paused'
  if (!st.last_poll) return 'first'
  return Date.now() / 1000 - st.last_poll < props.maxAge ? 'ok' : 'stalled'
})
const label = computed(() => ({
  none: 'no search',
  paused: 'paused · no search switched on',
  first: 'first run…',
  ok: `running · ${vor(props.st.last_poll)}`,
  stalled: `stalled · ${vor(props.st.last_poll)}`,
} as Record<string, string>)[state.value])

const when = (t?: number | null) => fmtDate(t, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
// portals the switched-on searches use; idle ones (unused, or never tried) stay out of the way
const sources = computed<any[]>(() => state.value === 'paused' ? [] : (props.st.health ?? []).filter((h: any) => h.state !== 'idle'))
const trouble = computed(() => sources.value.filter(h => h.state === 'failing' || h.state === 'paused'))
const tone = (h: any) => (h.state === 'ok' ? 'ok' : h.state === 'paused' ? 'bad' : 'warn')
function why(h: any) {
  const bits = [h.state === 'paused'
    ? `paused: only failures since ${fmtDate(h.fail_since, { day: 'numeric', month: 'short' })}, tried once a day`
    : `failing since ${when(h.fail_since)}`]
  bits.push(h.last_new ? `last new item ${vor(h.last_new)}` : 'no item ever')
  if (h.last_error) bits.push(h.last_error)
  return bits.join(' · ')
}
const tip = (h: any) => [`last answer: ${h.last_ok ? when(h.last_ok) : 'never'}`, `last new item: ${h.last_new ? when(h.last_new) : 'never'}`,
  h.last_error ? `last error: ${h.last_error} (${when(h.last_error_at)})` : ''].filter(Boolean).join('\n')

// a paused portal's own error is already explained on its line above; keep the rest of a search's errors
const errors = computed(() => {
  const quiet = new Set(sources.value.filter(h => h.state === 'paused').map(h => h.id))
  return (props.st.errors ?? []).map((e: any) => ({
    name: e.name,
    error: String(e.error ?? '').split('; ').filter(p => !quiet.has(p.split(':')[0])).join('; '),
  })).filter((e: any) => e.error)
})
</script>

<template>
  <div class="strip small">
    <span class="dot" :class="{ ok: state === 'ok', bad: state === 'stalled' }" />
    <span :class="state === 'stalled' ? 'bad' : 'muted'" :title="st.last_poll ? when(st.last_poll) : ''">{{ label }}</span>
    <slot />
    <button class="btn ghost ref" :disabled="pending" :title="$t('common.refresh')" :aria-label="$t('common.refresh')" @click="$emit('reload')"><Icon name="refresh" :size="16"/></button>
  </div>
  <div v-if="sources.length > 1" class="health small">
    <span v-for="h in sources" :key="h.id" class="hs muted" :title="tip(h)"><span class="dot" :class="tone(h)" />{{ h.label }}</span>
  </div>
  <div v-for="h in trouble" :key="h.id" class="small q" :class="h.state === 'paused' ? 'bad' : 'warn'">{{ h.label }} {{ why(h) }}</div>
  <div v-for="e in errors" :key="e.name" class="small bad q">{{ e.name }}: {{ e.error }}</div>
</template>

<style scoped>
.strip { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; margin: 0 2px 12px; }
.strip :deep(b) { color: var(--text); font-weight: 600; }
.strip .ref { margin-left: auto; padding: 2px 8px; }
.health { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: -6px 2px 10px; }
.hs { display: inline-flex; align-items: center; gap: 6px; }
.warn { color: var(--warn); }
/* phone: the stats wrap, the reload button stays top right instead of dropping onto a line of its own */
@media (max-width: 640px) {
  .strip { position: relative; padding-right: 34px; gap: 4px 12px; }
  .strip .ref { position: absolute; top: -3px; right: 0; }
  .strip :deep(.src) { display: none; }
}
.q { margin: -6px 2px 10px; }
</style>
