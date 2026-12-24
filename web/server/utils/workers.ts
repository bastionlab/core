/**
 * Whether this app process may run background workers (timers that write data, call models or start Claude turns).
 * dash (:3000) runs them; the standby dash-b (:3001) and scratch/test builds must not: two copies on the same SQLite
 * files did every job twice (2026-12-24: Trending's insert failed with UNIQUE constraint). The standby env and the
 * scratch-build recipe both set LEARN_WORKER=0, so that one flag (or DASH_WORKERS=0) turns all of them off; `flag`
 * is a worker's own older switch.
 */
export function workersOff(flag?: string): boolean {
  const env = process.env
  return env.DASH_WORKERS === '0' || env.LEARN_WORKER === '0' || (!!flag && env[flag] === '0')
}
