<script setup lang="ts">
/** A panel is static (no chevron) unless it names a fold: then its header folds and the viewer's own choice sticks per panel
 *  (localStorage). fold="open" starts open, fold="closed" starts closed, fold="phone" starts closed on phones only.
 *  Use a fold only for long or optional sections; main content of a page stays static. */
const props = withDefaults(defineProps<{ title: string, sub?: string, id?: string, fold?: 'open' | 'closed' | 'phone' }>(), {})
if (typeof window !== 'undefined') try {
  if (!localStorage.getItem('panels:v2')) {
    for (const k of Object.keys(localStorage)) if (k.startsWith('panel:')) localStorage.removeItem(k)
    localStorage.setItem('panels:v2', '1')
  }
} catch {}
const key = props.id ? `panel:${props.id}` : `panel:${useRoute().path}:${props.title}`
const oldKey = `panel:${props.id ?? props.title}`
const startOpen = () => !(props.fold === 'closed' || (props.fold === 'phone' && window.matchMedia('(max-width: 640px)').matches))
const open = ref(true)
if (props.fold) {
  open.value = startOpen()
  try { const v = localStorage.getItem(key) ?? localStorage.getItem(oldKey); if (v) open.value = v === '1' } catch {}
}
const skinned = useSkinned('Panel')
function toggle() {
  if (!props.fold) return
  open.value = !open.value
  try { localStorage.setItem(key, open.value ? '1' : '0') } catch {}
}
</script>

<template>
  <component :is="skinned" v-if="skinned" v-bind="{ ...$props, fold: props.fold ?? 'open' }"><template v-for="(_, n) in $slots" #[n]="p"><slot :name="n" v-bind="p ?? {}" /></template></component>
  <section v-else :id="id" class="panel" :class="{ folded: !open }">
    <header :class="{ toggle: fold }" :role="fold ? 'button' : undefined" :tabindex="fold ? 0 : undefined" :aria-expanded="fold ? open : undefined" @click="toggle" @keydown.enter.self.prevent="toggle" @keydown.space.self.prevent="toggle">
      <Icon v-if="fold" name="arrow" :size="15" class="chev" />
      <h2>{{ title }}</h2>
      <span v-if="sub" class="sub">{{ sub }}</span>
      <div v-if="open" class="actions" @click.stop><slot name="actions" /></div>
    </header>
    <slot v-if="open" />
  </section>
</template>

<style scoped>
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 16px 18px 18px; min-width: 0; scroll-margin-top: 16px; }
.panel.folded { padding-bottom: 16px; align-self: start; }
header { display: flex; align-items: center; gap: 8px; margin-bottom: 14px; min-height: 26px; flex-wrap: wrap; }
.folded header { margin-bottom: 0; }
header.toggle { cursor: pointer; user-select: none; margin-left: -4px; }
header.toggle h2 { transition: color var(--dur-fast); }
@media (hover: hover) { header.toggle:hover h2 { color: var(--accent); } }
header.toggle:active h2 { color: var(--accent); }
.chev { color: var(--faint); transform: rotate(90deg); transition: transform var(--dur) var(--ease-out); }
.folded .chev { transform: none; }
h2 { font-size: 14px; font-weight: 600; margin: 0; color: var(--text); }
.sub { font-size: 12px; color: var(--faint); min-width: 0; }
.actions { margin-left: auto; display: flex; gap: 6px; flex-wrap: wrap; cursor: default; }
@media (max-width: 640px) { .panel { padding: 14px 14px 16px; } .panel.folded { padding-bottom: 14px; } }
</style>
