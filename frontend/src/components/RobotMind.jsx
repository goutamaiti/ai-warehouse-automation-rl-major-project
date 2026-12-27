import { useState } from 'react';

import { clock } from '../lib/format';

/** Metres the picture reaches, which is also as far as the trained driver looks. */
const REACH = 6;

const degrees = (radians) => Math.round((Math.abs(radians) * 180) / Math.PI);

function wheels([speed, turn]) {
  const side = degrees(turn) < 3 ? 'straight' : `${turn > 0 ? 'right' : 'left'} ${degrees(turn)}°/s`;
  return `${speed < -0.005 ? 'back ' : ''}${Math.abs(speed).toFixed(2)} m/s, ${side}`;
}

const signed = (value, digits = 2) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toFixed(digits)}`;

/** The scan from above, with the robot's nose pointing up. */
function Scope({ robot, look }) {
  const { ranges, vision, route, mind } = look;
  const count = ranges.length;
  const at = (angle, metres) => [Math.sin(angle) * metres, -Math.cos(angle) * metres];
  const point = (k, metres) => at((2 * Math.PI * k) / count, metres).map((v) => v.toFixed(3)).join(',');
  const half = vision === 360 ? count / 2 : count / 4;
  const covered = Array.from({ length: 2 * half + 1 }, (_, i) => i - half);
  const range = (k) => ranges[(k + count) % count];
  const rim = covered.map((k) => point(k, Math.min(REACH, range(k))));

  // Sectors are groups of rays centred on the nose, from drivers/view.py.
  const sectors = mind.sectors ?? [];
  const wide = count / (sectors.length || 1);
  const strongest = Math.max(0.05, ...sectors);
  const wedge = (s) =>
    [point((s - 0.5) * wide, REACH + 0.15), point(s * wide, REACH + 0.15), point((s + 0.5) * wide, REACH + 0.15),
      point((s + 0.5) * wide, REACH + 0.7), point(s * wide, REACH + 0.7), point((s - 0.5) * wide, REACH + 0.7)].join(' ');

  // The route comes in floor coordinates.
  const [cos, sin] = [Math.cos(robot.heading), Math.sin(robot.heading)];
  const way = route.map(([x, y]) => {
    const [dx, dy] = [x - robot.x, y - robot.y];
    return `${(cos * dy - sin * dx).toFixed(3)},${(-cos * dx - sin * dy).toFixed(3)}`;
  });

  return (
    <svg className="scope" viewBox="-7 -7 14 14" role="img" aria-label={`What robot ${robot.id} sees, its nose pointing up`}>
      <defs><clipPath id="scope-reach"><circle r={REACH} /></clipPath></defs>
      <circle className="ground" r={REACH} />
      <polygon className="clear" points={vision === 360 ? rim.join(' ') : `0,0 ${rim.join(' ')}`} />
      {[2, 4, 6].map((metres) => <circle key={metres} className="ring" r={metres} />)}
      <g clipPath="url(#scope-reach)"><polyline className="way" points={way.join(' ')} /></g>
      {covered.filter((k) => range(k) < REACH).map((k) => {
        const [x, y] = at((2 * Math.PI * k) / count, range(k));
        return <circle key={k} className="hit" cx={x} cy={y} r="0.09" />;
      })}
      {sectors.map((weight, s) => (weight < 0.01 ? null : (
        <polygon key={s} className="weight" points={wedge(s)} opacity={Math.min(1, 0.15 + (0.85 * weight) / strongest)}>
          <title>{`Without this direction the command changes by ${Math.round(weight * 100)}%`}</title>
        </polygon>
      )))}
      <path className="body" d="M0,-0.42 L0.28,0.3 L-0.28,0.3 Z" />
      {[2, 4, 6].map((metres) => <text key={metres} x="0.1" y={metres - 0.12}>{metres} m</text>)}
    </svg>
  );
}

const WITHOUT = [
  ['lidar', 'If the lidar saw nothing'],
  ['motion', 'If all around it stood still'],
  ['bends', 'If its way was straight'],
];

function Decision({ mind }) {
  return (
    <>
      <h3>What it does, and why</h3>
      <p><strong>{mind.doing}.</strong> {mind.why}</p>
      {mind.command ? (
        <dl className="figures">
          <div><dt>Command now</dt><dd>{wheels(mind.command)}</dd></div>
          {WITHOUT.filter(([key]) => mind.without[key]).map(([key, name]) => (
            <div key={key}><dt>{name}</dt><dd>{wheels(mind.without[key])}</dd></div>
          ))}
        </dl>
      ) : null}
      <p className="note">
        A driver gives no reasons. Each "if" is a test: one thing is taken away and it is asked again. It
        only gets distances; the simulation adds what each thing is.
      </p>
    </>
  );
}

/** Its latest changes of behaviour, each with the reason at that moment. */
function Changes({ mind }) {
  // The first entry is what it does now.
  const before = mind.changes.filter((change, i) => i > 0 || change.doing !== mind.doing);
  if (!before.length) return null;
  return (
    <>
      <h3>Before that</h3>
      <ol className="changes">
        {before.map(({ time, doing, why }) => (
          <li key={time}><time>{clock(time)}</time><span>{doing}. {why ? <i>{why}</i> : null}</span></li>
        ))}
      </ol>
    </>
  );
}

const TERMS = [
  ['progress', 'Getting closer'],
  ['arrival', 'Arriving'],
  ['time', 'Time passing'],
  ['swerving', 'Swerving'],
  ['too_close', 'Passing too close'],
  ['touching', 'Bumping'],
  ['stuck', 'Being stuck'],
];

/** One bar for each of the last 60 seconds, up for gains and down for losses. */
function RewardBars({ history }) {
  const [over, setOver] = useState(null);
  // Arrivals are worth far more than a second of driving, so tall bars are cut off.
  const top = 0.5;
  const slot = 276 / 60;
  const first = 60 - history.length;
  const shown = over !== null && over >= first ? over : null;
  return (
    <figure className="bars">
      <svg
        viewBox="0 0 276 72" role="img" aria-label="Reward in each of the last 60 seconds"
        onPointerMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          setOver(Math.min(59, Math.max(0, Math.floor(((event.clientX - box.left) / box.width) * 60))));
        }}
        onPointerLeave={() => setOver(null)}
      >
        {history.map((value, i) => {
          const tall = Math.min(1, Math.abs(value) / top) * 34;
          return tall < 0.3 ? null : (
            <rect
              key={first + i} className={value < 0 ? 'loss' : 'gain'} opacity={shown === null || shown === first + i ? 1 : 0.45}
              x={(first + i) * slot + 0.8} width={slot - 1.6} y={value < 0 ? 36 : 36 - tall} height={tall}
            />
          );
        })}
        <line x1="0" x2="276" y1="36" y2="36" />
      </svg>
      <figcaption className="note">
        {shown === null
          ? 'Each second of the last minute. Bars stop at ±0.5.'
          : `${60 - shown} s ago: ${signed(history[shown - first])}`}
      </figcaption>
    </figure>
  );
}

function Reward({ reward }) {
  return (
    <>
      <h3>Reward <span>{signed(reward.trip_total)} this trip</span></h3>
      <RewardBars history={reward.history} />
      <table className="terms">
        <thead><tr><th>For</th><th>Last second</th><th>This trip</th></tr></thead>
        <tbody>
          {TERMS.map(([key, name]) => (
            <tr key={key}>
              <td>{name}</td>
              <td>{signed(reward.second[key])}</td>
              <td>{signed(reward.trip[key])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">
        The score used in training, counted live. The robot does not see it while it drives, and it is
        not learning from it now.
      </p>
    </>
  );
}

/** What one robot sees, why it drives as it does, and the reward it earns. */
export default function RobotMind({ robot, look, live, onHide }) {
  const ready = look?.robot === robot.id && look.mind;
  return (
    <section className="panel side left mind" aria-label={`What robot ${robot.id} sees`}>
      <header>
        <h2>What robot {robot.id} sees</h2>
        <button type="button" onClick={onHide}>Hide</button>
      </header>
      {ready ? (
        <div className="scroll">
          <Scope robot={robot} look={look} />
          <p className="note">
            {look.mind.nearest
              ? `Nearest: ${look.mind.nearest.what}, ${look.mind.nearest.gap_m.toFixed(2)} m ${look.mind.nearest.where}. `
              : 'Nothing in range. '}
            {look.mind.sectors ? 'The outer ring is darkest where the view changes its command most.' : null}
          </p>
          <Decision mind={look.mind} />
          <Reward reward={look.reward} />
          <Changes mind={look.mind} />
        </div>
      ) : (
        <p className="note">
          {live
            ? 'Waiting for the simulator.'
            : 'The recording holds only where the robots went. Set up a live run to see through a robot.'}
        </p>
      )}
    </section>
  );
}
