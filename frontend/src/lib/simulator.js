/** Calls to the running simulator (backend/api/fleet.py). */

// Empty means the same address as the page, which the dev server passes on.
let base = '';

const trimmed = (address) => String(address).replace(/\/+$/, '');

async function answers(address) {
  try {
    const response = await fetch(`${address}/api/health`, { signal: AbortSignal.timeout(5000) });
    // A static host answers every address with the page itself, so read the body.
    return response.ok && (await response.json()).status === 'ok';
  } catch {
    return false;
  }
}

/**
 * Finds a running simulator and says whether there is one.
 *
 * A Cloudflare quick tunnel gets a new address on every start, so the published
 * site reads the current one from `api-config.json` beside the page.
 */
export async function connect() {
  const addresses = [trimmed(import.meta.env.VITE_API_BASE ?? '')];
  if (import.meta.env.PROD) {
    try {
      const { apiBase } = await (await fetch('api-config.json', { cache: 'no-store' })).json();
      if (/^https?:\/\//.test(apiBase)) addresses.unshift(trimmed(apiBase));
    } catch {
      // No such file: this copy of the site has no simulator published with it.
    }
  }
  for (const address of addresses) {
    if (await answers(address)) {
      base = address;
      return true;
    }
  }
  return false;
}

async function request(path, body) {
  let response;
  try {
    response = await fetch(`${base}/api/fleet${path}`, body === undefined ? undefined : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error('The simulator is not responding. Start it again, then reload this page.');
  }
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    // The simulator words its refusals for a person, so show them as they are.
    const detail = payload?.detail;
    throw new Error(typeof detail === 'string' ? detail : `The simulator refused the request (${response.status}).`);
  }
  return payload;
}

export const startFloor = (setup) =>
  request('/start', {
    floor: setup.floor,
    controller: setup.driver,
    scenario: setup.rules,
    n_robots: Number(setup.robots),
    n_traffic: setup.traffic,
    start_battery: setup.startBattery,
    order_every: setup.orderEvery,
    urgent_share: setup.urgentShare,
    product_mix: setup.productMix,
    seed: 1000,
  });

export const stopFloor = () => request('/stop', {});
export const floorState = () => request('/state');
export const advanceFloor = (ticks) => request('/advance', { ticks });
export const addOrder = (order) => request('/task', order);

/** Live frames until the returned function is called. The stream is the floor's
 *  clock, so closing it pauses the floor. */
export function streamFloor({ tickSeconds, onFrame, onError }) {
  const source = new EventSource(`${base}/api/fleet/stream?tick_seconds=${tickSeconds}`);
  source.onmessage = (event) => onFrame(JSON.parse(event.data));
  source.onerror = () => {
    // Left alone it would reconnect and restart the clock by itself.
    source.close();
    onError(new Error('The connection to the simulator dropped. Press Play to carry on.'));
  };
  return () => source.close();
}
