import type { H3Event } from 'h3'

/** call the deals API (Hunters backend); it owns the SQLite file, we only ever read it or post a search */
export function deals<T = any>(event: H3Event, path: string, opts: UpstreamOpts = {}) {
  const { dealsUrl, dealsToken } = useRuntimeConfig(event)
  return upstream<T>('deals', dealsUrl, dealsToken, path, 15_000, opts)
}

/**
 * POST to the deals API and pipe its streamed answer (NDJSON) through. `connectTimeout` covers the wait for the
 * first byte only: a long stream is fine, a backend that never answers is not. Closing the page aborts it.
 */
export async function dealsStream(event: H3Event, path: string, body: any, contentType: string, connectTimeout = 20_000) {
  const { dealsUrl, dealsToken } = useRuntimeConfig(event)
  const ctl = new AbortController()
  event.node.req.on('close', () => ctl.abort())
  const timer = setTimeout(() => ctl.abort(), connectTimeout)
  let res: Response
  try {
    res = await fetch(`${dealsUrl}${path}`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${dealsToken}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: ctl.signal,
    })
  } catch (e: any) {
    throw createError({ statusCode: 502, statusMessage: `deals: ${ctl.signal.aborted ? 'no answer' : e?.message}` })
  } finally {
    clearTimeout(timer)
  }
  if (!res.ok || !res.body) {
    let detail = ''
    try { detail = (await res.json())?.detail } catch {}
    throw createError({ statusCode: res.status === 400 ? 400 : 502, statusMessage: detail || `deals: ${path} failed (${res.status})` })
  }
  setResponseHeaders(event, { 'Content-Type': contentType, 'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no' })
  return sendStream(event, res.body)
}
