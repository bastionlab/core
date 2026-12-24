/** Claude on pve (agent /claude/*): send starts a turn in its own systemd unit, stop ends the chat's running turn, usage refreshes the plan numbers */
// the chat page's side panel (```file:NAME fences): said once in the system prompt instead of in every message
const PANEL = 'Side panel: when you draft text or code the owner will keep working on, or give several files or variants, put each in its own fenced block whose info string is file:NAME (for example ```file:parser.py or ```file:letter-v2.md). The panel shows it, so keep the chat text short and do not repeat the content. Sending the same name again replaces that file.'
export default defineEventHandler(async (event) => {
  const action = getRouterParam(event, 'action')
  if (action === 'usage') return agent(event, '/claude/usage', { method: 'POST' }) // fresh numbers via a one-word Haiku call
  if (action !== 'send' && action !== 'stop') throw createError({ statusCode: 404 })
  const { chat, session, prompt, auto, model, effort, images, fork, team, plan, push, incognito, nonce, ctx, panel } = (await readBody(event)) ?? {}
  const memory = [incognito === true ? '' : chatMemory(), panel === true ? PANEL : ''].filter(Boolean).join('\n\n')
  // team: true / false = the chat's switch, 'auto' = the router decides. team_auto tells the agent; one that doesn't
  // know it yet reads team: true, so "auto" behaves like the old default (on)
  return agent(event, `/claude/${action}`, { method: 'POST', body: { chat, session, prompt, auto: auto === true, model, effort, images: chatImages(images), fork, team: team === true || team === 'auto', team_auto: team === 'auto', plan: plan === true, push: push !== false, ctx: chatCtxFor(event, ctx), nonce: typeof nonce === 'string' ? nonce.slice(0, 64) : undefined, memory } })
})
