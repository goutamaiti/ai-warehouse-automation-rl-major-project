import { useEffect, useMemo, useRef, useState } from 'react';
import WarehouseCanvas from './WarehouseCanvas';
import PlaybackControls from './PlaybackControls';
import { useEpisodePlayer } from '../lib/useEpisodePlayer';
import {
  liveClip,
  liveCurve,
  liveFloors,
  liveSnapshots,
  liveStatus,
  startLive,
  stopLive,
} from '../lib/live';

const HOW =
  "Every few thousand steps we take the robot's current brain and give it the same test task, so you can see it improve. Nothing here is recorded in advance.";
function caption(state) {
  if (state === 'running') return `Training is running on this computer right now. ${HOW}`;
  if (state === 'idle') return `Press Start and a robot will learn on this computer while you watch. ${HOW}`;
  return `This run trained on this computer and has ${state}. ${HOW}`;
}
const ROLLING = 20;

function fmtTime(s) {
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
}

/** A small SVG scatter/line chart of real points against training timestep. */
function Chart({ title, points, yKey, maxX, line, failKey, yLabel }) {
  const W = 420;
  const H = 160;
  const P = 34;
  if (!points.length) {
    return (
      <figure className="live-chart">
        <figcaption>{title}</figcaption>
        <p className="muted">Waiting for the first data point…</p>
      </figure>
    );
  }
  const ys = points.map((p) => p[yKey]).concat(line ? line.map((p) => p.y) : []);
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
        <text x={P + 4} y={H - 4} className="tick">{yLabel}</text>
        {points.map((p, i) => (
          <circle
            key={i}
            cx={x(p.timestep)}
            cy={y(p[yKey])}
            r={failKey ? 3.5 : 1.6}
            className={failKey && !p[failKey] ? 'pt fail' : 'pt'}
          />
        ))}
        {line && line.length > 1 && (
          <polyline
            className="roll"
            fill="none"
            points={line.map((p) => `${x(p.x)},${y(p.y)}`).join(' ')}
          />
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
  const [snaps, setSnaps] = useState([]);
  const [curve, setCurve] = useState([]);
  const [clip, setClip] = useState(null);
  const [pick, setPick] = useState(null); // null = follow the latest snapshot
  const [raw, setRaw] = useState(false);
  const [error, setError] = useState(null);
  const runId = useRef(null);

  useEffect(() => {
    liveFloors().then(setFloors).catch((e) => setError(e.message));
    liveStatus().then(setStatus).catch(() => {});
  }, []);

  const floor = floors.find((f) => f.scenario === scenario);
  // While a run exists, the form shows that run's floor and steps, so the badges describe it.
  useEffect(() => {
    if (status.scenario) {
      setScenario(status.scenario);
      setSteps(status.timesteps_total);
    }
  }, [status.run_id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll once a second while a run exists; after it ends, one final fetch.
  useEffect(() => {
    let stop = false;
    let timer;
    async function tick() {
      try {
        const st = await liveStatus();
        if (stop) return;
        if (st.run_id && st.run_id !== runId.current) {
          runId.current = st.run_id;
          // A new run: fetch its history from the start, not from the old run's length.
          snapsLen.current = 0;
          curveLen.current = 0;
          setSnaps([]);
          setCurve([]);
          setClip(null);
          setPick(null);
        }
        setStatus(st);
        if (st.run_id) {
          const [ns, nc, cl] = await Promise.all([
            liveSnapshots(snapsLen.current),
            liveCurve(curveLen.current),
            liveClip(),
          ]);
          if (stop) return;
          if (ns.length) setSnaps((s) => s.concat(ns));
          if (nc.length) setCurve((c) => c.concat(nc));
          // Keep the same clip object unless a newer clip exists, so playback is not restarted every poll.
          setClip((old) => (cl && (!old || old.timestep !== cl.timestep) ? cl : old));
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
  }, [status.run_id, status.state === 'running']); // eslint-disable-line react-hooks/exhaustive-deps

  const snapsLen = useRef(0);
  const curveLen = useRef(0);
  snapsLen.current = snaps.length;
  curveLen.current = curve.length;

  const shown = pick === null ? snaps[snaps.length - 1] : snaps[pick];
  const replay = raw ? clip?.replay ?? null : shown?.replay ?? null;
  const player = useEpisodePlayer(replay);

  // Autoplay each new episode so the page moves on its own in front of judges.
  useEffect(() => {
    if (!replay) return;
    // seek() stops playback, then the functional toggle starts it from frame 0.
    player.seek(0);
    player.togglePlay();
  }, [replay]); // eslint-disable-line react-hooks/exhaustive-deps

  const rolling = useMemo(() => {
    const out = [];
    for (let i = ROLLING - 1; i < curve.length; i += 1) {
      const w = curve.slice(i - ROLLING + 1, i + 1);
      out.push({ x: curve[i].timestep, y: w.reduce((a, p) => a + p.reward, 0) / ROLLING });
    }
    return out;
  }, [curve]);

  const running = status.state === 'running';
  const differs = floor && steps !== floor.paper_timesteps;
  const total = status.timesteps_total ?? steps;

  async function onStart() {
    setError(null);
    try {
      const st = await startLive(scenario, Number(steps));
      setStatus(st);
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
            <select value={scenario} onChange={(e) => {
                const next = floors.find((f) => f.scenario === e.target.value);
                setScenario(e.target.value);
                if (next) setSteps(next.paper_timesteps);
              }} disabled={running}>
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
            <div className="stage-header">
              <div className="seg" role="group" aria-label="View">
                <button type="button" className={!raw ? 'active' : ''} onClick={() => setRaw(false)}>
                  Test snapshots
                </button>
                <button type="button" className={raw ? 'active' : ''} onClick={() => setRaw(true)}>
                  Raw exploration
                </button>
              </div>
            </div>
            <p className="live-label">
              {raw
                ? clip
                  ? `What the learner is doing in training at step ${clip.timestep.toLocaleString()}, random exploration included`
                  : 'Waiting for the first exploration clip…'
                : shown
                  ? `Policy at training step ${shown.timestep.toLocaleString()} · Same task as test episode 1 in the paper (seed 1000) · deterministic · ${shown.success ? `delivered in ${shown.steps} steps` : 'did not finish'}`
                  : 'Waiting for the first snapshot…'}
            </p>
            {replay && (
              <>
                <WarehouseCanvas layout={replay.layout} frame={player.frame} trail={player.trail} />
                <PlaybackControls
                  playing={player.playing}
                  onTogglePlay={player.togglePlay}
                  frameIndex={player.frameIndex}
                  totalFrames={player.totalFrames}
                  onSeek={player.seek}
                  speed={player.speed}
                  onSpeedChange={player.setSpeed}
                />
              </>
            )}
            {!raw && snaps.length > 1 && (
              <label className="live-slider">
                Snapshot {(pick ?? snaps.length - 1) + 1} of {snaps.length}
                <input
                  type="range"
                  min="0"
                  max={snaps.length - 1}
                  value={pick ?? snaps.length - 1}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    setPick(v === snaps.length - 1 ? null : v);
                  }}
                />
                {pick !== null && (
                  <button type="button" onClick={() => setPick(null)}>
                    Follow latest
                  </button>
                )}
              </label>
            )}
          </section>
          <aside className="panel live-side">
            <Chart
              title="Reward per training episode (dots: every episode; line: rolling mean of last 20)"
              points={curve}
              yKey="reward"
              maxX={total}
              line={rolling}
              yLabel="reward"
            />
            <Chart
              title="Test snapshot: steps to finish (red: did not finish)"
              points={snaps}
              yKey="steps"
              maxX={total}
              failKey="success"
              yLabel="steps"
            />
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
