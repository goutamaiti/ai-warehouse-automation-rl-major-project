import recordingUrl from '../../../data/fleet/recorded_run.json?url';

const mean = (values) =>
  values.length ? Math.round((values.reduce((a, b) => a + b, 0) / values.length) * 10) / 10 : null;

/** The committed run (scripts/run_fleet_studies.py recorded_run), given back in
 *  the shape of the simulator's own frames so that one page draws both. */
export async function loadRecording() {
  const response = await fetch(recordingUrl);
  if (!response.ok) throw new Error('The recorded run could not be loaded.');
  const recording = await response.json();
  return {
    layout: recording.layout,
    seed: recording.seed,
    length: recording.frames.length,
    frameAt: (tick) => frameAt(recording, tick),
  };
}

function frameAt({ frames, orders, critical_battery: critical }, tick) {
  const requests = orders.map((order) => {
    const status = tick >= order.delivered ? 'delivered' : tick >= order.assigned ? 'assigned' : 'waiting';
    return { ...order, status, robot_id: status === 'waiting' ? null : order.robot_id };
  });
  const delivered = requests.filter((request) => request.status === 'delivered');
  const robots = frames[tick].map(([row, col, battery, alive, moves, blocked], id) => {
    const order = requests.find((request) => request.robot_id === id && request.status === 'assigned');
    const carrying = Boolean(order) && tick >= order.picked;
    return {
      id,
      position: [row, col],
      battery,
      battery_state: battery <= critical ? 'critical' : 'ok',
      alive: Boolean(alive),
      carrying,
      task: order ? { ...order, status: carrying ? 'picked_up' : 'pending' } : null,
      counters: {
        moves,
        blocked_by_robot: blocked,
        tasks_delivered: delivered.filter((request) => request.robot_id === id).length,
      },
    };
  });
  return {
    ticks: tick,
    robots,
    requests,
    obstacles: [],
    events: delivered.filter((order) => order.delivered === tick).map((order) => [order.robot_id, 'delivery']),
    fleet: {
      tasks_delivered: delivered.length,
      blocked_by_robot: robots.reduce((sum, robot) => sum + robot.counters.blocked_by_robot, 0),
      stalled_robots: [],
    },
    // Every order in this run was placed at step 0.
    queue: {
      waiting: requests.filter((request) => request.status === 'waiting').length,
      mean_turnaround: mean(delivered.map((order) => order.delivered)),
    },
  };
}
