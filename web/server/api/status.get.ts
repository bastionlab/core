/**
 * what every page's frame needs (layout: CT up count, the Metrics problem badge, live/stale dot), polled from the
 * layout: the overview with the bulky parts left out (ports' listen lists, packages, datasets, net history, GPU
 * processes). alerts() (app/utils/alerts.ts) gives the same answer on it as on the full overview.
 * One shared answer for 8 s, so several open tabs cost one agent call.
 */
let last: { at: number, val: any } | null = null
let inflight: Promise<any> | null = null

export default defineEventHandler(async (event) => {
  if (last && Date.now() - last.at < 8000) return last.val
  inflight ??= overview(event).then((o: any) => {
    const val = {
      time: o.time,
      cts: (o.cts ?? []).map((c: any) => ({ vmid: c.vmid, name: c.name, type: c.type, status: c.status, tags: c.tags })),
      host: o.host && { name: o.host.name, temps: o.host.temps, uptime: o.host.uptime, shutdown: o.host.shutdown },
      gpu: o.gpu && { memUsed: o.gpu.memUsed, memTotal: o.gpu.memTotal },
      pools: o.pools,
      smart: (o.smart ?? []).map((d: any) => ({ dev: d.dev, model: d.model, warn: d.warn })),
      backups: o.backups,
      uptime: o.uptime,
      tailnet: o.tailnet && { authKey: o.tailnet.authKey, nodes: (o.tailnet.nodes ?? []).map((n: any) => ({ name: n.name, keyExpiry: n.keyExpiry })) },
      ports: { cts: Object.fromEntries(Object.entries(o.ports?.cts ?? {}).map(([k, v]: [string, any]) => [k, { serve: (v.serve ?? []).filter((s: any) => s.public) }])) },
      services: (o.services ?? []).map((s: any) => ({ name: s.name, up: s.up, error: s.error })),
    }
    last = { at: Date.now(), val }
    return val
  }).finally(() => { inflight = null })
  return inflight
})
