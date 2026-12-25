# Changelog

What changed in each core release (add-ons keep their own). Newest first.

## Unreleased

### Fixes
- Phone: settings with many choices (e.g. a time) are a dropdown instead of a row of buttons wider than the screen; long Ask hints stay on one line; "Needs attention 7" spacing in Connections.

## 0.1.8 (2026-12-25)

### Fixes
- Chat: the auto model choice sticks within a chat (short follow-ups like "go" no longer drop to Haiku and lose the cache), Auto takes the recommended option instead of stopping to ask, and background subagents get up to 2 h instead of being killed after 10 min.
- Chat turns start about 11k tokens lighter (no claude.ai MCP, no video plugins, no coding-session memory, fewer tools), and the system prompt is re-sent every turn so mode and rule changes reach existing chats.
- Chat: Retry branches from the previous answer instead of asking twice, a message sent while Claude answers is queued, long chats (150k+) offer "summarise and continue", the stall nudge stays quiet while subagents run, and a push arrives when the Claude login expires.
- Hunter strip shows each portal's state (working / failing / paused) and why, and "paused" instead of a false red "stalled" when no search is on.
- Local AI keeps working when the Cost proxy is down or removed, and Cost books each caller under its own job.
- Notifications: new Briefing topic (the daily briefing push never had one, so it never arrived); new topics switch on once for existing devices.
- Switched-off add-ons stop completely (agent modules, background loops and API routes), and one broken add-on no longer stops the agent.
- Much lower server load: the frame polls a light `/api/status`, the overview's slow parts are cached, and container probes use lxc-attach instead of pct exec (one overview refresh 52 s → 12 s CPU, idle agent 13 % → 3 %).
- Old app chunks are pruned on each update (144 MB → 7 MB).
- Backups: add-on `backup:` entries can `exclude:` paths; Mail, Study, Reels, Retro saves and game-server world backups are now included.
- Claude Code profile for headless runs and the Dev picker comes from config.json `claude.profile` / `claude.profiles`.
- Host alerts and Discord messages are in English; deploy.sh no longer puts tokens on a command line.
- Icons: puzzle, layout-dashboard, list-ordered, pickaxe, paw-print, factory.
- New `agent/dash-live-wait` to wait for a live rebuild.
- Read-only chat: `date -s`, `hostname X`, `mount -o remount`, `tree -o`, `xxd -r`, `iconv -o` and `sensors -s` are no longer let through as read-only.
- Local AI: after a reboot, jobs no longer pick an embedding model (bge-m3) and fail with 400.
- Background workers run only in the main app, not twice (the standby copy ran them too).
- Google: the sign-in redirect comes from config.json, and Settings shows an expired Google login as broken instead of "connected".
- Add-ons: publishing a new add-on no longer nests its folder inside itself; the hourly update compares with the marketplace, not a stale checkout, so it pulls again.
- Setup page is translatable (fixes the core CI i18n check).
- Panels are static by default: only long or optional sections fold (Secrets, Backup, Notifications, Discord, Ports, Tailnet). Main content no longer has a chevron.
- Desktop sidebar can collapse to icons or hide completely (a button at the top-left brings it back). Screens up to 1100px start collapsed; the choice is kept per device.
- Settings: Claude login and Remote access moved from Secrets to the Connections tab, and are searchable.

## 0.1.7 (2026-11-29)

### Fixes

- Chat: dropping several files attaches all of them, not just the first; drop anywhere on the chat page (drop area framed in the conversation). Attachments show at once with a preview, upload spinner, file type, size and per-file errors.
- Read-only chat: a `case ... ) cmd` line passed whole without checking the command; it is checked now. Subshells `( ... )`, awk comparisons, `str.replace`/`list.remove`, urllib GETs and read-only sqlite3 in Python now pass.
- Read-only chat no longer blocks reads that set a shell variable (`T=$(cat token); curl ...`), `tailscale serve status`, `lvs`, `ollama ps`, `docker system df`, `bash -n` and a few more.

## 0.1.6 (2026-11-17)

### Features

- Claude sign-in from the browser (Settings, Access, and /login in chat).
- Remote access choice: Tailscale, Headscale, NetBird, WireGuard (own keys, per-device configs) or home network only, in Settings and a first-run setup wizard (/setup: account, remote access, optional Claude login).
- Chat: tool calls and the text between them fold into one "N steps" line per answer, thinking into a quiet "Thought" line, both remembering open/closed; a clearer live line while working and "Done" when finished.
- A "New version available" bar with Reload replaces the silent reload after an update.
- Alerts keep a log (`/var/lib/dash/alerts.json` `log` + `checked`) that add-ons can read; the Alert watch add-on uses it. Read-only chat turns may now also run diagnosis commands: `systemctl --failed`, `smartctl`, `dmesg`, `last`, `pveam list`, `apt list`, `dpkg -l`, `pvenode task`, `timedatectl` (tests in `agent/cc-ro-hook-test`).

### Fixes

- Read-only chat: closed holes in the command check (`git -c`, environment prefixes such as `PAGER=`/`GIT_*`, `systemctl -p <x> restart`, remote `-H`/`-M`).
- Chat sync: a chat skipped during a running turn is fetched again afterwards instead of being lost; chats over 5 MB are reported instead of silently dropped; future timestamps are clamped.
- Chat turns: a stalled stream re-attaches once, then shows as interrupted; Stop clears the working state and reports when the kill failed; a send that timed out attaches to the turn the server started instead of sending it twice.
- Chat files in `/var/lib/dash-claude` are private (0600) and swept daily.
- Overview, Media and Projects answer from a background-refreshed cache (warm calls under 0.1 s instead of 3–8 s).
- Settings, Add-ons, Home, Metrics: confirm before Disconnect/Remove/Clear, busy buttons while saving, error line with Retry instead of an endless skeleton; better contrast for faint text, labels for icon buttons and nav links, larger phone tap targets; a 5th pinned tab explains the 4-tab limit.

## 0.1.5 (2026-11-07)

### Fixes

- Consistency cleanup: no decorative symbols in buttons/links, skeletons instead of "Loading…" blocks, dialogs use the kit danger button.
- Chat: editing a message after interrupting it keeps its attached images and files.

### Features

- Motion: shared motion tokens and a global reduced-motion rule; buttons press down; the command palette, jobs tray and confirm card fade and rise in and out as one sheet; toasts glide; list rows and page changes ease in; progress bars scale instead of resizing; keyboard focus rings on every control; hover styles only on devices with a mouse (one build-time rule moves every :hover into a hover media query, add-ons and skins included); segmented controls, chips, pill buttons and tappable rows press down and ease their colours; one shared spinner and the same durations and easings everywhere; the open section of a tabbed page fades in with a small rise on every skin; the Ask box eases to its new height as you type and when you send; settings search results and the jobs button animate in and out; meters keep clean ends at low values. Chat: the context ring sweeps to its value, the more menu animates, the assistant button glides with the phone tab bar, new messages rise in, the phone chat list slides in from the side, and the slash menu, questions dock, jump button, context popover, queued messages and attachments animate; long chats render faster while an answer streams.
- Phone: the bottom tab bar slides away while you type or swipe up and gives its space back to the page; it only comes back when you tap the handle at the bottom edge (stock tab bar only).
- Installable as an app: web manifest + icons, so Chrome/Samsung Internet's "Install app" opens Bastion full-screen without the address bar.
- Add-ons can take posts from devices without a browser under `/api/ingest/<id>/`: still tailnet/LAN only, the handler checks its own device token.
- Tab rows: one shared usePageTabs behaviour; on a phone, closed tabs show only their icon when the row would not fit (stock, Material You, Blocky, Synthwave, Tactical, Win11). Settings: narrower content column on desktop and short motion when switching category.

## 0.1.4 (2026-11-01)

- Maintenance and small fixes.

## 0.1.3 (2026-11-01)

- Fixes: no more hardcoded install values for a fresh box: the Proxmox node name, ZFS pools and sanoid/syncoid units are detected (or set under `storage` in config.json), the Caddy LAN name comes from `lan.hostname`, AI prompts list this install's own CTs, and missing snapshot units no longer show as failed backups.

- Features: Settings reads like a proper settings page: a title, connections grouped into "Needs attention" and "Working", add-on options as label-left / control-right rows, warning-coloured tab badges, and search labels that are translated.
- Features: the sidebar and phone menu order can be changed by dragging (Settings → Add-ons → Sidebar order, a separate order per phone / tablet / desktop).
- Features: code blocks in chat and notes are syntax-highlighted (keywords, strings, comments, numbers; no extra dependency).
- Fixes: the Immich, Jellyfin and Audiobookshelf tiles link their tailnet names (https://immich.<tailnet>, https://jellyfin.<tailnet>, https://books.<tailnet>) instead of LAN addresses, so they open the same away from home; health is still checked on the LAN port.
- Add-ons → Marketplace: search plus Add-ons / Designs / Widgets filter chips; published designs are browsable there. Installed gets the same sections (Add-ons, Designs, Widgets), search and an On/Off filter.

## 0.1.2 (2026-10-27)

### Features

- Chat: with the Voice add-on, the read-aloud button on an answer starts a hands-free loop (read it, listen, send, read the reply); a strip above the composer shows what it heard with Cancel / Send now.

### Fixes

- Updates no longer drop the app: a second instance (dash-b, :3001) takes the traffic while the main one restarts; the rebuilt tree is swapped in whole, and tabs still on the old build keep their files.
- Phone: switching tabs was laggy; the bottom tab bar no longer uses a blurred backdrop (it repainted on every switch), it is a solid bar now.

### Features

- Metrics → Network: live download/upload (10 min graph) and a Test speed button.
- Fewer emojis: line icons (lucide, generated by `scripts/gen-icons`) replace emoji and symbols in the UI, AI prompts and push/Discord titles no longer use them, and `scripts/emoji-lint` keeps new ones out.
- Chat: background shells a Claude turn starts show as pills under the answer ("waiting for background shells", count in the live line); tap one for its live output.
- Offline mode: the app opens and shows the last data without a connection; notes, habits, kanji, chats and other local edits made offline are queued and synced when back online.
- New Cost add-on: Claude usage at API list prices (and what Haiku/Sonnet save vs all-Opus), local AI value, GPU and server electricity; Home card
- Chat: folders in the sidebar (move a chat to a folder, new folder, collapse), a "Sort all" button, and the local model files each new chat after its first answer; scheduled-task chats go to "⏰ Tasks"
- Chat: a Sources box under answers with the pages Claude or the local model used, as tappable chips
- Chat: memory. Facts the local model suggests ("Remember this?", confirm first) or `/remember` are kept in CT 104 and added to every Claude and local-model turn (not in incognito chats); `/forget`, and a Memory panel in the chat ⋯ menu to edit, pin and delete
- Chat: `/note <inform|build|delete|adjust> <title>` in one message; the popup offers the verbs, then the note titles. `adjust` takes its change after a `|`; `delete` asks yes/no first

### Fixes

- Chat (phone): the text box takes the full width with the action buttons on their own row below it
- Chat: with Auto on, a message the router sends plan-first no longer tells Claude that Auto is off

## 0.1.1 (2026-10-27)

### Features

- Chat: Auto model and effort. A Haiku router sizes each message and picks the lead model, effort, team on/off and plan-first (capped at Opus medium); /model or /effort still override
- Page sections as one row of tabs at the top (`<PageTabs>` + `usePageTab`, open tab in the URL as `?s=`): Settings (5 categories + search), Metrics, Add-ons, and the hunters' Matches / Saved / Rejected / Searches
- Skins: a design can name a skin add-on that replaces the nav, backdrop, page frame, panels, stats, cards and page tabs
- Settings → Install: this box's `config.json` grouped and explained, each change approved and run via `config_set`
- Skins: the phone tab bar's four pins are shared by every look (`useNavPins`) and editable in each skin; skins can restyle icons and use a one-colour emoji font (`Bastion Emoji`)
- `CHANGELOG.md`, filled from these Unreleased notes on every release
- Chat (ideas from Odysseus): queue messages while Claude works, a stall warning with Nudge/Stop, edit a message or branch a chat (Claude sessions fork at that answer), context ring + Compact (`/compact`), voice input via Whisper on the 3060, ↑ recalls earlier messages, keys/passwords in answers blurred until tapped, in-app links like `/notes?n=4`
- Chat team mode: the chosen Claude model leads and hands reading/editing to cheaper subagents (scout/builder/checker on Haiku/Sonnet, Opus reviewer) when a task is big; tokens per model under each answer; `agent/local-sum` lets them have the local model read long logs for free
- Chat: push when Claude is done or waits for you (topic Chat), Plan → Execute, scheduled tasks (⏰, results as a chat, quiet unless something needs you), Compare models blind, read aloud (Kokoro on the 3060), save to Notes, Markdown export, incognito chats, action row sorted by what you use

### Fixes

- Chat voice input: the site's Permissions-Policy blocked the microphone (`microphone=()` → `microphone=(self)`)
- Chat voice input: the local model tidies the Whisper transcript (fillers, false starts, "wait no" corrections), raw text on any failure
- Read aloud starts within about a second: the summary streams and is spoken sentence by sentence, the first chunk is one sentence, and the summary no longer makes Ollama reload the warm model with a different context size
- Read aloud: long answers are read as a short summary by the local model; "read it all" behind ··· reads every word
- Chat: sending while Claude is still answering brings the running turn back instead of an error
- Live apply: the agent compile check works on newer Python (no `.pyc` to `/dev/null`)

## 0.1.0 (2026-10-25)

First tagged release, named Bastion (AGPL-3.0).

### Features

- Accounts: password + passkey + TOTP, roles (owner / admin / member / viewer) and invites in Settings → Users
- Core releases: `VERSION`, `scripts/release`, Add-ons → Core with stable / beta channels, changelog and one-tap rollback; add-ons declare the core range they need
- Settings → Backup: nightly, encrypted secrets, restore with preview, `install.sh --from-backup` for a new host
- No deploy step: `dash-live` applies every edit; the Deploy button only ships to GitHub
- i18n (`@nuxtjs/i18n`) with language, date and money format per login
- ⌘K command palette, jobs tray and toasts, skeleton loading, editable Home, Web Push per topic

<!-- Before 0.1.0 nothing was tagged: the sections below are checkpoints rebuilt from the git history. -->

## 0.0.5 (2026-10-24): Marketplace

- Every tab is an add-on in `addons/<id>/`; the core is Home, Metrics, Add-ons and Settings
- Install / Update / Remove on /addons, Publish button with a checked auto-merge, hourly auto-update
- Safety scan before every install; add-on apps in their own CT (`backend-install`)
- Settings page: all connections in one list, `config.json` editing, per-add-on fields; Secrets inventory with PIN change and token rotation
- `install.sh` for a fresh Proxmox host; no hardcoded install values (`/etc/dash/config.json`)
- LAN access through Caddy, with the service worker falling back between addresses
- Learn and Game servers tabs; the whole UI in English with shared controls

## 0.0.4 (2026-10-22): Money and security

- Money: tabs, spending calendar, 12-month trend, net worth, forecast, unusual charges, income and shared subscriptions, CSV export
- Discord as the one notification channel, a webhook per topic (Telegram removed)
- Owner tailnet login gate, same-origin writes, security headers
- Chats sync across devices; send Claude any file up to 20 MB
- Agent split into modules; one shared hunter view for Deals / Flats / Jobs
- Flats and Jobs search France too, with a profile or CV per search

## 0.0.3 (2026-10-20): Phone, Notes, Chat

- Phone nav: four pinned tabs + a More sheet
- Notes: quick capture with images, tidied into notes by the local model
- Chat: Claude Code on pve in read-only or auto mode, questions as buttons, / commands, working dots on the nav
- PIN lock in front of the whole API
- Jobs: CV upload, searches, matched postings with apply links
- Money: Firefly III ledger, bank + Trade Republic, categories, subscriptions
- Metrics ops panel: backup results, disk health, service uptime with restart
- Habits tab

## 0.0.2 (2026-10-19): Redesign, Flats, Dev

- Dark-only redesign: less text, collapsible panels
- Flats: rental flat hunter with saved flats, landlord message drafts and gone-ad checks
- Dev: Ship tab, a web terminal per dev box, live pane mirror
- Deals: warning pill on listings from brand-new seller accounts

## 0.0.1 (2026-09-20): First dashboard

- Agent on pve + Nuxt app in CT 104; Apps, Media, Dev, Metrics and Chat pages; bento home
- Dev: GitHub panel, create repos, side tmux view
- Deals: the Kleinanzeigen hunter feed with searches, AI verdicts and Abholen / Versand filters
