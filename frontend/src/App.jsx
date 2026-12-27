import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import DetailsPanel from './components/DetailsPanel';
import OrderForm from './components/OrderForm';
import SetupPanel from './components/SetupPanel';
import Stage, { StageGuard } from './components/Stage';
import { loadRecording } from './lib/recording';
import { DRIVERS, FIRST_SETUP } from './lib/setup';
import { addOrder, advanceFloor, connect, floorState, startFloor, stopFloor, streamFloor } from './lib/simulator';

const SPEEDS = [
  { seconds: 0.5, label: 'Slow' },
  { seconds: 0.25, label: 'Normal' },
  { seconds: 0.12, label: 'Fast' },
  { seconds: 0.05, label: 'Very fast' },
];

const VIEWS = [
  { id: 'overview', label: 'Overview' },
  { id: 'top', label: 'From above' },
  { id: 'follow', label: 'Follow' },
  { id: 'ride', label: 'Ride along' },
];

/** Steps the finished recording rests on before it starts over. */
const REST = 20;

const WIDE = window.matchMedia('(min-width: 1000px)');

const pick = (choices) => choices[Math.floor(Math.random() * choices.length)];

/** Why the floor cannot carry on, or which robots look stuck. */
function trouble(frame, driver) {
  if (frame?.stopped) {
    if (!frame.stopped_reason?.includes('deadlocked')) return `The run ended: ${frame.stopped_reason}.`;
    const why = driver === 'ppo' ? ' These robots were trained alone, so neither gives way.' : '';
    return `The run ended: the robots jammed and none can move.${why}`;
  }
  const stuck = frame?.fleet?.stalled_robots ?? [];
  if (!stuck.length) return null;
  return `${stuck.length > 1 ? 'Robots' : 'Robot'} ${stuck.join(', ')} got no closer to the target for 60 steps.`;
}

export default function App() {
  const [recording, setRecording] = useState(null);
  const [tick, setTick] = useState(0);
  // The live run, when there is one: its floor, its newest frame, what it was set up with.
  const [live, setLive] = useState(null);
  const [connected, setConnected] = useState(false);
  const [setup, setSetup] = useState(FIRST_SETUP);

  const [playing, setPlaying] = useState(true);
  const [seconds, setSeconds] = useState(0.25);
  const [view, setView] = useState('overview');
  const [selected, setSelected] = useState(null);
  const [cell, setCell] = useState(null);
  const [night, setNight] = useState(false);
  const [wide, setWide] = useState(WIDE.matches);
  const [open, setOpen] = useState({ setup: false, details: WIDE.matches });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const layout = live?.layout ?? recording?.layout;
  const frame = useMemo(
    () => live?.frame ?? recording?.frameAt(Math.min(tick, recording.length - 1)),
    [live, recording, tick]
  );
  const stopped = Boolean(live?.frame.stopped);
  const isLive = Boolean(live);

  useEffect(() => {
    loadRecording().then(setRecording, (problem) => setError(problem.message));
  }, []);

  useEffect(() => {
    const look = () => connect().then(setConnected);
    look();
    // Someone who went to start the simulator finds it connected on coming back.
    window.addEventListener('focus', look);
    return () => window.removeEventListener('focus', look);
  }, []);

  useEffect(() => {
    const onChange = () => {
      setWide(WIDE.matches);
      setOpen({ setup: false, details: WIDE.matches });
    };
    WIDE.addEventListener('change', onChange);
    return () => WIDE.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = night ? 'night' : 'day';
  }, [night]);

  // One clock at a time: the simulator's stream, or a timer through the recording.
  useEffect(() => {
    if (!playing) return undefined;
    if (isLive) {
      return streamFloor({
        tickSeconds: seconds,
        onFrame: (next) => {
          // The simulator ends the stream when a floor stops, so stop listening
          // first, or the browser reports a dropped connection.
          if (next.stopped) setPlaying(false);
          if (next.robots) setLive((now) => now && { ...now, frame: next });
        },
        onError: (problem) => {
          setError(problem.message);
          setPlaying(false);
        },
      });
    }
    if (!recording) return undefined;
    const timer = setInterval(
      () => setTick((now) => (now >= recording.length + REST ? 0 : now + 1)),
      seconds * 1000
    );
    return () => clearInterval(timer);
  }, [playing, isLive, live?.run, recording, seconds]);

  const guard = async (work) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  };

  const showFloor = () => {
    setSelected(null);
    setCell(null);
    setView('overview');
  };

  const addOrders = async (floor, count, priority = 'normal') => {
    for (let i = 0; i < count; i += 1) {
      await addOrder({
        pickup: pick(floor.pickup_choices),
        dropoff: pick(floor.dropoff_choices),
        priority,
        product: pick(floor.products).id,
      });
    }
  };
  const refresh = async () => {
    const next = await floorState();
    setLive((now) => now && { ...now, frame: next });
  };

  const onStart = () =>
    guard(async () => {
      setPlaying(false);
      const started = await startFloor(setup);
      await addOrders(started.layout, setup.firstOrders);
      showFloor();
      setLive({ run: Date.now(), layout: started.layout, frame: await floorState(), setup });
      setPlaying(true);
      setOpen((now) => ({ ...now, setup: false }));
    });

  const onStop = () =>
    guard(async () => {
      setPlaying(false);
      await stopFloor();
      showFloor();
      setLive(null);
      setTick(0);
      setPlaying(true);
      setOpen((now) => ({ ...now, setup: true }));
    });

  const onStep = () =>
    guard(async () => {
      const next = await advanceFloor(1);
      setLive((now) => now && { ...now, frame: next });
    });

  const onAdd = (count, priority) =>
    guard(async () => {
      await addOrders(layout, count, priority);
      await refresh();
    });

  const onAddFrom = (order) =>
    guard(async () => {
      await addOrder({ ...order, product: pick(layout.products).id });
      setCell(null);
      await refresh();
    });

  const onSelect = (id) => {
    setSelected(id);
    if (id === null && (view === 'follow' || view === 'ride')) setView('overview');
  };

  const chooseView = (next) => {
    if ((next === 'follow' || next === 'ride') && selected === null) {
      const robot = frame.robots.find((r) => r.alive && r.task) ?? frame.robots.find((r) => r.alive);
      if (!robot) return;
      setSelected(robot.id);
    }
    setView(next);
  };

  const onPickCell = useCallback((picked) => setCell(isLive ? picked : null), [isLive]);

  const insets = useMemo(() => {
    const [left, right] = [open.setup, open.details].map((shown) => (wide && shown ? 324 : 12));
    return { left, right, top: wide && open.setup && open.details ? 12 : 60, bottom: wide ? 72 : 124 };
  }, [open, wide]);

  const toggle = (name) =>
    // On a narrow screen one panel covers the floor, so opening one closes the other.
    setOpen((now) => (wide ? { ...now, [name]: !now[name] } : { setup: false, details: false, [name]: !now[name] }));

  const message = error ?? trouble(live?.frame, live?.setup.driver);
  const runs = live && {
    robots: live.frame.robots.length,
    driver: DRIVERS.find(({ id }) => id === live.setup.driver).label,
  };

  return (
    <main className={wide || !(open.setup || open.details) ? '' : 'has-sheet'}>
      {layout ? (
        <StageGuard>
          <Stage
            layout={layout}
            frame={frame}
            tickSeconds={seconds}
            night={night}
            selected={selected}
            view={view}
            cell={cell}
            insets={insets}
            onSelect={onSelect}
            onPickCell={onPickCell}
            onView={setView}
          />
        </StageGuard>
      ) : null}

      <section className={`panel side left${open.setup ? '' : ' is-closed'}`} aria-label="Set-up">
        <header>
          <h1>Warehouse simulation</h1>
          <button type="button" className={open.setup || live ? '' : 'primary'} aria-expanded={open.setup} onClick={() => toggle('setup')}>
            {open.setup ? 'Hide' : live ? 'This run' : wide ? 'Set up a run' : 'Set up'}
          </button>
        </header>
        {open.setup ? (
          <div className="scroll">
            {live ? (
              <div className="setup">
                <p>Live run: {runs.robots} robots, {runs.driver}.</p>
                <p className="note">{DRIVERS.find(({ id }) => id === live.setup.driver).note}</p>
                <button type="button" onClick={onStop} disabled={busy}>Stop and change the set-up</button>
              </div>
            ) : (
              <SetupPanel setup={setup} onChange={setSetup} connected={connected} busy={busy} onStart={onStart} />
            )}
          </div>
        ) : null}
      </section>

      {frame ? (
        <section className={`panel side right${open.details ? '' : ' is-closed'}`} aria-label="Details">
          <header>
            <h2>{live ? 'Live run' : 'Recorded run'}</h2>
            <button type="button" aria-expanded={open.details} onClick={() => toggle('details')}>
              {open.details ? 'Hide' : 'Details'}
            </button>
          </header>
          {open.details ? (
            <>
              <p className="note">
                {live
                  ? 'A demonstration, not a measured result.'
                  : `10 robots, A* route planner, tight battery, seed ${recording.seed}.`}
              </p>
              <DetailsPanel frame={frame} layout={layout} selected={selected} onSelect={onSelect} />
            </>
          ) : null}
        </section>
      ) : null}

      <div className="middle" style={wide ? { left: insets.left, right: insets.right } : undefined}>
        {message ? (
          <p className="panel message" role="alert">
            {message}
            {stopped ? <button type="button" onClick={onStart} disabled={busy}>Start again</button> : null}
            {error ? <button type="button" onClick={() => setError(null)}>Close</button> : null}
          </p>
        ) : null}
        {cell && live ? (
          <OrderForm
            key={cell.join()} cell={cell} stations={layout.dropoff_choices} busy={busy || stopped}
            onAdd={onAddFrom} onClose={() => setCell(null)}
          />
        ) : null}
        <div className="panel dock">
          <button type="button" className="primary" onClick={() => setPlaying(!playing)} disabled={stopped || !frame}>
            {playing ? 'Pause' : 'Play'}
          </button>
          {live ? <button type="button" onClick={onStep} disabled={playing || busy || stopped}>Step</button> : null}
          <select aria-label="Speed" value={seconds} onChange={(event) => setSeconds(Number(event.target.value))}>
            {SPEEDS.map((speed) => <option key={speed.label} value={speed.seconds}>{speed.label}</option>)}
          </select>
          {live ? (
            <>
              <button type="button" onClick={() => onAdd(5)} disabled={busy || stopped}>Add 5 orders</button>
              <button type="button" onClick={() => onAdd(1, 'urgent')} disabled={busy || stopped}>Add urgent</button>
            </>
          ) : null}
          <div className="switch" role="group" aria-label="Camera">
            {VIEWS.map(({ id, label }) => (
              <button key={id} type="button" aria-pressed={view === id} onClick={() => chooseView(id)}>{label}</button>
            ))}
          </div>
          <button type="button" aria-pressed={night} onClick={() => setNight(!night)}>Night</button>
        </div>
      </div>
    </main>
  );
}
