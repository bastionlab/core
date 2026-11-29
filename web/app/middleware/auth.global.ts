/** ask the server once per page load whether the session is good and which role it has; a 401 later (cookie expired) goes through plugins/locked.ts */
export default defineNuxtRouteMiddleware(async (to) => {
  // a share link (dash-share): only the Puzzles page, no session, no nav (layouts/share.vue)
  const share = useState<string | null>('share', () => null)
  if (share.value) return to.path === '/puzzles' ? undefined : navigateTo('/puzzles')
  if (to.path === '/login') return
  const ok = useState('auth:ok', () => false)
  const role = useState<string | null>('auth:role', () => null)
  if (ok.value && role.value) return
  const s: any = await $fetch<{ ok: boolean, role: string | null }>('/api/auth/status').catch(e => (e?.data?.offline ? 'offline' : { ok: false, role: null }))
  // the public door (Funnel :8443) is for share links only: if the app can't say so, show the bare "not reachable" page, never /login
  if (location.port === '8443' && s?.share === undefined) {
    share.value = 'puzzles'
    useState('share:down', () => false).value = true
    return to.path === '/puzzles' ? undefined : navigateTo('/puzzles')
  }
  if (s === 'offline') return // no connection and no cached answer: open the app, the state is checked again once online
  if (s.share) {
    share.value = s.share // auth:ok stays false: owner-only plugins (assistant, …) key off it and must not start for a visitor
    return to.path === '/puzzles' ? undefined : navigateTo('/puzzles')
  }
  if (!s.ok) return navigateTo({ path: '/login', query: to.fullPath !== '/' ? { next: to.fullPath } : {} })
  ok.value = true
  role.value = s.role ?? 'owner'
  // a fresh install (no account yet, setup never finished) goes to the wizard once
  if (!s.accounts && to.path !== '/setup' && !import.meta.server) {
    const st: any = await $fetch('/api/setup').catch(() => null)
    if (st && !st.accounts && !st.done) return navigateTo('/setup')
  }
})
