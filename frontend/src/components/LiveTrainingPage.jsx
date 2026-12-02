import { useEffect, useMemo, useRef, useState } from 'react';
import WarehouseCanvas from './WarehouseCanvas';
import { liveCurve, liveFloors, liveFrame, liveStatus, startLive, stopLive } from '../lib/live';

const HOW =
  'These are the robots that are learning, shown as they move during training. Each line is a path a robot drove: the bold one is its current attempt, the fainter ones its earlier attempts. Nothing here is recorded in advance.';
const ROLLING = 20;
const FRAME_MS = 150;

function caption(state) {
  if (state === 'running') return `Training is running on this computer right now. ${HOW}`;
  if (state === 'idle') return `Press Start and the robots will learn on this computer while you watch. ${HOW}`;
  return `This run trained on this computer and has ${state}. ${HOW}`;
}

function fmtTime(s) {
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
}

/** Reward of every finished training episode against the step it ended on. */
function RewardChart({ points, line, maxX }) {
  const W = 420;
  const H = 160;
  const P = 34;
  const title = 'Reward per training episode (dots: every episode; line: rolling mean of last 20)';
  if (!points.length) {
    return (
      <figure className="live-chart">
        <figcaption>{title}</figcaption>
        <p className="muted">Waiting for the first finished episode…</p>
      </figure>
    );
  }
  const ys = points.map((p) => p.reward);
  const yMin = Math.min(...ys);
  const yMax = Math.max(...ys);
  const span = yMax - yMin || 1;
  const x = (t) => P + ((W - P - 8) * t) / Math.max(maxX, 1);
  const y = (v) => H - 20 - ((H - 30) * (v - yMin)) / span;
  return (
    <figure className="live-chart">
      <figcaption>{title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        <line x1={P} y1={H - 20} x2={W - 8} y2={H - 20} className="axis" />
        <line x1={P} y1={10} x2={P} y2={H - 20} className="axis" />
        <text x={P - 4} y={14} textAnchor="end" className="tick">{yMax.toFixed(0)}</text>
        <text x={P - 4} y={H - 20} textAnchor="end" className="tick">{yMin.toFixed(0)}</text>
        <text x={W - 8} y={H - 4} textAnchor="end" className="tick">{maxX.toLocaleString()} steps</text>
        <text x={P + 4} y={H - 4} className="tick">reward</text>
        {points.map((p, i) => (
          <circle key={i} cx={x(p.timestep)} cy={y(p.reward)} r={1.6} className="pt" />
        ))}
        {line.length > 1 && (
          <polyline className="roll" fill="none" points={line.map((p) => `${x(p.x)},${y(p.y)}`).join(' ')} />
        )}
      </svg>
    </figure>
  );
}

export default function LiveTrainingPage() {
  const [floors, setFloors] = useState([]);
  const [scenario, setScenario] = useState('default');
  const [steps, setSteps] = useState(300000);
  const [status, setStatus] = useState({ state: 'idle' });
  const [curve, setCurve] = useState([]);
  const [frame, setFrame] = useState(null);
  const [error, setError] = useState(null);
  const runId = useRef(null);
  const curveLen = useRef(0);
  curveLen.current = curve.length;

  useEffect(() => {
    liveFloors().then(setFloors).catch((e) => setError(e.message));
  }, []);

  const floor = floors.find((f) => f.scenario === scenario);

  // While a run exists, the form shows that run's floor and steps, so the badges describe it.
  useEffect(() => {
    if (status.scenario) {
      setScenario(status.scenario);
      setSteps(status.timesteps_total);
    }
  }, [status.run_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const running = status.state === 'running';

  // Status and the reward curve: once a second while running, then one final fetch.
  useEffect(() => {
    let stop = false;
    let timer;
    async function tick() {
      try {
        const st = await liveStatus();
        if (stop) return;
        if (st.run_id && st.run_id !== runId.current) {
          // A new run: fetch its history from the start, not from the old run's length.
          runId.current = st.run_id;
          curveLen.current = 0;
          setCurve([]);
          setFrame(null);
        }
        setStatus(st);
        if (st.run_id) {
          const [nc, fr] = await Promise.all([liveCurve(curveLen.current), liveFrame()]);
          if (stop) return;
          if (nc.length) setCurve((c) => c.concat(nc));
          setFrame(fr);
        }
        if (st.state === 'running') timer = setTimeout(tick, 1000);
      } catch (e) {
        if (!stop) setError(e.message);
      }
    }
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [status.run_id, running]); // eslint-disable-line react-hooks/exhaustive-deps

  // The robots themselves: a fresh frame several times a second while training runs.
  useEffect(() => {
    if (!running) return undefined;
    let stop = false;
    let timer;
    async function tick() {
      try {
        const fr = await liveFrame();
        if (!stop && fr) setFrame(fr);
      } catch {
        // The status loop reports errors; a missed frame is simply skipped.
      }
      if (!stop) timer = setTimeout(tick, FRAME_MS);
    }
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [running]);

  const rolling = useMemo(() => {
    const out = [];
    for (let i = ROLLING - 1; i < curve.length; i += 1) {
      const w = curve.slice(i - ROLLING + 1, i + 1);
      out.push({ x: curve[i].timestep, y: w.reduce((a, p) => a + p.reward, 0) / ROLLING });
    }
    return out;
  }, [curve]);

  const differs = floor && steps !== floor.paper_timesteps;
  const total = status.timesteps_total ?? steps;

  async function onStart() {
    setError(null);
    try {
      setStatus(await startLive(scenario, Number(steps)));
    } catch (e) {
      setError(e.message);
    }
  }

  async function onStop() {
    try {
      setStatus(await stopLive());
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="live-page">
      <section className="panel">
        <h1>Train live</h1>
        <p className="live-caption">{caption(status.state)}</p>
        <div className="live-controls">
          <label>
            Floor
            <select
              value={scenario}
              disabled={running}
              onChange={(e) => {
                const next = floors.find((f) => f.scenario === e.target.value);
                setScenario(e.target.value);
                if (next) setSteps(next.paper_timesteps);
              }}
            >
              {floors.map((f) => (
                <option key={f.scenario} value={f.scenario}>
                  {f.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Training steps
            <input
              type="number"
              min="1"
              max="5000000"
              step="1000"
              value={steps}
              disabled={running}
              onChange={(e) => setSteps(Number(e.target.value))}
            />
          </label>
          <button type="button" className="primary" onClick={onStart} disabled={running || !floor}>
            Start training
          </button>
          <button type="button" onClick={onStop} disabled={!running}>
            Stop
          </button>
        </div>
        <div className="live-badges">
          {floor && <span className="badge neutral">Paper&apos;s run: {floor.paper_timesteps.toLocaleString()} steps</span>}
          {differs && <span className="badge warn">differs from the paper&apos;s run</span>}
          {steps > 600000 && <span className="badge warn">Long run; lost if the backend restarts</span>}
        </div>
        {error && <p className="error">{error}</p>}
      </section>

      {status.run_id && (
        <p className="live-status" aria-live="polite">
          {(status.timesteps_done ?? 0).toLocaleString()}/{total.toLocaleString()} steps ·{' '}
          {fmtTime(status.elapsed_s ?? 0)} · {status.steps_per_s ?? 0} steps/s · <strong>{status.state}</strong>
          {status.state === 'running' && status.steps_per_s > 0 &&
            ` · about ${fmtTime((status.timesteps_total - status.timesteps_done) / status.steps_per_s)} left at the current speed`}
          {status.differs_from_paper && ' · differs from the paper’s run'}
          {status.error && <span className="error"> · {status.error}</span>}
        </p>
      )}

      {status.run_id && (
        <div className="layout">
          <section className="panel stage">
            <p className="live-label">
              {frame
                ? `${frame.robots.length} robots training, shown at training step ${frame.timestep.toLocaleString()}. Training is far faster than the screen, so each picture is the latest moment, not every move.`
                : 'Waiting for training to start…'}
            </p>
            {frame && (
              <div className="live-grid">
                {frame.robots.map((robot, i) => (
                  <figure key={i} className="live-robot">
                    <WarehouseCanvas
                      layout={robot.layout}
                      frame={robot.frame}
                      pastPaths={robot.past}
                      currentPath={robot.path}
                      legend={i === frame.robots.length - 1}
                    />
                    <figcaption>
                      Robot {i + 1} · attempt {robot.episodes + 1}
                    </figcaption>
                  </figure>
                ))}
              </div>
            )}
          </section>
          <aside className="panel live-side">
            <RewardChart points={curve} line={rolling} maxX={total} />
            <details>
              <summary>PPO settings for this run</summary>
              <table className="live-config">
                <tbody>
                  {Object.entries(status.config ?? {}).map(([k, v]) => (
                    <tr key={k}>
                      <th>{k}</th>
                      <td>{Array.isArray(v) ? v.join(' × ') : String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          </aside>
        </div>
      )}
    </div>
  );
}
