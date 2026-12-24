/**
 * 1. tailnet identity: `tailscale serve` stamps every request from a person's device with Tailscale-User-Login.
 *    Only the owner's login gets in; tagged devices (the other CTs) carry no login and are turned away, so a
 *    compromised service box can't even reach the PIN screen. Commands inside the CT itself still pass, and so
 *    does the home network through Caddy (fromLan) — those still need the PIN like everyone else.
 * 2. every API route needs a session (account or PIN), except the login endpoints themselves, and the role the
 *    route asks for (server/utils/access.ts, shared/utils/roles.ts). Other tailnet people only get to the
 *    sign-in page when the owner allows guests (Settings → Users).
 * 2b. /api/ingest/* is for devices (phone, PC script) that post without a browser: it skips the origin and session
 *    checks above but still passed the tailnet/LAN gate; each handler there must check its own device token.
 * 2c. a share link (fromShare, utils/auth.ts) is handled first and only reaches the Puzzles API
 * 3. writes must come from the dashboard's own origin (SameSite=strict alone lets sibling *.ts.net apps through)
 * 4. a switched-off add-on's API answers 404 (offApiOwner, utils/addons.ts)
 */
export default defineEventHandler((event) => {
  // a share-link visit sees the Puzzles add-on and nothing else (fromShare); each visitor gets its own puzzle state (puzzles-guests.db, keyed by the hashed x-dash-share-visitor cookie), never the owner's
  const share = fromShare(event)
  if (share) {
    event.context.share = share
    event.context.inside = false
    const p = event.path.split('?')[0]!
    if (!p.startsWith('/api/')) return
    if (event.method !== 'GET' && event.method !== 'HEAD' && !sameOrigin(event)) throw createError({ statusCode: 403, statusMessage: 'cross-origin write' })
    if (p === '/api/puzzles' || p.startsWith('/api/puzzles/') || (event.method === 'GET' && (p === '/api/auth/status' || p === '/api/locale'))) return
    throw createError({ statusCode: 403, statusMessage: 'not part of the shared link' })
  }
  const inside = fromInsideCt(event)
  event.context.inside = inside
  const guest = tailnetGuests() && !!event.node.req.headers['tailscale-user-login']
  if (!inside && !ownerLogin(event) && !fromLan(event) && !guest) throw createError({ statusCode: 403, statusMessage: 'not on the owner\'s tailnet login' })
  const path = event.path.split('?')[0]!
  if (!path.startsWith('/api/')) return
  // device ingest (add-ons, e.g. life): no browser session or Origin; the handler checks the device token. Plain path
  // characters only, so nothing like `..` or `%2f` can ride the prefix into another route
  if (/^\/api\/ingest\/[\w\-/]*$/.test(path)) return
  if (event.method !== 'GET' && event.method !== 'HEAD' && !inside && !sameOrigin(event))
    throw createError({ statusCode: 403, statusMessage: 'cross-origin write' })
  if (path.startsWith('/api/auth/')) return
  const sess = session(event)
  if (sess) event.context.uid = sess.uid
  else if (!inside) throw createError({ statusCode: 401, statusMessage: 'locked' })
  const need = roleFor(path, event.method)
  if (!atLeast(roleOf(event), need)) throw createError({ statusCode: 403, statusMessage: `needs the ${need} role` })
  // 4. a switched-off add-on's API is gone until it is switched back on (/addons), like its pages
  const offId = offApiOwner(path)
  if (offId) throw createError({ statusCode: 404, statusMessage: `the ${offId} add-on is switched off` })
})
