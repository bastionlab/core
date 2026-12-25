<script setup lang="ts">
import { parseCommand, setCommandCt, type Cmd } from '~/utils/commands'
// history: earlier questions for ↑ recall · voice: mic button (Whisper) · queue: a message may be sent while busy
const props = defineProps<{ busy: boolean, models: any[], placeholder?: string, commands?: Cmd[], draftKey?: string, images?: boolean, history?: string[], voice?: boolean, queue?: boolean }>()
const emit = defineEmits<{ submit: [string, string[]], stop: [], focus: [boolean], file: [File, string] }>()
const { model, think, web } = useAskSettings()
// the /note prompts name the dashboard CT: resolve it here in setup, not inside a command handler
const dashCfg = useDashConfig()
watchEffect(() => setCommandCt(dashCfg.ctId('dash')))
const q = ref('')
const imgs = ref<string[]>([]) // pasted/picked/dropped screenshots and files, already uploaded
const opts = ref(false)

// an unsent draft survives switching tabs and reloads, one per draftKey (the chat page keys it by chat)
let loaded = ''
function loadDraft(k?: string) {
  loaded = k ?? ''
  let d: any = null
  try { d = k ? JSON.parse(localStorage.getItem(k) || 'null') : null } catch {}
  q.value = d?.q ?? ''
  imgs.value = d?.imgs ?? []
}
onMounted(() => loadDraft(props.draftKey))
watch(() => props.draftKey, k => { if (k) loadDraft(k) }) // a key that blinks to undefined while chats sync must not wipe what is being typed
watch([q, imgs], () => {
  if (!loaded) return
  try { q.value || imgs.value.length ? localStorage.setItem(loaded, JSON.stringify({ q: q.value, imgs: imgs.value })) : localStorage.removeItem(loaded) } catch {}
}, { deep: true })

const uploading = ref(0)
interface Pend { id: number, name: string, size: number, kind: 'img' | 'file', url?: string, err?: string, gone?: boolean }
const pending = ref<Pend[]>([])
const meta = ref<Record<string, { size: number }>>({}) // sizes of files uploaded in this session (not persisted)
let pid = 0
function drop(it: Pend) { if (it.url) URL.revokeObjectURL(it.url); const i = pending.value.findIndex(x => x.id === it.id); if (i >= 0) pending.value.splice(i, 1) }
function dropPending(it: Pend) { it.gone = true; drop(it) }
const ext = (n: string) => (/\.([a-z0-9]+)$/i.exec(n)?.[1] ?? '').toLowerCase()
const fileIcon = (n: string) => {
  const e = ext(n)
  if (e === 'pdf') return 'file-text'
  if (['txt', 'md', 'log', 'csv'].includes(e)) return 'file-text'
  if (['json', 'yaml', 'yml', 'py', 'ts', 'js', 'sh'].includes(e)) return 'code'
  if (['zip', 'tar', 'gz', '7z'].includes(e)) return 'archive'
  return 'clip'
}
const human = (b: number) => b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`
const fileMeta = (n: string) => [ext(fileLabel(n)).toUpperCase(), meta.value[n] ? human(meta.value[n].size) : ''].filter(Boolean).join(' · ')
const file = ref<HTMLInputElement>()
const isImg = (n: string) => /\.(jpg|png|webp)$/.test(n) && !n.includes('-')
const fileLabel = (n: string) => n.replace(/^[a-f0-9]{24}-/, '')
// photos get shrunk in the page first; anything else (pdf, text, zip…) goes up as it is
const shrinkable = (f: File) => /^image\/(jpeg|png|webp|gif|bmp|avif)$/.test(f.type)
async function addImages(files: Iterable<File>) {
  const items = [...files].map<[File, Pend]>(f => {
    const it: Pend = reactive({ id: ++pid, name: f.name || 'file', size: f.size, kind: shrinkable(f) ? 'img' : 'file' })
    if (it.kind === 'img') it.url = URL.createObjectURL(f)
    pending.value.push(it)
    return [f, it]
  })
  for (const [f, it] of items) {
    if (it.gone) continue
    uploading.value++
    try {
      const up = it.kind === 'img' ? await uploadNoteImage(f, '/api/chat/image') : await uploadChatFile(f)
      if (it.gone) continue
      meta.value[up] = { size: f.size }; imgs.value.push(up); emit('file', f, up); drop(it)
    } catch (e: any) { if (!it.gone) it.err = `${e?.data?.statusMessage || e?.statusMessage || e?.message || 'failed'}` } finally { uploading.value-- }
  }
}
function onPaste(e: ClipboardEvent) {
  if (!props.images) return
  const files = [...(e.clipboardData?.files ?? [])]
  if (files.length) { e.preventDefault(); addImages(files) }
}
// copy the list first: a DragEvent's FileList is emptied once the handler returns, so only the first file got through
function onDrop(e: DragEvent) { if (props.images) addImages([...(e.dataTransfer?.files ?? [])]) }
function onPick() { const fs = [...(file.value?.files ?? [])]; file.value!.value = ''; addImages(fs) } // copy before clearing empties the list
// grows with what is typed (up to ~8 lines); Enter sends, Shift+Enter starts a new line
const box = ref<HTMLTextAreaElement>()
// on a touchscreen Enter is a new line (no Shift there); the send button sends
const touch = ref(false)
onMounted(() => { touch.value = matchMedia('(pointer: coarse)').matches })
// the height eases to its new value (--dur-fast, set in the style block). It is measured on a hidden clone, so the real box is never
// collapsed (no flicker) and fast typing just retargets a running transition instead of restarting it from a jump
let ruler: HTMLTextAreaElement | null = null
const fit = (instant = false) => {
  const el = box.value
  if (!el || !el.offsetWidth) return // hidden: nothing to measure
  if (!ruler || ruler.parentElement !== el.parentElement) {
    ruler?.remove()
    ruler = el.cloneNode(false) as HTMLTextAreaElement
    ruler.removeAttribute('placeholder'); ruler.setAttribute('aria-hidden', 'true'); ruler.tabIndex = -1
    ruler.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none;height:0;min-height:0;transition:none;flex:none;order:0'
    el.parentElement!.append(ruler)
  }
  ruler.style.width = el.offsetWidth + 'px'
  // a trailing newline adds no line to a measured textarea; a zero-width char gives that last (empty) line a box
  ruler.value = el.value.endsWith('\n') ? el.value + '\u200b' : el.value
  ruler.style.height = 'auto'
  const h = Math.min(ruler.scrollHeight, 200) + 'px'
  ruler.style.height = '0'
  if (el.style.height === h) return
  if (!instant) { el.style.height = h; return }
  // no easing: switch the transition off, apply, flush, and put it back two frames later (not in the same tick)
  el.style.transition = 'none'
  el.style.height = h
  void el.offsetHeight
  requestAnimationFrame(() => requestAnimationFrame(() => { el.style.transition = '' }))
}
watch(q, () => nextTick(() => fit()))
// no easing while the window, the phone keyboard, or a sidebar/panel toggle changes the width (re-wrapped text must not animate)
let ro: ResizeObserver | undefined, lastW = 0
const onResize = () => fit(true)
onMounted(() => {
  window.addEventListener('resize', onResize); window.visualViewport?.addEventListener('resize', onResize)
  if (box.value && typeof ResizeObserver !== 'undefined') {
    lastW = box.value.offsetWidth
    ro = new ResizeObserver(() => { const w = box.value?.offsetWidth ?? 0; if (w !== lastW) { lastW = w; fit(true) } })
    ro.observe(box.value)
  }
})
onBeforeUnmount(() => { window.removeEventListener('resize', onResize); window.visualViewport?.removeEventListener('resize', onResize); ro?.disconnect(); ruler?.remove() })

// typing / opens the command list, like Claude Code; after "/model " it offers the choices
interface Item { cmd: Cmd, choice?: string, verb?: string }
const sel = ref(0)
const shut = ref(false) // Esc closes it until the text changes
const items = computed<Item[]>(() => {
  const v = q.value
  if (!props.commands?.length || shut.value || !v.startsWith('/') || v.includes('\n')) return []
  const sp = v.indexOf(' ')
  if (sp < 0) {
    const w = v.slice(1).toLowerCase()
    return props.commands.filter(c => c.name.startsWith(w)).map(cmd => ({ cmd }))
  }
  const cmd = props.commands.find(c => c.name === v.slice(1, sp).toLowerCase())
  const arg = v.slice(sp + 1).trimStart()
  // "/note " → the verbs first (inform, build…); once a verb and a space are typed, the choices come
  if (cmd?.verbs && !/\s/.test(arg)) return cmd.verbs.filter(x => x.startsWith(arg.toLowerCase())).map(verb => ({ cmd, verb }))
  let w = arg
  const vm = cmd?.verbs ? /^(\S+)\s+/.exec(arg) : null
  if (vm && cmd!.verbs!.includes(vm[1]!.toLowerCase())) w = arg.slice(vm[0].length)
  w = w.trim().toLowerCase()
  if (w.includes('|')) return [] // adjust: the change text is typed by hand
  return (cmd?.choices ?? []).filter(x => x.toLowerCase().includes(w)).map(choice => ({ cmd: cmd!, choice }))
})
watch(q, () => { shut.value = false; sel.value = 0 })
const list = ref<HTMLElement>()
watch(sel, i => nextTick(() => list.value?.children[i]?.scrollIntoView({ block: 'nearest' })))
/** Enter or a tap runs it (or asks for its argument first); Tab only fills it in */
function pick(it: Item, run = true) {
  const c = it.cmd
  box.value?.focus()
  if (it.verb != null) return void (q.value = `/${c.name} ${it.verb} `) // a verb: the title comes next, nothing is sent
  if (it.choice != null) {
    const vm = c.verbs ? /^\/\S+\s+(\S+)\s/.exec(q.value) : null // keep the verb typed before the title
    const verb = vm && c.verbs!.includes(vm[1]!.toLowerCase()) ? `${vm[1]!.toLowerCase()} ` : ''
    q.value = `/${c.name} ${verb}${it.choice}`
  }
  else if (c.name === 'help') return void (q.value = '/')
  else if (c.arg) return void (q.value = `/${c.name} `)
  else q.value = `/${c.name}`
  if (run) send()
}

// ↑ in an empty box brings back earlier questions (↓ goes forward again), like a shell; idea from Odysseus
let hist = -1, recalled = ''
watch(q, v => { if (v !== recalled) hist = -1 })
function recall(e: KeyboardEvent) {
  const h = props.history ?? [], el = box.value
  if (!h.length || !el || e.shiftKey || e.altKey || e.metaKey || e.ctrlKey) return false
  if (e.key === 'ArrowUp' && (!q.value || (hist >= 0 && el.selectionStart === 0))) hist = hist < 0 ? h.length - 1 : Math.max(0, hist - 1)
  else if (e.key === 'ArrowDown' && hist >= 0 && el.selectionEnd === q.value.length) hist = hist + 1 < h.length ? hist + 1 : -1
  else return false
  e.preventDefault()
  q.value = recalled = hist < 0 ? '' : h[hist]!
  if (hist < 0) recalled = ''
  return true
}

function key(e: KeyboardEvent) {
  if (!items.value.length && recall(e)) return
  if (items.value.length) {
    const n = items.value.length
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); sel.value = (sel.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n; return }
    if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && !e.isComposing)) { e.preventDefault(); return pick(items.value[sel.value]!, e.key === 'Enter') }
    if (e.key === 'Escape') { e.preventDefault(); shut.value = true; return }
  }
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch.value) { e.preventDefault(); send() }
}
function send() {
  const text = q.value.trim()
  const c = props.commands && parseCommand(text, props.commands)
  if (c?.cmd?.name === 'help') return void (q.value = '/')
  if (c?.cmd?.arg && !c.arg) return void (q.value = `/${c.name} `)
  const att = props.images ? imgs.value : []
  if ((!text && !att.length) || uploading.value || (props.busy && !c?.cmd?.busy && !props.queue)) return
  q.value = ''
  imgs.value = props.images ? [] : imgs.value
  emit('submit', text, att)
}

// voice: record in the browser, Whisper on the 3060 writes it down (/api/chat/transcribe), the text lands in the box
const { t } = useI18n()
const rec = ref<'' | 'rec' | 'busy'>('')
const recSecs = ref(0)
const voiceErr = ref('')
let mr: MediaRecorder | null = null, recT: any
async function mic() {
  if (rec.value === 'rec') return mr?.stop()
  if (rec.value) return
  voiceErr.value = ''
  let stream: MediaStream
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }) } catch { voiceErr.value = t('ask.micDenied'); return }
  const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find(x => MediaRecorder.isTypeSupported?.(x))
  const r = mr = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
  const chunks: Blob[] = []
  r.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
  r.onstop = async () => {
    stream.getTracks().forEach(x => x.stop())
    clearInterval(recT)
    if (recSecs.value < 1) { rec.value = ''; return } // a tap by mistake
    rec.value = 'busy'
    try {
      const fd = new FormData()
      fd.append('audio', new Blob(chunks, { type: r.mimeType || 'audio/webm' }), 'voice')
      const { text } = await $fetch<{ text: string }>('/api/chat/transcribe', { method: 'POST', body: fd })
      if (text) q.value = q.value.trim() ? `${q.value.trimEnd()} ${text}` : text
      else voiceErr.value = t('ask.heardNothing')
      nextTick(() => box.value?.focus())
    } catch (e: any) { voiceErr.value = e?.data?.statusMessage || e?.statusMessage || e?.message || 'failed' } finally { rec.value = '' }
  }
  r.start()
  rec.value = 'rec'
  recSecs.value = 0
  recT = setInterval(() => { if (++recSecs.value >= 300) r.stop() }, 1000) // 5 min at most
}
onBeforeUnmount(() => { if (mr?.state === 'recording') { recSecs.value = 0; mr.stop() } })
const mmss = (n: number) => `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}`

defineExpose({ attach: (name: string) => imgs.value.push(name), addFiles: (fs: File[]) => { if (props.images) addImages(fs) }, setText: (v: string, files?: string[]) => { q.value = v; if (files) imgs.value = [...files]; nextTick(() => { box.value?.focus(); fit() }) } })
</script>

<template>
  <form class="askbar" @submit.prevent="send" @dragover.prevent @drop.prevent.stop="onDrop">
    <Transition name="cmds">
    <div v-if="items.length" ref="list" class="cmds" role="listbox">
      <button
        v-for="(it, i) in items" :key="it.cmd.name + (it.choice ?? '') + (it.verb ?? '')" type="button" role="option" class="cmd press" :class="{ on: i === sel }"
        :aria-selected="i === sel" @mousedown.prevent @mouseenter="sel = i" @click="pick(it)"
      >
        <template v-if="it.verb != null"><span class="mono faint">/{{ it.cmd.name }}</span> <b>{{ it.verb }}</b></template>
        <template v-else-if="it.choice != null"><span class="mono faint">/{{ it.cmd.name }}</span> <b>{{ it.choice }}</b></template>
        <template v-else>
          <span class="mono nm">/{{ it.cmd.name }}<span v-if="it.cmd.arg" class="faint"> &lt;{{ it.cmd.arg }}&gt;</span></span>
          <span class="muted small ds">{{ it.cmd.desc }}</span>
          <span v-if="it.cmd.prompt" class="faint small tag">asks Claude</span>
        </template>
      </button>
    </div>
    </Transition>
    <div v-if="voiceErr" class="att"><span class="small bad">{{ voiceErr }}</span></div>
    <TransitionGroup v-if="images && (imgs.length || pending.length)" name="list" tag="div" class="att">
      <span v-for="(n, i) in imgs" :key="n" class="th">
        <a v-if="isImg(n)" :href="`/api/chat/img/${n}`" target="_blank" rel="noopener"><img :src="`/api/chat/img/${n}`" alt="screenshot"></a>
        <span v-else class="fcard" :title="fileLabel(n)">
          <span class="ftile"><Icon :name="fileIcon(fileLabel(n))" :size="16" /></span>
          <span class="ftxt"><span class="fn">{{ fileLabel(n) }}</span><span class="fm">{{ fileMeta(n) }}</span></span>
        </span>
        <button type="button" :title="$t('ask.removeImage')" :aria-label="$t('ask.removeImage')" @click="imgs.splice(i, 1)"><Icon name="x" :size="12"/></button>
      </span>
      <span v-for="p in pending" :key="'p' + p.id" class="th">
        <span v-if="p.kind === 'img' && !p.err" class="pimg">
          <img :src="p.url" alt="">
          <span class="dim"><span class="spin" /></span>
        </span>
        <span v-else class="fcard" :class="{ err: p.err }" :title="p.name">
          <span class="ftile"><Icon v-if="p.err" name="x" :size="16" /><span v-else class="spin" /></span>
          <span class="ftxt"><span class="fn">{{ p.name }}</span><span class="fm" :class="{ bad: p.err }">{{ p.err || $t('ask.uploading') }}</span></span>
        </span>
        <button type="button" :title="$t('ask.removeImage')" :aria-label="$t('ask.removeImage')" @click="dropPending(p)"><Icon name="x" :size="12"/></button>
      </span>
    </TransitionGroup>
    <div class="line">
      <Icon name="spark" :size="17" class="spark" />
      <textarea
        ref="box" v-model="q" class="q" rows="1" :placeholder="placeholder || 'Ask about your server…'" :enterkeyhint="touch ? 'enter' : 'send'" autocomplete="off"
        @keydown="key" @paste="onPaste" @focus="emit('focus', true)" @blur="emit('focus', false)"
      />
      <template v-if="images">
        <!-- a label opens the picker natively; .click() on a display:none input is ignored by some browsers (iOS Safari) -->
        <label class="btn ghost ico pick" title="attach screenshots or files (or paste / drop them)">
          <input ref="file" type="file" multiple class="vh" @change="onPick">
          <Icon name="clip" :size="16" />
        </label>
      </template>
      <button
        v-if="voice" type="button" class="btn ghost ico mic" :class="{ rec: rec === 'rec' }" :disabled="rec === 'busy'"
        :title="rec === 'rec' ? $t('ask.micStop') : $t('ask.mic')" :aria-label="rec === 'rec' ? $t('ask.micStop') : $t('ask.mic')" @click="mic"
      >
        <span v-if="rec === 'busy'" class="mspin" />
        <span v-else-if="rec === 'rec'" class="mono small">{{ mmss(recSecs) }}</span>
        <Icon v-else name="mic" :size="16" />
      </button>
      <button type="button" class="btn ghost ico" :class="{ on: opts }" :title="$t('ask.options')" :aria-label="$t('ask.options')" :aria-expanded="opts" @click="opts = !opts">
        <Icon name="settings" :size="16" />
      </button>
      <button v-if="busy && queue && (q.trim() || (images && imgs.length))" class="btn primary ico" :title="$t('ask.queue')" :aria-label="$t('ask.queue')" :disabled="!!uploading"><Icon name="send" :size="16" /></button>
      <button v-if="busy" type="button" class="btn ico" :title="$t('ask.stop')" :aria-label="$t('ask.stop')" @click="emit('stop')"><Icon name="stop" :size="15" /></button>
      <button v-else class="btn primary ico" :title="$t('ask.send')" :aria-label="$t('ask.send')" :disabled="(!q.trim() && !(images && imgs.length)) || !!uploading || !models.length"><Icon name="send" :size="16" /></button>
    </div>
    <div v-if="opts" class="opts small">
      <slot name="opts">
      <select v-model="model" title="model">
        <option v-for="m in models" :key="m.name" :value="m.name">{{ m.name }}{{ m.loaded ? ' •' : '' }}</option>
      </select>
      <label class="toggle" title="let the model search the web, read pages and look up the weather"><input v-model="web" type="checkbox"> web</label>
      <label class="toggle" title="let the model reason before answering (slower, better)"><input v-model="think" type="checkbox"> think</label>
      <span v-if="!models.length" class="bad">Ollama unreachable</span>
      </slot>
    </div>
  </form>
</template>

<style scoped>
.askbar { position: relative; }
.cmds { position: absolute; left: 0; right: 0; bottom: calc(100% + 10px); z-index: 20; display: flex; flex-direction: column; max-height: min(320px, 45dvh); overflow-y: auto; padding: 4px; background: var(--panel-2); border: 1px solid var(--line-2); border-radius: var(--radius-sm); box-shadow: 0 8px 28px rgba(0, 0, 0, .45); }
.cmd { display: flex; align-items: baseline; gap: 10px; text-align: left; font: inherit; color: var(--text); background: transparent; border: 0; border-radius: 7px; padding: 7px 10px; cursor: pointer; min-width: 0; }
.cmd.on { background: var(--accent-soft); }
.cmds-enter-active { transition: opacity var(--dur) var(--ease-out), transform var(--dur) var(--ease-out); }
.cmds-leave-active { transition: opacity var(--dur-fast) var(--ease-in), transform var(--dur-fast) var(--ease-in); }
.cmds-enter-from, .cmds-leave-to { opacity: 0; transform: translateY(6px); }
.cmd .nm { flex-shrink: 0; font-size: 13px; }
.cmd .ds { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cmd .tag { flex-shrink: 0; }
.cmd b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 640px) {
  .cmd { flex-wrap: wrap; gap: 2px 8px; padding: 9px 10px; }
  .cmd .ds { flex-basis: 100%; white-space: normal; }
  .cmd .tag { display: none; }
}
.att { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 4px 0 6px 31px; }
.th { position: relative; }
.th img { display: block; height: 56px; max-width: 112px; object-fit: cover; border-radius: var(--radius-sm); border: 1px solid var(--line); }
.pimg { position: relative; display: block; }
.pimg .dim { position: absolute; inset: 0; display: grid; place-items: center; border-radius: var(--radius-sm); background: color-mix(in srgb, var(--bg) 45%, transparent); }
.spin { display: block; width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--line-2); border-top-color: var(--accent); animation: spin .8s linear infinite; }
@media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
.fcard { display: flex; align-items: center; gap: 8px; height: 44px; max-width: 220px; padding: 0 10px; border-radius: var(--radius-sm); border: 1px solid var(--line); background: var(--panel-2); }
.fcard.err { border-color: color-mix(in srgb, var(--bad) 50%, transparent); }
.ftile { display: grid; place-items: center; flex: none; width: 28px; height: 28px; border-radius: 6px; background: var(--panel); color: var(--muted); }
.ftxt { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }
.fn { font-size: 13px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fm { font-size: 11px; color: var(--faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fm.bad { color: var(--bad); }
.th button { position: absolute; top: -6px; right: -6px; width: 18px; height: 18px; border-radius: 50%; border: 1px solid var(--line-2); background: var(--panel-2); color: var(--muted); font-size: 10px; line-height: 1; padding: 0; cursor: pointer; }
.th button { transition: transform var(--dur-fast) var(--ease-out); }
.th button:active { transform: scale(.94); }
@media (pointer: coarse) { .th button { width: 26px; height: 26px; top: -10px; right: -10px; font-size: 12px; } .th button::after { content: ''; position: absolute; inset: -4px; } }
@media (max-width: 640px) { .att { padding-left: 0; } .askbar textarea.q { font-size: 16px; } } /* under 16px iOS zooms in on focus */
.line { display: flex; align-items: flex-end; gap: 6px; }
.line > .spark { align-self: center; }
.spark { color: var(--accent); margin: 0 4px 0 2px; }
.askbar textarea.q { flex: 1; min-width: 0; border: 0; background: transparent; color: var(--text); font: inherit; font-size: 15px; line-height: 20px; padding: 7px 0; outline: none; resize: none; max-height: 200px; overflow-y: auto; transition: height var(--dur-fast) var(--ease-out); }
.askbar textarea.q::placeholder { color: var(--faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } /* one line: the box is measured without it */
/* phone: the text gets the whole width, the buttons drop to their own row below it */
@media (max-width: 640px) {
  .line { flex-wrap: wrap; align-items: center; row-gap: 2px; }
  .askbar textarea.q { order: -1; flex: 1 1 100%; max-height: 40dvh; }
  .line > .spark { margin-right: auto; }
}
.ico { padding: 0; width: 34px; height: 34px; border-radius: var(--radius-sm); }
.pick { display: inline-flex; align-items: center; justify-content: center; cursor: pointer; position: relative; }
.vh { position: absolute; width: 1px; height: 1px; opacity: 0; overflow: hidden; pointer-events: none; }
.mic.rec { width: auto; padding: 0 8px; color: var(--bad); background: var(--bad-soft); animation: mpulse 1.2s ease-in-out infinite; }
@keyframes mpulse { 50% { opacity: .65 } }
.mspin { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--line-2); border-top-color: var(--accent); animation: spin .8s linear infinite; }
.ghost.on { color: var(--accent); background: var(--accent-soft); }
.opts { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 10px 0 2px 31px; color: var(--muted); }
.opts select { padding: 5px 8px; font-size: 12px; max-width: 220px; }
.toggle { display: flex; align-items: center; gap: 5px; cursor: pointer; white-space: nowrap; }
@media (max-width: 640px) {
  .opts { padding-left: 0; }
  .opts select { flex: 1 1 100%; max-width: none; font-size: 16px; }
}
</style>
