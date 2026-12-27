import { Component, lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';

import FleetCanvas from './FleetCanvas';
import { CellType as CELL } from '../lib/grid';
import { MAP_THEMES } from '../lib/mapTheme';

const Fleet3D = lazy(() => import('./Fleet3D'));

export const SPEEDS = [
  { id: 'slow', label: 'Slow', seconds: 0.5 },
  { id: 'normal', label: 'Normal', seconds: 0.25 },
  { id: 'fast', label: 'Fast', seconds: 0.12 },
  { id: 'fastest', label: 'Very fast', seconds: 0.05 },
];

const VIEWS = [
  { id: 'overview', label: 'Overview' },
  { id: 'top', label: 'From above' },
  { id: 'follow', label: 'Follow robot' },
  { id: 'ride', label: 'Ride along' },
];

/** A computer without working 3D graphics gets the map, not a blank page. */
class StageGuard extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="game-failed">
        <p>This browser could not start 3D graphics. The map shows the same floor.</p>
        <button type="button" className="primary" onClick={this.props.onUseMap}>Show the map</button>
      </div>
    );
  }
}

function describe(robot, layout) {
  const [row, col] = robot.position;
  if (!robot.alive) return 'Out of charge';
  if (layout.grid[row][col] === CELL.CHARGING && robot.battery < 99.5) return 'Charging';
  if (robot.carrying) return `Taking order ${robot.task?.id} to packing`;
  if (robot.task) return `On its way to collect order ${robot.task.id}`;
  return 'Free, waiting for an order';
}

function RobotCard({ robot, order, products, layout, onClose }) {
  const product = products.find((p) => p.id === order?.product);
  const level = Math.max(0, Math.min(100, robot.battery));
  return (
    <div className="game-panel robot-card">
      <div className="robot-card-top">
        <strong>Robot {robot.id}</strong>
        <button type="button" onClick={onClose} aria-label="Stop watching this robot">Close</button>
      </div>
      <p>{describe(robot, layout)}</p>
      <div className={`robot-battery is-${robot.battery_state}`}>
        <span style={{ width: `${level}%` }} />
      </div>
      <dl>
        <div><dt>Battery</dt><dd>{Math.round(level)}%</dd></div>
        <div><dt>Load</dt><dd>{robot.carrying ? (product ? `${product.label}, ${product.weight_kg} kg` : 'Package') : 'Empty'}</dd></div>
        <div><dt>Delivered</dt><dd>{robot.counters.tasks_delivered}</dd></div>
        <div><dt>Moves</dt><dd>{robot.counters.moves}</dd></div>
        <div><dt>Times blocked</dt><dd>{robot.counters.blocked_by_robot}</dd></div>
      </dl>
    </div>
  );
}

/** The 3D floor with its controls laid over it, like a game screen. */
export default function FloorGame({
  layout, frame, playing, stopped, busy, speed, onSpeed, onPlay, onAddOrders, onOrderFrom, onUseMap,
}) {
  const frameBox = useRef(null);
  const [view, setView] = useState('overview');
  const [selected, setSelected] = useState(null);
  const [cell, setCell] = useState(null);
  const [night, setNight] = useState(() => document.documentElement.dataset.theme === 'dark');
  const [full, setFull] = useState(false);

  useEffect(() => {
    const onChange = () => setFull(document.fullscreenElement === frameBox.current);
    document.addEventListener('fullscreenchange', onChange);
    return () => document.removeEventListener('fullscreenchange', onChange);
  }, []);
  useEffect(() => {
    setSelected(null);
    setCell(null);
    setView('overview');
  }, [layout]);

  const robots = frame?.robots ?? [];
  const robot = robots.find((r) => r.id === selected) ?? null;
  const order = robot?.task ? frame.requests.find((r) => r.id === robot.task.id) : null;
  const products = useMemo(() => layout.products ?? [], [layout]);
  const seconds = SPEEDS.find((s) => s.id === speed).seconds;

  const chooseView = (next) => {
    if ((next === 'follow' || next === 'ride') && !robot) {
      const busyRobot = robots.find((r) => r.alive && r.task) ?? robots.find((r) => r.alive);
      if (!busyRobot) return;
      setSelected(busyRobot.id);
    }
    setView(next);
  };
  const letGo = () => {
    setSelected(null);
    if (view === 'follow' || view === 'ride') setView('overview');
  };

  return (
    <div className="game" ref={frameBox}>
      <StageGuard onUseMap={onUseMap}>
        <Suspense fallback={<p className="game-loading">Building the warehouse…</p>}>
          <Fleet3D
            layout={layout}
            frame={frame}
            tickSeconds={playing ? seconds : 0.25}
            night={night}
            selected={selected}
            view={view}
            highlight={cell}
            onSelect={setSelected}
            onPickCell={setCell}
            onView={setView}
          />
        </Suspense>
      </StageGuard>

      <dl className="game-panel game-score">
        <div><dt>Delivered</dt><dd>{frame?.fleet?.tasks_delivered ?? 0}</dd></div>
        <div><dt>Waiting</dt><dd>{frame?.queue?.waiting ?? 0}</dd></div>
        <div><dt>Robots working</dt><dd>{robots.filter((r) => r.alive && r.task).length} of {robots.length}</dd></div>
        <div><dt>Steps</dt><dd>{frame?.ticks ?? 0}</dd></div>
      </dl>

      <div className="game-panel game-views">
        <div role="group" aria-label="Camera">
          {VIEWS.map(({ id, label }) => (
            <button key={id} type="button" aria-pressed={view === id} onClick={() => chooseView(id)}>{label}</button>
          ))}
        </div>
        <button type="button" onClick={() => setNight(!night)}>{night ? 'Day' : 'Night'}</button>
        <button
          type="button"
          onClick={() => (full ? document.exitFullscreen() : frameBox.current.requestFullscreen?.())}
        >
          {full ? 'Exit full screen' : 'Full screen'}
        </button>
      </div>

      {robot ? (
        <RobotCard robot={robot} order={order} products={products} layout={layout} onClose={letGo} />
      ) : (
        <p className="game-panel game-tip">
          Click a robot to watch it, or a pick point to order from it. Drag to turn, scroll to zoom,
          right-drag to move.
        </p>
      )}

      <div className="game-map" aria-hidden="true">
        <FleetCanvas layout={layout} frame={frame} plain palette={night ? MAP_THEMES.dark : MAP_THEMES.light} />
      </div>

      <div className="game-panel game-actions">
        {cell ? (
          <button
            type="button"
            className="primary"
            disabled={busy || stopped}
            onClick={() => { onOrderFrom(cell); setCell(null); }}
          >
            Order from row {cell[0]}, column {cell[1]}
          </button>
        ) : null}
        <button type="button" className={cell ? '' : 'primary'} onClick={onPlay} disabled={stopped}>
          {playing ? 'Pause' : 'Play'}
        </button>
        <label>
          Speed
          <select value={speed} onChange={(event) => onSpeed(event.target.value)}>
            {SPEEDS.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => onAddOrders(5)} disabled={busy || stopped}>Add 5 orders</button>
        <button type="button" onClick={() => onAddOrders(1, 'urgent')} disabled={busy || stopped}>Add 1 urgent</button>
      </div>
    </div>
  );
}
