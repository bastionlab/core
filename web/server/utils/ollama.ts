import type { H3Event } from 'h3'

// The logging proxy (config.json `ollama_proxy`, Cost add-on) is optional: when it stops answering, calls go to the
// AI CT directly so removing Cost (or the proxy dying) never takes all local AI down. Probed at most every 30 s.
const proxy = { down: false, at: 0, busy: false }
function probeProxy(url: string) {
  if (proxy.busy || Date.now() - proxy.at < 30_000) return
  proxy.busy = true
  $fetch('/api/version', { baseURL: url, headers: { 'X-Job': 'dash' }, timeout: 2_000 })
    .then(() => { proxy.down = false }, () => { proxy.down = true })
    .finally(() => { proxy.at = Date.now(); proxy.busy = false })
}
const directUrl = (event?: H3Event) => useRuntimeConfig(event).ollamaUrl || (ctIp('ai') ? `http://${ctIp('ai')}:11434` : '')

/** where Ollama is: the logging proxy when config.json sets `ollama_proxy` and it answers, else the AI CT itself */
export const ollamaBase = (event?: H3Event) => {
  const p = cfg().ollama_proxy
  if (!p) return directUrl(event)
  probeProxy(p)
  return proxy.down ? directUrl(event) || p : p
}

/** call the Ollama API in CT 105 (ai); `job` goes out as X-Job so the proxy can tell the callers apart */
export function ollama<T = any>(event: H3Event, path: string, opts: UpstreamOpts & { job?: string } = {}) {
  const { job, ...rest } = opts
  return upstream<T>('ollama', ollamaBase(event), null, path, 10_000, { ...rest, headers: { 'X-Job': job ?? 'dash' } } as any)
}

// abliterated/uncensored models are for Open WebUI only — never offered or defaulted to on the dashboard
const UNCENSORED = /abliterated|uncensored|heretic/i

/** installed models + what is loaded right now (and how much of it sits in VRAM) */
export async function aiModels(event: H3Event) {
  const [tags, ps] = await Promise.all([ollama(event, '/api/tags'), ollama(event, '/api/ps')])
  const loaded = new Map<string, any>((ps.models ?? []).map((m: any) => [m.name, m]))
  return (tags.models ?? [])
    .map((m: any) => {
      const l = loaded.get(m.name)
      return {
        name: m.name, size: m.size, uncensored: UNCENSORED.test(m.name), family: m.details?.family, params: m.details?.parameter_size, quant: m.details?.quantization_level,
        loaded: l ? { size: l.size, vram: l.size_vram, until: l.expires_at, ctx: l.context_length } : null,
        // keep_alive -1 gives an expiry centuries out: this is the model the warm-model timer holds in
        // VRAM, so it answers instantly and is what the Ask box should default to
        warm: !!l && Date.parse(l.expires_at) - Date.now() > 24 * 3600_000,
      }
    })
    .sort((a: any, b: any) => b.size - a.size)
}
