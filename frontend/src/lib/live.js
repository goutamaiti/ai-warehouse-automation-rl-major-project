/** Calls to the local-only live training API (/api/live). */
import { API_BASE } from './api';

async function call(path, options) {
  const response = await fetch(`${API_BASE}/api/live${path}`, options);
  let body = null;
  try {
    body = await response.json();
  } catch {
    // Empty or non-JSON body: fall through to the status check.
  }
  if (!response.ok) {
    throw new Error(body?.detail ?? `${response.status} ${response.statusText}`);
  }
  return body;
}

/** True when this backend has live training switched on. */
export async function liveAvailable() {
  if (!API_BASE) return false;
  try {
    await call('/status');
    return true;
  } catch {
    return false;
  }
}

export const liveFloors = () => call('/floors');
export const liveStatus = () => call('/status');
export const liveSnapshots = (since) => call(`/snapshots?since=${since}`);
export const liveCurve = (since) => call(`/curve?since=${since}`);
export const liveClip = () => call('/exploration/latest');

export function startLive(scenario, timesteps) {
  return call('/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario, timesteps }),
  });
}

export const stopLive = () => call('/stop', { method: 'POST' });
