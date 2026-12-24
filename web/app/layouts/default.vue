<script setup lang="ts">
// the frame (CT count, Metrics badge, live dot) polls the light /api/status; the full overview is kept warm once a
// minute for what reads it without polling (palette, Add-ons, Dev). Home and Metrics poll the overview themselves.
const { data: o, error, updated, refresh } = useShared<any>('status', '/api/status')
usePoll(refresh, 10000)
const { refresh: refreshOverview } = useOverview()
usePoll(refreshOverview, 60000)

const route = useRoute()
const newBuild = useState<boolean>('newBuild', () => false) // set by plugins/fresh.client.ts
const reload = () => window.location.reload()
const { t: tr } = useI18n()
// the core pages; every other tab is an add-on (addons/<id>/addon.yaml) and slots in by its `order`
const NAV: { to: string, icon: string, label: string }[] = [
  { to: '/', icon: 'home', label: 'Home' },
  { to: '/metrics', icon: 'metrics', label: 'Metrics' },
  { to: '/addons', icon: 'grid', label: 'Add-ons' },
  { to: '/settings', icon: 'settings', label: 'Settings' },
]
const problems = computed(() => alerts(o.value).filter(a => a.level === 'bad').length)
// switched-off add-ons (Add-ons page) drop out of the nav; pins keep them so turning one back on restores its tab
const { list, load: loadAddons, pageOn } = useAddons()
// add-on tabs go between Home and Metrics; order ≥ 90 (Chat) goes after Add-ons, at the end
const tab = (a: Addon) => ({ to: a.routes[0]!, icon: a.icon, label: a.label || a.name })
const withPage = list.filter(a => a.routes[0])
NAV.splice(1, 0, ...withPage.filter(a => (a.order ?? 100) < 90).map(tab))
NAV.push(...withPage.filter(a => (a.order ?? 100) >= 90).map(tab))
onMounted(loadAddons)
// the viewer's own page order for this kind of device (Sidebar order add-on) is applied here, so skins get it too
const { ordered: nav } = useNavOrder(() => NAV.filter(n => pageOn(n.to)))
const badge = (to: string) => (to === '/metrics' ? problems.value : 0)
// chat: a pulsing dot while Claude works, an amber one when an answer waits on the owner's pick, on every page
const { chats, load: loadChats, save: saveChats, overall } = useChats()
const claude = useClaude(saveChats)
onMounted(() => {
  loadChats()
  for (const c of chats.value) for (const t of c.turns) if (t.ct && !t.fin) claude.attach(t)
})
// a turn started on another device shows up via sync: follow it here too
watch(() => chats.value.flatMap(c => c.turns.filter(t => t.ct && !t.fin && !t.busy).map(t => t.ct)).join(), () => {
  for (const c of chats.value) for (const t of c.turns) if (t.ct && !t.fin && !t.busy) claude.attach(t)
})
const mark = (to: string) => (to === '/chat' ? overall.value : '')
const markTitle = (m: string) => (m === 'input' ? tr('nav.chatInput') : tr('nav.chatWorking'))

// phone: four pinned tabs + "More" (a sheet with every page). Which four is the viewer's choice (useNavPins, shared with skins).
const { keys: pinned, pinned: tabs, toggle: togglePin, editing, max: MAX_PINS } = useNavPins(() => nav.value)
const here = computed(() => nav.value.find(n => n.to === route.path))
const offTab = computed(() => (here.value && !pinned.value.includes(here.value.to) ? here.value : null))
const moreBadge = computed(() => nav.value.filter(n => !pinned.value.includes(n.to)).reduce((s, n) => s + badge(n.to), 0))
const moreMark = computed(() => (pinned.value.includes('/chat') ? '' : overall.value))

const sheet = ref(false)
// phone: the tab bar slides away while you type or swipe up (scroll down) and only comes back when you tap its handle
// at the bottom edge (or open the menu): never on its own. Driven by finger movement, not scroll events, so content
// that scrolls itself never hides it. Phone width only.
const barHidden = ref(false)
const phone = () => window.matchMedia('(max-width: 640px)').matches
let touchY = 0
function onTouchStart(e: TouchEvent) { touchY = e.touches[0]?.clientY ?? 0 }
function onTouchMove(e: TouchEvent) {
  if (!phone() || sheet.value || barHidden.value) return
  if ((e.touches[0]?.clientY ?? touchY) - touchY < -30) barHidden.value = true
}
function onFocusIn(e: FocusEvent) {
  if (phone() && (e.target as HTMLElement | null)?.matches?.('input:not([type=checkbox]):not([type=radio]), textarea, [contenteditable]')) barHidden.value = true
}
onMounted(() => {
  document.addEventListener('touchstart', onTouchStart, { passive: true })
  document.addEventListener('touchmove', onTouchMove, { passive: true })
  document.addEventListener('focusin', onFocusIn)
})
onUnmounted(() => {
  document.removeEventListener('touchstart', onTouchStart)
  document.removeEventListener('touchmove', onTouchMove)
  document.removeEventListener('focusin', onFocusIn)
})
watch(sheet, v => { if (v) barHidden.value = false })
// whole-page hooks for things outside .shell and for skin bars: html.bar-hid while the bar is away, and --bar-h = the
// current bottom bar height (the shell's --tabbar, which each skin sets) so a floating button can sit just above it
const shellEl = () => document.querySelector('.shell') as HTMLElement | null
function syncBar() {
  const root = document.documentElement
  root.classList.toggle('bar-hid', barHidden.value && !sheet.value)
  const v = shellEl() && getComputedStyle(shellEl()!).getPropertyValue('--tabbar').trim()
  if (v) root.style.setProperty('--bar-h', v)
}
watch([barHidden, sheet], () => nextTick(syncBar), { flush: 'post' })
onMounted(() => {
  syncBar()
  window.addEventListener('resize', syncBar)
  const mo = new MutationObserver(syncBar)
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
  onUnmounted(() => { window.removeEventListener('resize', syncBar); mo.disconnect(); document.documentElement.classList.remove('bar-hid') })
})
function openSheet() { editing.value = false; sheet.value = !sheet.value }
function pick(to: string) { if (editing.value) togglePin(to); else { sheet.value = false; navigateTo(to) } }
watch(() => route.path, () => (sheet.value = false))
const onKey = (e: KeyboardEvent) => {
  if (e.key === 'Escape') { sheet.value = false; allOpen.value = false }
  const el = e.target as HTMLElement | null
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'b' && !phone() && !el?.closest?.('input, textarea, select, [contenteditable]')) {
    e.preventDefault(); setSide(sideMode.value === 'hidden' ? 'full' : 'hidden')
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onUnmounted(() => window.removeEventListener('keydown', onKey))

const tick = ref(Date.now())
let t: any
onMounted(() => (t = setInterval(() => (tick.value = Date.now()), 1000)))
onUnmounted(() => clearInterval(t))
const stale = computed(() => updated.value > 0 && tick.value - updated.value > 20000)
// one failed poll is a blip, not an outage: only call the agent down after 30 s of failures
const failSince = ref(0)
watch(error, e => (failSince.value = e ? (failSince.value || Date.now()) : 0))
const down = computed(() => failSince.value > 0 && tick.value - failSince.value > 30000)
const state = computed(() => (down.value ? 'bad' : stale.value ? 'warn' : 'ok'))

// command palette (⌘K, the search buttons), the jobs tray + toasts, pull-to-refresh on phones
const palette = useState('palette:open', () => false)
const { restore } = useRuns()
onMounted(restore)
// pages that fill the screen and scroll inside themselves: no top bar, no pull
const FULL = ['/chat', '/mail', '/atlas']
const full = computed(() => FULL.includes(route.path))
const pull = usePull(() => full.value || sheet.value || palette.value || route.path === '/dev')
const mac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)
const stateText = computed(() => (down.value ? tr('nav.down') : stale.value ? tr('nav.stale') : tr('nav.live')))
// a skin (Designs add-on) may bring its own navigation; it gets the same pages, badges and live state
// desktop sidebar: full, rail (icons only) or hidden (a peek button brings it back). Kept per device; a laptop-width
// screen with no saved choice starts in rail. Phones have no sidebar, so this never applies there.
type SideMode = 'full' | 'rail' | 'hidden'
const sideMode = useState<SideMode>('sideMode', () => 'full')
onMounted(() => {
  let v: string | null = null
  try { v = localStorage.getItem('side:mode') } catch {}
  sideMode.value = v === 'full' || v === 'rail' || v === 'hidden' ? v : window.matchMedia('(max-width: 1100px)').matches ? 'rail' : 'full'
})
function setSide(m: SideMode) { sideMode.value = m; try { localStorage.setItem('side:mode', m) } catch {} }
// rail: only the pinned apps show; "All apps" opens every page with a filter and pin toggles. Pins are per device.
const RAIL_MAX = 6
const railPins = useState<string[] | null>('side:pins', () => null)
onMounted(() => {
  try { const v = JSON.parse(localStorage.getItem('side:pins') || 'null'); if (Array.isArray(v)) railPins.value = v } catch {}
})
const pinnedPaths = computed(() => {
  const all = nav.value.map(n => n.to)
  const saved = (railPins.value ?? ['/', '/chat', '/media', '/dev', '/metrics']).filter(p => all.includes(p))
  return (railPins.value ? saved : saved.length ? saved : all).slice(0, RAIL_MAX)
})
const railNav = computed(() => (sideMode.value === 'rail' ? nav.value.filter(n => pinnedPaths.value.includes(n.to)) : nav.value))
const allOpen = ref(false)
const allQ = ref('')
const allList = computed(() => {
  const q = allQ.value.trim().toLowerCase()
  return nav.value.filter(n => !q || n.label.toLowerCase().includes(q))
})
function toggleRailPin(to: string) {
  const cur = pinnedPaths.value
  let next = cur.includes(to) ? cur.filter(p => p !== to) : [...cur, to]
  if (next.length > RAIL_MAX) return
  railPins.value = next
  try { localStorage.setItem('side:pins', JSON.stringify(next)) } catch {}
}
function openAll() { allQ.value = ''; allOpen.value = !allOpen.value }
watch(() => route.path, () => (allOpen.value = false))
const demo = useRuntimeConfig().public.demo // demo mode (demo/README.md): the sample-data note
const SkinNav = useSkinned('Nav')
// …and may paint a full-page backdrop behind everything, and frame each page (title, chrome, layout)
const SkinBackdrop = useSkinned('Backdrop')
const SkinFrame = useSkinned('Frame')
const upText = computed(() => `${o.value?.cts?.filter((c: any) => c.status === 'running').length ?? '–'}/${o.value?.cts?.length ?? '–'} ${tr('nav.up')}`)
</script>

<template>
  <div class="shell" :class="[{ skinned: SkinNav, barhid: barHidden && !sheet }, 'side-' + sideMode]">
    <component :is="SkinBackdrop" v-if="SkinBackdrop" :path="route.path" />
    <button type="button" class="side-peek" :aria-label="$t('nav.showSide')" :title="$t('nav.showSide')" @click="setSide('full')" />
    <button v-if="barHidden && !sheet" type="button" class="tab-peek" :aria-label="$t('nav.showMenu')" @click="barHidden = false" />
    <component :is="SkinNav" v-if="SkinNav" :nav="nav" :path="route.path" :badge="badge" :mark="mark" :state="state" :state-text="stateText" :up="upText" :full="full" @search="palette = true" />
    <template v-else>
    <aside class="side">
      <div class="side-head">
        <NuxtLink to="/" class="brand">
        <span class="logo"><span class="lw">bastion</span><span class="lm" aria-hidden="true">b</span></span>
        <span class="dot" :class="state" :title="stateText" />
      </NuxtLink>
        <div class="side-ctl">
          <button type="button" class="side-btn" :aria-label="$t(sideMode === 'full' ? 'nav.railSide' : 'nav.fullSide')" :title="$t(sideMode === 'full' ? 'nav.railSide' : 'nav.fullSide')" @click="setSide(sideMode === 'full' ? 'rail' : 'full')"><Icon name="panel-left" :size="16" /></button>
          <button type="button" class="side-btn" :aria-label="$t('nav.hideSide')" :title="$t('nav.hideSide')" @click="setSide('hidden')"><Icon name="x" :size="16" /></button>
        </div>
      </div>
      <button type="button" class="find" @click="palette = true">
        <Icon name="search" :size="16" class="i" /><span class="l">{{ $t('common.search') }}</span><kbd class="l">{{ mac ? 'Cmd' : 'Ctrl' }} K</kbd>
      </button>
      <nav>
        <NuxtLink v-for="n in railNav" :key="n.to" :to="n.to" :aria-label="n.label" :data-label="n.label" :class="{ on: route.path === n.to }">
          <Icon :name="n.icon" class="i" /><span class="l">{{ n.label }}</span>
          <span v-if="badge(n.to)" class="badge">{{ badge(n.to) }}</span>
          <span v-if="mark(n.to)" class="cmark" :class="mark(n.to)" :title="markTitle(mark(n.to))" />
        </NuxtLink>
      </nav>
      <button type="button" class="side-btn side-all" :class="{ on: allOpen }" :aria-expanded="allOpen" :aria-label="$t('nav.allPages')" :title="$t('nav.allPages')" @click="openAll"><Icon name="grid" :size="16" /></button>
      <div class="side-jobs"><JobsButton /></div>
      <button type="button" class="side-btn side-exp" :aria-label="$t('nav.fullSide')" :title="$t('nav.fullSide')" @click="setSide('full')"><Icon name="panel-left" :size="16" /></button>
      <div class="foot small faint" :title="updated ? new Date(updated).toLocaleString() : ''">
        {{ o?.cts?.filter((c: any) => c.status === 'running').length ?? '–' }}/{{ o?.cts?.length ?? '–' }} {{ $t('nav.up') }} · {{ stateText }}
      </div>
    </aside>

    <div class="tabs" role="navigation" :class="{ lifted: sheet, hid: barHidden && !sheet }">
      <NuxtLink v-for="n in tabs" :key="n.to" :to="n.to" :class="{ on: route.path === n.to && !sheet }">
        <Icon :name="n.icon" class="i" /><span class="l">{{ n.short ?? n.label }}</span>
        <span v-if="badge(n.to)" class="badge">{{ badge(n.to) }}</span>
        <span v-if="mark(n.to)" class="cmark" :class="mark(n.to)" />
      </NuxtLink>
      <button type="button" :class="{ on: offTab || sheet }" :aria-expanded="sheet" @click="openSheet">
        <Icon :name="offTab && !sheet ? offTab.icon : 'grid'" class="i" /><span class="l">{{ offTab && !sheet ? (offTab.short ?? offTab.label) : $t('nav.more') }}</span>
        <span v-if="moreBadge" class="badge">{{ moreBadge }}</span>
        <span v-else-if="moreMark" class="cmark" :class="moreMark" />
      </button>
    </div>

    <Transition name="sheet">
      <div v-if="sheet" class="scrim" @click.self="sheet = false">
        <div class="sheet" role="dialog" :aria-label="$t('nav.allPages')">
          <div class="sheet-head">
            <span class="dot" :class="state" />
            <span class="small faint">{{ o?.cts?.filter((c: any) => c.status === 'running').length ?? '–' }}/{{ o?.cts?.length ?? '–' }} {{ $t('nav.up') }} · {{ stateText }}</span>
            <button type="button" class="edit" :aria-label="$t('common.search')" @click="sheet = false; palette = true"><Icon name="search" :size="15" /></button>
            <button type="button" class="edit" :class="{ on: editing }" @click="editing = !editing">{{ editing ? $t('common.done') : $t('nav.editTabs') }}</button>
          </div>
          <div v-if="editing" class="hint small faint">{{ $t('nav.pinHint', { max: MAX_PINS, n: pinned.length }) }}</div>
          <div class="pages">
            <button v-for="n in nav" :key="n.to" type="button" class="page"
              :class="{ on: route.path === n.to, pinned: pinned.includes(n.to), editing, full: editing && !pinned.includes(n.to) && pinned.length >= MAX_PINS }"
              @click="pick(n.to)">
              <span class="tile"><Icon :name="n.icon" :size="22" /></span>
              <span class="pl">{{ n.label }}</span>
              <span v-if="badge(n.to)" class="badge">{{ badge(n.to) }}</span>
              <span v-if="mark(n.to)" class="cmark" :class="mark(n.to)" />
              <span v-if="editing && pinned.includes(n.to)" class="pinmark"><Icon name="pin" :size="12" /></span>
            </button>
          </div>
        </div>
      </div>
    </Transition>

    <div v-if="!full" class="topbar">
      <NuxtLink to="/" class="brand"><span class="logo">bastion</span><span class="dot" :class="state" /></NuxtLink>
      <JobsButton />
      <button type="button" class="btn icon ghost" :aria-label="$t('common.search')" @click="palette = true"><Icon name="search" :size="19" /></button>
    </div>
    </template>
    <div v-if="pull.dist.value" class="ptr" :class="{ ready: pull.ready.value, busy: pull.busy.value }" :style="{ transform: `translate(-50%, ${pull.dist.value}px)` }">
      <Icon name="refresh" :size="18" :style="{ transform: `rotate(${pull.dist.value * 3}deg)` }" />
    </div>

    <Transition name="allpop">
      <div v-if="allOpen && sideMode === 'rail'" class="allscrim" @click="allOpen = false" />
    </Transition>
    <Transition name="allpop">
      <div v-if="allOpen && sideMode === 'rail'" class="allpop" role="dialog" :aria-label="$t('nav.allPages')">
        <input v-model="allQ" type="search" class="allq" :placeholder="$t('common.search')" :aria-label="$t('common.search')">
        <div class="allgrid">
          <div v-for="n in allList" :key="n.to" class="allrow" :class="{ on: route.path === n.to }">
            <NuxtLink :to="n.to" class="allgo" @click="allOpen = false"><Icon :name="n.icon" :size="18" /><span>{{ n.label }}</span></NuxtLink>
            <button type="button" class="allpin" :class="{ on: pinnedPaths.includes(n.to) }" :disabled="!pinnedPaths.includes(n.to) && pinnedPaths.length >= RAIL_MAX" :aria-pressed="pinnedPaths.includes(n.to)" :aria-label="pinnedPaths.includes(n.to) ? $t('nav.unpin') : $t('nav.pin')" :title="pinnedPaths.includes(n.to) ? $t('nav.unpin') : $t('nav.pin')" @click="toggleRailPin(n.to)"><Icon name="pin" :size="14" /></button>
          </div>
          <p v-if="!allList.length" class="faint small pad">{{ $t('common.nothing') }}</p>
        </div>
        <p class="faint small allhint">{{ $t('nav.pinHintRail', { max: RAIL_MAX, n: pinnedPaths.length }) }}</p>
      </div>
    </Transition>
    <CommandPalette :nav="nav" />
    <JobsTray />
    <ActionConfirm />
    <Toasts />
    <OfflinePill />
    <Transition name="nb">
      <div v-if="newBuild" class="newbuild small" role="status">
        <span>{{ $t('app.newVersion') }}</span>
        <button type="button" class="btn sm primary" @click="reload">{{ $t('app.reload') }}</button>
      </div>
    </Transition>

    <main class="wrap" :class="{ refreshing: pull.busy.value }">
      <div v-if="demo" class="pill accent demo-pill small" role="note">{{ $t('common.demo') }}</div>
      <!-- floats over the page so it never shifts content (chat scroll etc.) -->
      <Transition name="pop">
        <div v-if="state !== 'ok'" class="banner small" :class="state" role="status">{{ down ? $t('nav.bannerDown') : $t('nav.bannerStale') }}</div>
      </Transition>
      <component :is="SkinFrame" v-if="SkinFrame" :path="route.path" :title="here?.label ?? ''" :icon="here?.icon ?? ''"><slot /></component>
      <slot v-else />
    </main>
  </div>
</template>

<style scoped>
.shell { --side-w: 200px; display: grid; grid-template-columns: var(--side-w) minmax(0, 1fr); min-height: 100vh; min-height: 100dvh; }
.shell.skinned { display: block; }
.side {
  position: sticky; top: 0; height: 100vh; height: 100dvh; overflow: hidden; display: flex; flex-direction: column; gap: 18px;
  padding: 22px 12px 16px; border-right: 1px solid var(--line); background: var(--bg);
}
.brand { display: flex; align-items: center; gap: 10px; padding: 0 10px; color: var(--text); }
.brand:hover { text-decoration: none; }
.logo { font-weight: 700; font-size: 19px; letter-spacing: -.02em; }
nav { display: flex; flex-direction: column; gap: 2px; flex: 0 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: none; }
nav::-webkit-scrollbar { display: none; }
.side-head { display: flex; align-items: center; gap: 2px; }
.side-head .brand { flex: 1; min-width: 0; }
.lm, .side-exp { display: none; }
.brand .dot { flex: none; }
nav a { position: relative; display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 8px; color: var(--muted); font-size: 14px; transition: background-color var(--dur-fast), color var(--dur-fast), transform var(--dur-fast) var(--ease-spring); }
@media (hover: hover) { nav a:hover { color: var(--text); text-decoration: none; background: var(--panel); } }
nav a:active { transform: scale(.97); transition-duration: 60ms; }
nav a.on { color: var(--text); background: var(--panel-2); font-weight: 500; }
nav a.on .i { color: var(--accent); }
.i { color: var(--faint); }
@media (hover: hover) { nav a:hover .i { color: var(--muted); } }
.badge { margin-left: auto; background: var(--bad); color: var(--bg); border-radius: 999px; font-size: 10px; font-weight: 600; padding: 0 6px; line-height: 16px; }
.cmark { margin-left: auto; width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.badge + .cmark { margin-left: 6px; }
.cmark.busy { background: var(--accent); animation: cpulse 1.4s ease-in-out infinite; }
.cmark.input { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-soft); }
@keyframes cpulse { 50% { opacity: .3; transform: scale(.7); } }
.foot { margin-top: auto; padding: 0 10px; }
.side-jobs { padding: 0 4px; }
.side-jobs:empty { display: none; }
.find {
  display: flex; align-items: center; gap: 10px; margin: -6px 0 -8px; padding: 7px 10px; border-radius: 8px;
  border: 1px solid var(--line); background: var(--panel); color: var(--faint); font: inherit; font-size: 13px; cursor: pointer;
}
@media (hover: hover) { .find:hover { color: var(--text); border-color: var(--line-2); } }
.find kbd { margin-left: auto; font: 11px var(--mono); color: var(--faint); }
.topbar, .ptr { display: none; }
main.refreshing { opacity: .55; transition: opacity var(--dur); pointer-events: none; }
.banner {
  position: fixed; z-index: 60; left: 50%; top: calc(env(safe-area-inset-top, 0px) + 10px); transform: translateX(-50%);
  padding: 6px 14px; border-radius: 999px; white-space: nowrap; pointer-events: none;
  box-shadow: 0 4px 16px rgba(0, 0, 0, .35); backdrop-filter: blur(6px);
}
.demo-pill { position: fixed; z-index: 59; right: 56px; top: calc(env(safe-area-inset-top, 0px) + 8px); pointer-events: none; opacity: .92; font-size: 11px; }
.pop-enter-active, .pop-leave-active { transition: opacity var(--dur), transform var(--dur); }
.pop-enter-from, .pop-leave-to { opacity: 0; transform: translate(-50%, -8px); }
.banner.bad { background: var(--bad-soft); color: var(--bad); }
.banner.warn { background: var(--warn-soft); color: var(--warn); }

/* desktop sidebar modes (see sideMode in the script). Phones (≤640px) never show these */
.side-peek, .side-ctl { display: none; }
@media (min-width: 641px) {
  .side-ctl { display: flex; gap: 0; flex: none; }
  .side-btn {
    display: grid; place-items: center; width: 32px; height: 32px; border-radius: 8px; border: 1px solid transparent;
    background: none; color: var(--faint); cursor: pointer; transition: color var(--dur-fast), background-color var(--dur-fast);
  }
  @media (hover: hover) { .side-btn:hover { color: var(--text); background: var(--panel); } }
  .side-btn:active { transform: scale(.96); }
  .shell.side-hidden { --side-w: 0px; grid-template-columns: minmax(0, 1fr); }
  .shell.side-hidden .side { display: none; }
  .shell.side-hidden .side-peek { display: block; position: fixed; z-index: 40; left: 0; top: 50%; width: 16px; height: 72px; margin-top: -36px; padding: 0; border: 0; background: none; cursor: pointer; }
  .side-peek::after { content: ''; position: absolute; left: 3px; top: 50%; width: 4px; height: 36px; margin-top: -18px; border-radius: 2px; background: var(--line-2); transition: background-color var(--dur-fast); }
  @media (hover: hover) { .side-peek:hover::after { background: var(--muted); } }
  .shell.side-rail { --side-w: 64px; grid-template-columns: var(--side-w) minmax(0, 1fr); }
  .shell.side-rail .side { padding: 16px 0 12px; align-items: center; gap: 12px; }
  .shell.side-rail .side-head { justify-content: center; }
  .shell.side-rail .brand { position: relative; padding: 0; flex: none; }
  .shell.side-rail .lw, .shell.side-rail .foot, .shell.side-rail .side-ctl, .shell.side-rail .l { display: none; }
  .shell.side-rail .lm { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; background: var(--panel-2); border: 1px solid var(--line); font-weight: 700; font-size: 17px; letter-spacing: 0; }
  .shell.side-rail .brand .dot { position: absolute; top: -2px; right: -2px; width: 9px; height: 9px; box-shadow: 0 0 0 2px var(--bg); }
  .shell.side-rail .find { width: 40px; height: 40px; padding: 0; margin: 0; justify-content: center; border-color: transparent; background: none; }
  @media (hover: hover) { .shell.side-rail .find:hover { background: var(--panel); border-color: transparent; } }
  .shell.side-rail nav { align-items: center; gap: 4px; }
  .shell.side-rail nav a { width: 40px; height: 40px; padding: 0; justify-content: center; }
  .shell.side-rail nav a .i { transition: transform var(--dur) var(--ease-out); }
  @media (hover: hover) { .shell.side-rail nav a:hover .i { transform: scale(1.15); } }
  .shell.side-rail nav a:hover::after, .shell.side-rail nav a:focus-visible::after {
    content: attr(data-label); position: absolute; left: calc(100% + 10px); top: 50%; transform: translateY(-50%);
    padding: 5px 10px; border-radius: 8px; background: var(--panel-2); border: 1px solid var(--line-2); color: var(--text);
    font-size: 13px; white-space: nowrap; pointer-events: none; z-index: 80; box-shadow: 0 6px 18px rgb(0 0 0 / .35);
  }
  .shell.side-rail .side { overflow: visible; }
  .shell.side-rail nav { overflow: visible; }
  .side-all { display: none; }
  .shell.side-rail .side-all { display: grid; }
  .side-all.on { color: var(--accent); background: var(--panel-2); }
  .allscrim { position: fixed; inset: 0; z-index: 85; background: transparent; }
  .allpop {
    position: fixed; z-index: 90; left: 72px; top: 16px; width: 280px; max-height: calc(100dvh - 32px);
    display: flex; flex-direction: column; gap: 8px; padding: 10px; background: var(--panel); border: 1px solid var(--line-2);
    border-radius: var(--radius); box-shadow: 0 12px 32px rgb(0 0 0 / .4);
  }
  .allq { width: 100%; }
  .allgrid { overflow-y: auto; display: flex; flex-direction: column; gap: 2px; min-height: 0; }
  .allrow { display: flex; align-items: center; gap: 4px; border-radius: 8px; }
  .allrow.on { background: var(--panel-2); }
  .allrow:hover { background: var(--panel-2); }
  .allgo { flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px; padding: 8px 8px; color: var(--text); font-size: 14px; }
  .allgo:hover { text-decoration: none; }
  .allpin { display: grid; place-items: center; width: 30px; height: 30px; border: 0; border-radius: 8px; background: none; color: var(--faint); cursor: pointer; }
  .allpin.on { color: var(--accent); }
  .allpin:disabled { opacity: .35; cursor: default; }
  .allhint { margin: 0; padding: 0 4px; }
  .allpop-enter-active, .allpop-leave-active { transition: opacity var(--dur-fast) var(--ease-out), transform var(--dur-fast) var(--ease-out); }
  .allpop-enter-from, .allpop-leave-to { opacity: 0; transform: translateX(-6px); }
  .shell.side-rail .side-jobs :deep(.jt) { padding: 6px 8px; }
  .side .side-exp { display: none; }
  .shell.side-rail .side-exp { display: grid; margin-top: auto; }
  .shell.side-rail .badge { position: absolute; top: 3px; right: 3px; padding: 0 4px; font-size: 9px; line-height: 13px; }
  .shell.side-rail .cmark { position: absolute; top: 6px; right: 6px; }
}

.tabs, .scrim, .tab-peek { display: none; }

@media (max-width: 640px) {
  .shell { display: block; --tabbar: calc(58px + env(safe-area-inset-bottom)); }
  .shell.barhid { --tabbar: env(safe-area-inset-bottom, 0px); }
  .side { display: none; }
  .topbar {
    display: flex; align-items: center; gap: 8px; padding: calc(env(safe-area-inset-top, 0px) + 6px) 8px 0 14px;
    max-width: 1320px; margin: 0 auto;
  }
  .topbar .brand { padding: 0; margin-right: auto; }
  .topbar .logo { font-size: 17px; }
  .topbar ~ .wrap { padding-top: 4px; }
  /* a page-sized floor: switching tabs no longer shrinks the page, so the browser's bottom bar doesn't jump */
  .wrap { min-height: calc(100dvh - var(--tabbar)); }
  .ptr {
    display: grid; place-items: center; position: fixed; z-index: 65; left: 50%; top: calc(env(safe-area-inset-top, 0px) - 30px);
    width: 36px; height: 36px; border-radius: 50%; background: var(--panel-2); border: 1px solid var(--line-2); color: var(--faint);
    box-shadow: 0 4px 14px rgb(0 0 0 / .4);
  }
  .ptr.ready { color: var(--accent); }
  .ptr.busy svg { animation: spin .8s linear infinite; }
  .sheet-head .edit:first-of-type { margin-left: auto; display: grid; place-items: center; padding: 5px 9px; }
  .sheet-head .edit + .edit { margin-left: 0; }
  .tabs {
    position: fixed; z-index: 60; bottom: 0; left: 0; right: 0; display: flex;
    padding: 0 4px env(safe-area-inset-bottom); border-top: 1px solid var(--line);
    /* solid, no backdrop-filter: the blur is repainted on every scroll and tab change and made switching lag on Android */
    background: var(--bg);
  }
  .tabs.lifted { background: var(--panel); }
  .tabs { transition: transform var(--dur) var(--ease-out); }
  .tabs.hid { transform: translateY(100%); }
  .tab-peek { display: block; position: fixed; z-index: 70; left: 50%; bottom: 0; width: 64px; height: 18px; transform: translateX(-50%); background: none; border: 0; padding: 0; cursor: pointer; }
  .tab-peek::after { content: ''; position: absolute; left: 50%; bottom: 4px; width: 36px; height: 4px; margin-left: -18px; border-radius: 2px; background: var(--line-2); }
  @media (prefers-reduced-motion: reduce) { .tabs { transition: none; } }
  .tabs a, .tabs button {
    position: relative; flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 3px;
    padding: 9px 0 8px; font: inherit; font-size: 11px; color: var(--muted); background: none; border: 0; cursor: pointer;
    -webkit-tap-highlight-color: transparent; transition: color var(--dur-fast), transform var(--dur-fast) var(--ease-spring);
  }
  .tabs a:hover { text-decoration: none; }
  .tabs a:active, .tabs button:active { transform: scale(.97); transition-duration: 60ms; }
  .tabs .i { width: 22px; height: 22px; color: inherit; }
  .tabs .on { color: var(--accent); }
  .tabs .l { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tabs .badge { position: absolute; top: 4px; left: calc(50% + 6px); padding: 0 4px; font-size: 9px; line-height: 14px; }
  .tabs .cmark { position: absolute; top: 7px; left: calc(50% + 9px); margin: 0; }

  .scrim {
    display: block; position: fixed; z-index: 55; inset: 0; background: rgb(0 0 0 / .5);
  }
  .sheet {
    position: absolute; left: 0; right: 0; bottom: var(--tabbar); max-height: calc(100dvh - var(--tabbar) - 40px); overflow-y: auto;
    background: var(--panel); border-top: 1px solid var(--line); border-radius: 16px 16px 0 0; padding: 14px 16px 56px;
  }
  .sheet-head { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .edit { margin-left: auto; font: inherit; font-size: 13px; color: var(--muted); background: var(--panel-2); border: 1px solid var(--line); border-radius: 999px; padding: 5px 12px; cursor: pointer; }
  .edit.on { color: var(--accent); border-color: var(--accent); }
  @media (pointer: coarse) { .edit { min-height: 40px; } }
  .hint { margin: -4px 0 10px; }
  .pages { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px 4px; }
  .page {
    position: relative; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 8px 0;
    font: inherit; font-size: 12px; color: var(--muted); background: none; border: 0; border-radius: 12px; cursor: pointer;
    -webkit-tap-highlight-color: transparent;
  }
  .page { transition: background-color var(--dur-fast), transform var(--dur-fast) var(--ease-spring); }
  .page:active { background: var(--panel-2); transform: scale(.97); transition-duration: 60ms; }
  .page.editing:active { transform: none; }
  .tile { display: grid; place-items: center; width: 50px; height: 50px; border-radius: 14px; background: var(--panel-2); border: 1px solid var(--line); color: var(--text); }
  .page.on { color: var(--text); }
  .page.on .tile { color: var(--accent); border-color: color-mix(in srgb, var(--accent) 50%, var(--line)); }
  .page.editing.pinned .tile { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 14%, var(--panel-2)); }
  .page.full { opacity: .4; }
  .pl { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .page .badge { position: absolute; top: 3px; left: calc(50% + 14px); padding: 0 5px; font-size: 10px; line-height: 16px; }
  .page .cmark { position: absolute; top: 6px; left: calc(50% + 18px); margin: 0; }
  .pinmark { position: absolute; top: 2px; left: calc(50% + 16px); display: grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; background: var(--accent); color: var(--bg); }

  .sheet-enter-active, .sheet-leave-active { transition: opacity var(--dur); }
  .sheet-enter-active .sheet, .sheet-leave-active .sheet { transition: transform var(--dur) var(--ease-out); }
  .sheet-enter-from, .sheet-leave-to { opacity: 0; }
  .sheet-enter-from .sheet, .sheet-leave-to .sheet { transform: translateY(24px); }
}

/* "new version" bar: above the phone tab bar, bottom-right on desktop; hidden while the keyboard is open */
.newbuild {
  position: fixed; z-index: 60; right: 16px; bottom: 16px; max-width: calc(100% - 32px);
  display: flex; align-items: center; gap: 12px; padding: 8px 8px 8px 14px;
  background: var(--panel-2); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
}
@media (max-width: 640px) {
  .newbuild { left: 12px; right: 12px; bottom: calc(var(--tabbar) + 10px); max-width: none; justify-content: space-between; }
}
.nb-enter-active, .nb-leave-active { transition: opacity .18s ease, transform .18s ease; }
.nb-enter-from, .nb-leave-to { opacity: 0; transform: translateY(8px); }
@media (prefers-reduced-motion: reduce) { .nb-enter-active, .nb-leave-active { transition: opacity .1s; } .nb-enter-from, .nb-leave-to { transform: none; } }
</style>

<style>
html.kb .newbuild { display: none; }
/* skins: the bar is theirs; they mark every bottom-fixed nav piece data-skin-bar and it slides away with the stock one */
@media (max-width: 640px) {
  html.bar-hid .shell.skinned { --tabbar: env(safe-area-inset-bottom, 0px) !important; }
  html.bar-hid [data-skin-bar] { translate: 0 calc(100% + 32px) !important; pointer-events: none; }
  [data-skin-bar] { transition: translate var(--dur) var(--ease-out); }
  @media (prefers-reduced-motion: reduce) { [data-skin-bar] { transition: none; } }
}
</style>
