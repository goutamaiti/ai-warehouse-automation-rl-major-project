import recordingUrl from '../../../data/recorded_run.json?url';

/** Adds the size of the floor, which the simulator leaves to its plan. */
export const withSize = (layout) => ({ ...layout, height: layout.grid.length, width: layout.grid[0].length });

/** The committed run (scripts/record_run.py), given back in the shape of the
 *  simulator's own frames so that one page draws both. */
export async function loadRecording() {
  const response = await fetch(recordingUrl);
  if (!response.ok) throw new Error('The recorded run could not be loaded.');
  const { setup, layout, robot_keys: keys, seconds_per_frame: gap, frames } = await response.json();
  const orders = new Map();
  const full = frames.map((frame) => {
    // Orders are only recorded when they change.
    frame.orders.forEach((order) => orders.set(order.id, order));
    return {
      ...frame,
      orders: [...orders.values()],
      robots: frame.robots.map((row) => Object.fromEntries(keys.map((key, i) => [key, row[i]]))),
    };
  });
  return { setup, layout: withSize(layout), gap, length: full.length, frameAt: (i) => full[i] };
}
