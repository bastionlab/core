<script setup lang="ts">
/** one Discord webhook per channel of the homelab server; deals, flats, jobs, money and host alerts post there */
const { data, refresh } = useFetch<any>('/api/discord')
const urls = reactive<Record<string, string>>({})
const msg = reactive<Record<string, string>>({})
const good = reactive<Record<string, boolean>>({})
const busy = ref('')
const { armed, arm } = useArm()
const { t } = useI18n()
async function call(channel: string, body: any) {
  busy.value = channel; msg[channel] = ''; good[channel] = false
  try { return await $fetch<any>('/api/discord', { method: 'POST', body: { channel, ...body } }) }
  catch (e: any) { msg[channel] = e?.data?.statusMessage || e?.message } finally { busy.value = '' }
}
async function save(ch: string, url: string) {
  const r = await call(ch, { url })
  if (!r) return
  urls[ch] = ''
  const off = Object.entries(r.pushed || {}).filter(([, ok]) => !ok).map(([ct]) => ct)
  good[ch] = true
  const done = url ? t('discord.saved') : t('discord.removed')
  msg[ch] = off.length ? t('discord.unreached', { what: done, cts: off.join(', ') }) : done
  refresh()
}
async function test(ch: string) { const r = await call(ch, { action: 'test' }); if (r) { good[ch] = !!r.sent; msg[ch] = r.sent ? t('discord.testSent') : t('discord.sendFailed') } }
const count = computed(() => (data.value?.channels || []).filter((c: any) => c.set).length)
</script>

<template>
  <Panel title="Discord" :sub="$t('discord.sub', { n: count })" fold="closed">
    <p class="small muted">{{ $t('discord.hint') }}</p>
    <div v-for="c in data?.channels || []" :key="c.key" class="ch">
      <div class="head">
        <b>#{{ c.key }}</b>
        <span class="small faint">{{ $t(`discord.ch.${c.key}`) }}</span>
        <span class="small" :class="c.set ? 'ok' : 'muted'">{{ c.set ? c.name || $t('discord.connected') : $t('discord.notSet') }}</span>
      </div>
      <div class="row">
        <input v-model="urls[c.key]" :placeholder="$t('discord.placeholder')" autocomplete="off" spellcheck="false">
        <button class="btn primary" :disabled="!!busy || !urls[c.key]?.trim()" @click="save(c.key, urls[c.key].trim())">{{ $t('common.save') }}</button>
        <button v-if="c.set" class="btn" :disabled="!!busy" @click="test(c.key)">{{ $t('discord.test') }}</button>
        <button v-if="c.set" class="btn" :class="{ sure: armed === c.key }" :disabled="!!busy" @click="arm(c.key) && save(c.key, '')">{{ armed === c.key ? t('common.sure') : t('discord.remove') }}</button>
      </div>
      <p v-if="msg[c.key]" class="small" :class="good[c.key] ? 'ok' : 'bad'">{{ msg[c.key] }}</p>
    </div>
  </Panel>
</template>

<style scoped>
.ch { margin-top: 14px; }
.head { display: flex; gap: 4px 10px; align-items: baseline; flex-wrap: wrap; }
.row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }
.row input { flex: 1; min-width: 180px; padding: 6px 10px; font-family: var(--mono); }
p { margin: 0; }
</style>
