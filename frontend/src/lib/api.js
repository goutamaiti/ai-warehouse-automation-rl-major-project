/**
 * Data access for the dashboard.
 *
 * Two sources, in this order:
 *  1. Static replays and result files copied out of ../data at build time.
 *     This is what the deployed (Vercel) site uses and it always works.
 *  2. The FastAPI backend, used only when VITE_API_BASE or api-config.json names it. It adds
 *     live episode runs on top of the static data.
 */

const clean = (base) => String(base).replace(/\/+$/, '');

// Live bindings: loadRuntimeConfig() may replace them before the app renders.
export let API_BASE = clean(import.meta.env.VITE_API_BASE ?? '');
export let backendConfigured = API_BASE.length > 0;

/**
 * Reads `api-config.json` next to the page, if the host put one there.
 *
 * A Cloudflare quick tunnel gets a new address every time it starts, so the
 * deployed site cannot have the API address baked in at build time. Publishing
 * a one-line `{"apiBase": "https://..."}` file is enough to point the site at
 * the current tunnel. Without the file the build-time VITE_API_BASE is used.
 */
export async function loadRuntimeConfig() {
  try {
    const response = await fetch('api-config.json', { cache: 'no-store' });
    if (!response.ok) return;
    const config = await response.json();
    if (typeof config.apiBase !== 'string' || !/^https?:\/\//.test(config.apiBase)) return;
    // The tunnel lives only while the laptop serving it is on. Use it only if it
    // answers now; otherwise the visitor gets the static site, not broken buttons.
    const base = clean(config.apiBase);
    const health = await fetch(`${base}/api/health`, { signal: AbortSignal.timeout(5000) });
    if (health.ok) {
      API_BASE = base;
      backendConfigured = true;
    }
  } catch {
    // No file, no answer, or the dev server answered with the page itself: keep the default.
  }
}

async function getJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText} for ${url}`);
  }
  return response.json();
}

/** Index of every replay and result file bundled with the site. */
export function loadIndex() {
  return getJson('data/index.json');
}

export function loadEpisode(id) {
  return getJson(`data/episodes/${encodeURIComponent(id)}.json`);
}

export function loadResult(id) {
  return getJson(`data/results/${encodeURIComponent(id)}.json`);
}

/** A measured fleet study, or the recorded run shown on the home page. */
export function loadFleetStudy(id) {
  return getJson(`data/fleet/${encodeURIComponent(id)}.json`);
}

/** Returns the backend health payload, or null when no backend is reachable. */
export async function checkBackend() {
  if (!backendConfigured) return null;
  try {
    return await getJson(`${API_BASE}/api/health`);
  } catch {
    return null;
  }
}

export function loadScenarios() {
  return getJson(`${API_BASE}/api/scenarios`);
}

/**
 * Ask the backend to run one episode now and return its recording.
 * `layout`, when given, overrides the named scenario's own map with a
 * user-drawn grid of CellType integers - every other rule (battery, reward,
 * obstacles, step budget) still comes from `scenario`.
 */
export function runLiveEpisode({ scenario, controller, seed, layout }) {
  return getJson(`${API_BASE}/api/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario, controller, seed, layout: layout ?? null }),
  });
}
