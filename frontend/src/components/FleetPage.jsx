import { useCallback, useEffect, useRef, useState } from 'react';

import FleetCanvas from './FleetCanvas';
import { useMapTheme } from '../lib/mapTheme';
import {
  addProduct,
  advanceFleet,
  backendConfigured,
  fleetState,
  startFleet,
  stopFleet,
  streamFleet,
} from '../lib/fleetApi';

/**
 * The live warehouse floor: several robots, a shared queue, and a card for
 * giving them orders.
 *
 * This page is explicitly a *demonstration*, not a measurement, and says so -
 * its numbers depend on how long it has been left running and when someone
 * added a product. The measured results live on the other tab and come from
 * fixed seeds through the offline pipeline.
 */

const FLOORS = [
  { id: 'default', label: 'Small floor, 21×15' },
  { id: 'rmfs', label: 'Large fulfilment floor, 46×30' },
];

const SCENARIOS = [
  { id: 'default', label: 'Standard battery' },
  { id: 'dynamic_obstacles', label: 'Standard battery, moving traffic' },
  { id: 'battery_tuned', label: 'Tight battery for the small floor' },
  { id: 'battery_large_floor', label: 'Tight battery for the large floor' },
];

/** Rules a floor cannot run. The battery rules were sized for the 21×15 floor:
 *  30 moves on the starting charge, 67 on a full one. On the 46×30 floor the
 *  median charger → pickup → station → charger cycle is 66 moves and only 160
 *  of 306 pick points fit a full battery, so every robot runs flat. The large
 *  floor has its own rules, scaled to that cycle. */
const UNSUPPORTED = { rmfs: ['battery_tuned'], default: ['battery_large_floor'] };

const supports = (floorId, scenarioId) => !(UNSUPPORTED[floorId] ?? []).includes(scenarioId);

const DRIVERS = [
  { id: 'astar', label: 'Route planner (A*)' },
  { id: 'marl', label: 'Team-trained AI (multi-agent RL)' },
  { id: 'ppo', label: 'AI trained alone (PPO), small floor only' },
];

/** The trained policy has only ever seen the 21×15 floor. */
const supportsDriver = (floorId, driverId) => driverId !== 'ppo' || floorId === 'default';

/** The most robots the team-trained AI was tested with on each floor. */
const TEAM_LIMIT = { default: 8, rmfs: 20 };

/** Rules PPO can work under. On the tight battery most robots run flat. */
const POLICY_RULES = ['default', 'dynamic_obstacles'];
const driverAllows = (driverId, scenarioId) =>
  driverId !== 'ppo' || POLICY_RULES.includes(scenarioId);

/** The one-click example: a floor and battery that were measured to work. */
const EXAMPLE = {
  floor: 'rmfs',
  scenario: 'battery_large_floor',
  nRobots: 10,
  orders: 20,
  controller: 'astar',
};

/** What a request is doing right now, in words, from the frame alone. */
function requestStatus(request, robots) {
  if (request.status === 'delivered') {
    return `delivered by robot ${request.robot_id}`;
  }
  if (request.status === 'failed') return 'failed';
  if (request.status === 'waiting') return 'waiting for a robot';
  const robot = robots.find((r) => r.id === request.robot_id);
  if (robot && robot.alive === false) return `robot ${request.robot_id} ran out of charge`;
  return robot?.task?.status === 'picked_up'
    ? `robot ${request.robot_id} carrying it to the station`
    : `robot ${request.robot_id} on its way to the pickup`;
}

/** Why a floor stopped, and that it cannot simply carry on. */
function stopMessage(reason, driver) {
  if (!reason?.includes('deadlocked')) return `The floor stopped: ${reason}.`;
  const why = driver === 'ppo' ? ' These robots were trained alone, so neither gives way.' : '';
  return `The robots jammed and none can move, so this run has ended.${why}`;
}

/** Every product ever queued, in the order it was added, ticked off once delivered. */
function QueueTable({ requests, robots }) {
  if (!requests?.length) {
    return (
      <p className="queue-empty">
        No orders yet. Add some on the card to the right.
      </p>
    );
  }
  const ordered = [...requests].sort((a, b) => a.id - b.id);
  const done = ordered.filter((r) => r.status === 'delivered').length;
  return (
    <div className="queue">
      <h3>
        Orders <span className="queue-count">{done} of {ordered.length} delivered</span>
      </h3>
      <div className="queue-scroll">
        <table className="queue-table">
          <thead>
            <tr>
              <th aria-label="delivered" />
              <th>#</th>
              <th>Robot</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((request) => {
              const delivered = request.status === 'delivered';
              return (
                <tr key={request.id} className={delivered ? 'is-done' : ''}>
                  <td className="queue-mark" aria-label={delivered ? 'delivered' : 'not yet delivered'}>
                    {delivered ? '✓' : request.status === 'waiting' ? '○' : '◐'}
                  </td>
                  <td>
                    {request.id}
                    {request.priority === 'urgent' ? <span className="queue-urgent">urgent</span> : null}
                  </td>
                  <td>{request.robot_id ?? '—'}</td>
                  <td className="queue-status">{requestStatus(request, robots)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {hint ? <span className="stat-hint">{hint}</span> : null}
    </div>
  );
}

export default function FleetPage() {
  const mapInk = useMapTheme();
  const [layout, setLayout] = useState(null);
  const [frame, setFrame] = useState(null);
  const [running, setRunning] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const [nRobots, setNRobots] = useState(5);
  const [scenario, setScenario] = useState('default');
  const [floor, setFloor] = useState('default');
  const [driver, setDriver] = useState('astar');
  const [pickup, setPickup] = useState({ row: '', col: '' });
  const [dropoff, setDropoff] = useState({ row: '', col: '' });
  const [lastAdded, setLastAdded] = useState(null);
  const [priority, setPriority] = useState('normal');

  const closeStream = useRef(null);

  const stopStream = useCallback(() => {
    closeStream.current?.();
    closeStream.current = null;
    setPlaying(false);
  }, []);

  useEffect(() => stopStream, [stopStream]);

  const guard = async (work) => {
    setBusy(true);
    setError(null);
    try {
      return await work();
    } catch (problem) {
      setError(
        problem instanceof TypeError
          ? 'The simulator is not responding. Start it on this computer and try again.'
          : problem.message
      );
      return null;
    } finally {
      setBusy(false);
    }
  };

  const startFloor = async (plan) => {
    stopStream();
    const payload = await startFleet({ ...plan, seed: 1000 });
    setLayout(payload.layout);
    setFrame(payload.state);
    setRunning(true);
    setLastAdded(null);
    return payload.layout;
  };

  const onStart = () =>
    guard(() => startFloor({ scenario, nRobots: Number(nRobots), floor, controller: driver }));

  /** Random pick points and stations, so nobody has to read coordinates. */
  const addOrders = async (floorLayout, count) => {
    const pickups = floorLayout.pickup_choices ?? [];
    const dropoffs = floorLayout.dropoff_choices ?? [];
    const pick = (cells) => cells[Math.floor(Math.random() * cells.length)];
    for (let i = 0; i < count; i += 1) {
      await addProduct({ pickup: pick(pickups), dropoff: pick(dropoffs), priority });
    }
    setFrame(await fleetState());
  };

  const onAddOrders = (count) => guard(() => addOrders(layout, count));

  const onExample = () =>
    guard(async () => {
      setFloor(EXAMPLE.floor);
      setScenario(EXAMPLE.scenario);
      setNRobots(EXAMPLE.nRobots);
      setDriver(EXAMPLE.controller);
      const floorLayout = await startFloor(EXAMPLE);
      await addOrders(floorLayout, EXAMPLE.orders);
      play();
    });

  const onStop = () =>
    guard(async () => {
      stopStream();
      await stopFleet();
      setRunning(false);
      setFrame(null);
      setLayout(null);
    });

  const play = () => {
    setError(null);
    setPlaying(true);
    closeStream.current = streamFleet({
      tickSeconds: 0.12,
      onFrame: (next) => {
        setFrame(next);
        // The server ends the stream when a floor stops. Stop listening first,
        // or the browser reports that as a dropped connection.
        if (next.stopped) stopStream();
      },
      onError: (problem) => {
        setError(problem.message);
        stopStream();
      },
    });
  };

  const onPlay = () => (playing ? stopStream() : play());

  const onStep = (ticks) =>
    guard(async () => {
      const next = await advanceFleet(ticks);
      setFrame(next);
    });

  const onAddProduct = (event) => {
    event.preventDefault();
    return guard(async () => {
      const result = await addProduct({
        pickup: [Number(pickup.row), Number(pickup.col)],
        dropoff: [Number(dropoff.row), Number(dropoff.col)],
        priority,
      });
      setLastAdded(result.request);
      // Show it immediately rather than waiting for the next frame, so adding
      // a product visibly does something even while paused.
      const next = await fleetState();
      setFrame(next);
    });
  };

  const coordsFilled =
    pickup.row !== '' && pickup.col !== '' && dropoff.row !== '' && dropoff.col !== '';
  const highlight =
    pickup.row !== '' && pickup.col !== ''
      ? [Number(pickup.row), Number(pickup.col)]
      : null;

  const fleet = frame?.fleet;
  const queue = frame?.queue;
  const stopped = Boolean(frame?.stopped);

  if (!backendConfigured) {
    return (
      <section className="floor">
        <div className="floor-empty">
          <h2>This page needs the simulator running</h2>
          <p>
            The live floor drives a warehouse that is really running. The simulator runs on the
            project team&apos;s computer and is switched off right now. You can see a recorded run on
            the{' '}
            <a href="#/">home page</a>, or draw your own warehouse on{' '}
            <a href="#/test">Test a plan</a>.
          </p>
          <details className="advanced">
            <summary>Run it on your own computer</summary>
            <p>
              Start the API with <code>uvicorn backend.main:app --reload</code> and set{' '}
              <code>VITE_API_BASE</code> in <code>frontend/.env.local</code>.
            </p>
          </details>
        </div>
      </section>
    );
  }

  return (
    <section className="floor">
      <header className="floor-header">
        <div>
          <h1>Watch a robot fleet work</h1>
          <p className="floor-sub">
            Set a floor, a fleet and a battery, give it orders, and see whether the work gets done.
            The nearest free robot takes each order.
          </p>
        </div>
        <span className="floor-badge">Live demo, not a measured result</span>
      </header>

      <div className="floor-controls">
        <label>
          Floor
          <select
            value={floor}
            onChange={(event) => {
              const next = event.target.value;
              setFloor(next);
              if (!supports(next, scenario)) setScenario('default');
              if (!supportsDriver(next, driver)) setDriver('astar');
            }}
            disabled={running}
          >
            {FLOORS.map((option) => (
              <option key={option.id} value={option.id}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Driving method
          <select
            value={driver}
            onChange={(event) => {
              const next = event.target.value;
              setDriver(next);
              if (!driverAllows(next, scenario)) setScenario('default');
            }}
            disabled={running}
          >
            {DRIVERS.map((option) => (
              <option key={option.id} value={option.id} disabled={!supportsDriver(floor, option.id)}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Battery and traffic
          <select
            value={scenario}
            onChange={(event) => setScenario(event.target.value)}
            disabled={running}
          >
            {SCENARIOS.map((option) => (
              <option
                key={option.id}
                value={option.id}
                disabled={!supports(floor, option.id) || !driverAllows(driver, option.id)}
              >
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Robots
          <input
            type="number"
            min="1"
            value={nRobots}
            onChange={(event) => setNRobots(event.target.value)}
            disabled={running}
          />
        </label>
        {running ? (
          <>
            <button type="button" className="primary" onClick={onPlay} disabled={stopped}>
              {playing ? 'Pause' : 'Play'}
            </button>
            <button type="button" onClick={() => onStep(1)} disabled={playing || busy || stopped}>
              One step
            </button>
            <button type="button" onClick={() => onStep(25)} disabled={playing || busy || stopped}>
              25 steps
            </button>
            <button type="button" onClick={onStop} disabled={busy}>
              Stop
            </button>
            {/* The floor, rules and robot count are fixed while a floor runs.
                Greyed out with no reason given, that read as a broken page. */}
            <span className="floor-hint">Stop to change the floor, battery or robots.</span>
          </>
        ) : (
          <button type="button" onClick={onStart} disabled={busy}>
            {busy ? 'Starting…' : 'Start this setup'}
          </button>
        )}
      </div>

      {driver === 'ppo' ? (
        <p className="floor-note">
          PPO drives the deliveries. It was trained alone, so it sees other robots only as moving
          obstacles and two robots can jam head-on. The route planner still drives charging trips,
          and classic rules assign the orders. This is not multi-agent RL.
        </p>
      ) : null}
      {driver === 'marl' ? (
        <p className="floor-note">
          Every robot shares one policy that learned to give way by training together. Each robot
          decides from route arrows and the cells around it, up to {TEAM_LIMIT[floor]} robots on
          this floor. Classic rules still assign orders and choose where each robot goes.
        </p>
      ) : null}

      {error ? <p className="floor-error">{error}</p> : null}
      {stopped ? (
        <div className="floor-error floor-stopped">
          <span>{stopMessage(frame.stopped_reason, driver)}</span>
          <button type="button" className="primary" onClick={onStart} disabled={busy}>
            Start again
          </button>
        </div>
      ) : null}
      {!stopped && frame?.fleet?.stalled_robots?.length ? (
        <p className="floor-error">
          Stuck: {frame.fleet.stalled_robots.length > 1 ? 'robots' : 'robot'}{' '}
          {frame.fleet.stalled_robots.join(', ')} got no closer to the target for 60 steps.
        </p>
      ) : null}

      {running && layout ? (
        <div className="floor-body">
          <div className="floor-main">
            <FleetCanvas layout={layout} frame={frame} highlight={highlight} />
            <ul className="floor-legend">
              <li><span className="dot" style={{ background: mapInk.robot, borderColor: mapInk.robotOutline }} /> empty robot</li>
              <li><span className="dot" style={{ background: mapInk.robotCarrying, borderColor: mapInk.robotOutline }} /> carrying</li>
              <li><span className="dot" style={{ background: mapInk.robotDead, borderColor: mapInk.robotDead }} /> out of charge</li>
              <li><span className="dot square" style={{ background: mapInk.activePickup, borderColor: mapInk.activePickup }} /> order waiting</li>
              <li><span className="dot" style={{ background: mapInk.obstacle, borderColor: mapInk.obstacle }} /> moving traffic</li>
            </ul>
            <QueueTable requests={frame?.requests} robots={frame?.robots ?? []} />
          </div>

          <aside className="floor-side">
            <form className="card" onSubmit={onAddProduct}>
              <h3>Give the fleet some orders</h3>
              <p className="card-hint">
                Each order is a product to collect from a shelf and take to a packing station.
              </p>

              <div className="order-buttons">
                <button
                  type="button"
                  className="primary"
                  onClick={() => onAddOrders(5)}
                  disabled={busy}
                >
                  Add 5 orders
                </button>
                <button type="button" onClick={() => onAddOrders(1)} disabled={busy}>
                  Add 1
                </button>
              </div>

              {/* Urgent jumps the queue: it takes the nearest free robot ahead
                  of every waiting normal request. It never takes a package off
                  a robot already carrying one. */}
              <div className="coord-row priority-row">
                <span className="coord-label">Priority</span>
                {['normal', 'urgent'].map((level) => (
                  <button
                    key={level}
                    type="button"
                    className={`pick${priority === level ? ' active' : ''}`}
                    onClick={() => setPriority(level)}
                  >
                    {level === 'urgent' ? 'Urgent' : 'Normal'}
                  </button>
                ))}
              </div>

              <details className="advanced">
                <summary>Choose exact cells</summary>
                <p className="card-hint">
                  Read a cell off the rulers along the top and left of the map, or click one below.
                  A pick point is a filled square, a packing station a hollow one.
                </p>

                <div className="coord-row">
                  <span className="coord-label">Pick up</span>
                  <input
                    type="number" min="0" placeholder="row" aria-label="pickup row"
                    value={pickup.row}
                    onChange={(event) => setPickup({ ...pickup, row: event.target.value })}
                  />
                  <input
                    type="number" min="0" placeholder="col" aria-label="pickup column"
                    value={pickup.col}
                    onChange={(event) => setPickup({ ...pickup, col: event.target.value })}
                  />
                </div>

                <div className="coord-row">
                  <span className="coord-label">Deliver to</span>
                  <input
                    type="number" min="0" placeholder="row" aria-label="dropoff row"
                    value={dropoff.row}
                    onChange={(event) => setDropoff({ ...dropoff, row: event.target.value })}
                  />
                  <input
                    type="number" min="0" placeholder="col" aria-label="dropoff column"
                    value={dropoff.col}
                    onChange={(event) => setDropoff({ ...dropoff, col: event.target.value })}
                  />
                </div>

                <button type="submit" disabled={!coordsFilled || busy}>
                  Add this order
                </button>

              {lastAdded ? (
                <p className="card-note">
                  {lastAdded.priority === 'urgent' ? 'Urgent order' : 'Order'} #{lastAdded.id}{' '}
                  queued from [{lastAdded.pickup.join(', ')}] to [{lastAdded.dropoff.join(', ')}].
                </p>
              ) : null}

              {/* Always visible, never behind a disclosure. The coordinates
                  are the one thing a person cannot guess, so hiding the valid
                  ones made the card unusable - click to fill, or read them off
                  the rulers on the map. */}
              <div className="card-choices">
                <p className="choice-group">
                  <strong>
                    Pick up from
                    {layout.pickup_total > (layout.pickup_choices ?? []).length
                      ? ` · ${(layout.pickup_choices ?? []).length} of ${layout.pickup_total}`
                      : ''}
                  </strong>
                  {(layout.pickup_choices ?? []).map((cell) => {
                    const active =
                      String(cell[0]) === pickup.row && String(cell[1]) === pickup.col;
                    return (
                      <button
                        key={cell.join(',')}
                        type="button"
                        className={`chip${active ? ' chip-active' : ''}`}
                        onClick={() =>
                          setPickup({ row: String(cell[0]), col: String(cell[1]) })
                        }
                      >
                        {cell[0]}, {cell[1]}
                      </button>
                    );
                  })}
                </p>
                <p className="choice-group">
                  <strong>Deliver to</strong>
                  {(layout.dropoff_choices ?? []).map((cell) => {
                    const active =
                      String(cell[0]) === dropoff.row && String(cell[1]) === dropoff.col;
                    return (
                      <button
                        key={cell.join(',')}
                        type="button"
                        className={`chip${active ? ' chip-active' : ''}`}
                        onClick={() =>
                          setDropoff({ row: String(cell[0]), col: String(cell[1]) })
                        }
                      >
                        {cell[0]}, {cell[1]}
                      </button>
                    );
                  })}
                </p>
              </div>
              </details>
            </form>

            <div className="card">
              <h3>The floor right now</h3>
              <div className="stat-grid">
                <Stat label="Time" value={frame?.ticks ?? 0} hint="simulated steps" />
                <Stat
                  label="Robots"
                  value={`${fleet?.robots_alive ?? 0}/${frame?.n_robots ?? 0}`}
                  hint="still charged"
                />
                <Stat label="Delivered" value={fleet?.tasks_delivered ?? 0} />
                <Stat label="Waiting" value={queue?.waiting ?? 0} hint="no robot yet" />
                <Stat
                  label="Delivery time"
                  value={queue?.mean_turnaround ?? '—'}
                  hint="average steps, order to delivery"
                />
                <Stat
                  label="Urgent / normal"
                  value={`${queue?.mean_turnaround_by_priority?.urgent ?? '—'} / ${queue?.mean_turnaround_by_priority?.normal ?? '—'}`}
                  hint="average delivery time"
                />
                <Stat
                  label="Blocked"
                  value={fleet?.blocked_by_robot ?? 0}
                  hint="robots in each other's way"
                />
              </div>
              {frame?.idle ? (
                <p className="card-note">
                  Caught up. Every order is delivered, so the robots are waiting for more.
                </p>
              ) : null}
            </div>

            {frame?.dispatch?.length ? (
              <div className="card">
                <h3>Just assigned</h3>
                <ul className="assign-list">
                  {frame.dispatch.map((decision) => (
                    <li key={decision.request_id}>
                      order #{decision.request_id} → robot {decision.robot_id}
                      <span className="muted"> ({decision.distance} cells away)</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </aside>
        </div>
      ) : (
        !error && (
          <div className="floor-empty">
            <h2>See a plan run in one click</h2>
            <p>
              The example puts {EXAMPLE.nRobots} robots on the large floor with a tight battery and
              gives them {EXAMPLE.orders} orders. Watch them collect, deliver and recharge.
            </p>
            <button type="button" className="primary" onClick={onExample} disabled={busy}>
              Run the example
            </button>
            <p className="floor-hint">Or choose your own setup above and start that instead.</p>
          </div>
        )
      )}
    </section>
  );
}
