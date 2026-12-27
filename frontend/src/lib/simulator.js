/** Calls to the running simulator (backend/main.py). */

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
    response = await fetch(`${base}/api${path}`, body === undefined ? undefined : {
      method: 'POST',
      headers: { 'Content-Type': body instanceof Blob ? 'application/octet-stream' : 'application/json' },
      body: body instanceof Blob ? body : JSON.stringify(body),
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
    driver: setup.driver,
    floor: setup.floor,
    robots: Number(setup.robots),
    people: setup.people,
    vision: setup.vision,
    speed_limit: setup.speedLimit,
    start_battery: setup.startBattery,
    first_orders: setup.firstOrders,
    order_every: setup.orderEvery,
    urgent_share: setup.urgentShare,
    product_mix: setup.productMix,
    seed: Math.floor(Math.random() * 1e6),
  });

/** Saved designs with their results, and the styles that can be generated. */
export const listFloors = () => request('/floors');
export const generateFloor = (choice) => request('/floors/generate', choice);
export const saveFloor = (name, drawing) => request('/floors', { name, drawing });
/** A picture or text file as a design. ``width`` is in metres. */
export const readFloor = (file, width) => request(`/floors/read?width=${Math.round(width)}`, file);
export const startFloorTest = (floor) => request('/floors/test', { floor });
export const stopFloorTest = () => request('/floors/test/stop', {});
export const floorTestState = () => request('/floors/test');

export const stopFloor = () => request('/stop', {});
export const skipAhead = (minutes) => request('/skip', { minutes });
export const addOrder = (order) => request('/order', order);
export const addRandomOrders = (count, urgent = null) => request('/orders', { count, urgent });
/** From now on, frames carry what this robot sees. Null for none. */
export const watchRobot = (robot) => request('/watch', { robot });

/** Live frames until the returned function is called. The stream is the floor's
 *  clock, so closing it pauses the floor. */
export function streamFloor({ speed, onFrame, onError }) {
  const source = new EventSource(`${base}/api/stream?speed=${speed}`);
  source.onmessage = (event) => onFrame(JSON.parse(event.data));
  source.onerror = () => {
    // Left alone it would reconnect and restart the clock by itself.
    source.close();
    onError(new Error('The connection to the simulator dropped. Press Play to carry on.'));
  };
  return () => source.close();
}
