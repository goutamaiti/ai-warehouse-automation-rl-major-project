import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import DetailsPanel from './components/DetailsPanel';
import FloorLab from './components/FloorLab';
import OrderForm from './components/OrderForm';
import RobotMind from './components/RobotMind';
import SetupPanel from './components/SetupPanel';
import Stage, { StageGuard } from './components/Stage';
import { loadRecording } from './lib/recording';
import { DRIVERS, FIRST_SETUP, allFloors, changeSetup } from './lib/setup';
import {
  addOrder, addRandomOrders, connect, listFloors, skipAhead, startFloor, stopFloor, streamFloor, watchRobot,
} from './lib/simulator';

/** Warehouse seconds per real second. A battery lasts hours, so 1× shows how the
 *  robots really move and the fast ones show a working day. */
const SPEEDS = [
  { id: 1, label: 'Real time' },
  { id: 4, label: '4× faster' },
  { id: 20, label: '20× faster' },
  { id: 40, label: '40× faster' },
];

/** Real seconds between frames, the same rule as the stream in backend/main.py. */
const frameGap = (speed) => Math.max(0.05, 0.2 / speed);

const VIEWS = [
  { id: 'overview', label: 'Overview' },
  { id: 'top', label: 'From above' },
  { id: 'follow', label: 'Follow' },
  { id: 'ride', label: 'Ride along' },
];

/** Frames the finished recording rests on before it starts over. */
const REST = 20;

const WIDE = window.matchMedia('(min-width: 1000px)');

/** Why the floor cannot carry on, or which robots look stuck. */
function trouble(frame) {
  if (!frame) return null;
  if (frame.finished) return `The run ended: ${frame.finished}.`;
  const stuck = frame.robots.filter((robot) => robot.stuck).map(({ id }) => id);
  if (!stuck.length) return null;
  return `${stuck.length > 1 ? 'Robots' : 'Robot'} ${stuck.join(', ')} got no closer to the target for a minute.`;
}

export default function App() {
  const [recording, setRecording] = useState(null);
  const [tick, setTick] = useState(0);
  // The live run, when there is one: its floor, its newest frame, what it was set up with.
  const [live, setLive] = useState(null);
  const [connected, setConnected] = useState(false);
  const [setup, setSetup] = useState(FIRST_SETUP);

  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(4);
  const [view, setView] = useState('overview');
  const [selected, setSelected] = useState(null);
  const [pick, setPick] = useState(null);
  const [night, setNight] = useState(false);
  const [wide, setWide] = useState(WIDE.matches);
  const [open, setOpen] = useState({ setup: false, details: WIDE.matches, mind: WIDE.matches });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // New floors: what is saved in the simulator, and whether their page is open.
  const [designs, setDesigns] = useState({ floors: [], styles: [] });
  const [lab, setLab] = useState(false);

  const layout = live?.layout ?? recording?.layout;
  const frame = useMemo(
    () => live?.frame ?? recording?.frameAt(Math.min(tick, recording.length - 1)),
    [live, recording, tick]
  );
  const stopped = Boolean(live?.frame.finished);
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

  const loadDesigns = useCallback(async () => {
    const found = await listFloors();
    setDesigns(found);
    return found.floors;
  }, []);

  useEffect(() => {
    if (connected) loadDesigns().catch((problem) => setError(problem.message));
  }, [connected, loadDesigns]);

  useEffect(() => {
    const onChange = () => {
      setWide(WIDE.matches);
      setOpen({ setup: false, details: WIDE.matches, mind: WIDE.matches });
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
        speed,
        onFrame: (next) => {
          // The simulator ends the stream when a run is over, so stop listening
          // first, or the browser reports a dropped connection.
          if (next.finished) setPlaying(false);
          setLive((now) => now && { ...now, frame: next });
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
      (recording.gap / speed) * 1000
    );
    return () => clearInterval(timer);
  }, [playing, isLive, live?.run, recording, speed]);

  // The simulator sends what the selected robot sees with each frame.
  useEffect(() => {
    if (!isLive) return;
    watchRobot(selected).then(
      (frame) => setLive((now) => now && { ...now, frame }),
      (problem) => setError(problem.message)
    );
  }, [isLive, live?.run, selected]);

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
    setPick(null);
    setView('overview');
  };

  const show = (frame) => setLive((now) => now && { ...now, frame });

  const start = (chosen) =>
    guard(async () => {
      setPlaying(false);
      const started = await startFloor(chosen);
      showFloor();
      setLive({ run: Date.now(), layout: started.layout, frame: started.frame, setup: chosen });
      setPlaying(true);
      setOpen((now) => ({ ...now, setup: false }));
    });

  const onStart = () => start(live?.setup ?? setup);

  const closeLab = useCallback(() => setLab(false), []);

  const onWatchFloor = (floor) => {
    const chosen = changeSetup(
      { ...setup, driver: 'learned' }, { floor: floor.id, robots: floor.robots }, allFloors(designs.floors)
    );
    setSetup(chosen);
    setLab(false);
    start(chosen);
  };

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

  // The stream is the warehouse's clock, so it rests while time is skipped.
  const onSkip = () =>
    guard(async () => {
      const before = playing;
      setPlaying(false);
      const frame = await skipAhead(10);
      show(frame);
      setPlaying(before && !frame.finished);
    });

  const onAdd = (count, urgent) => guard(async () => show(await addRandomOrders(count, urgent)));

  const onAddFrom = (order) =>
    guard(async () => {
      show(await addOrder(order));
      setPick(null);
    });

  const onSelect = (id) => {
    setSelected(id);
    if (id === null && (view === 'follow' || view === 'ride')) setView('overview');
  };

  const chooseView = (next) => {
    if ((next === 'follow' || next === 'ride') && selected === null) {
      const robot = frame.robots.find(({ order }) => order !== null) ?? frame.robots[0];
      setSelected(robot.id);
    }
    setView(next);
  };

  const onPick = useCallback((picked) => setPick(isLive ? picked : null), [isLive]);

  // What the selected robot sees takes the set-up panel's place while that is closed.
  const mind = open.mind && !open.setup && selected !== null;

  const insets = useMemo(() => {
    const [left, right] = [open.setup || mind, open.details].map((shown) => (wide && shown ? 324 : 12));
    return { left, right, top: wide && (open.setup || mind) && open.details ? 12 : 60, bottom: wide ? 72 : 124 };
  }, [open, mind, wide]);

  const toggle = (name) =>
    // On a narrow screen one panel covers the floor, so opening one closes the other.
    setOpen((now) => (wide ? { ...now, [name]: !now[name] } : { setup: false, details: false, mind: false, [name]: !now[name] }));

  const message = error ?? trouble(live?.frame);
  const runs = live && {
    robots: live.frame.robots.length,
    driver: DRIVERS.find(({ id }) => id === live.setup.driver).label,
  };

  return (
    <main className={wide || !(open.setup || open.details || mind) ? '' : 'has-sheet'}>
      {layout ? (
        <StageGuard>
          <Stage
            layout={layout}
            frame={frame}
            frameSeconds={isLive ? frameGap(speed) : (recording?.gap ?? 1) / speed}
            night={night}
            selected={selected}
            view={view}
            pick={pick}
            insets={insets}
            onSelect={onSelect}
            onPick={onPick}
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
                <button type="button" onClick={() => setLab(true)}>New floors and tests</button>
              </div>
            ) : (
              <SetupPanel
                setup={setup} floors={allFloors(designs.floors)} onChange={setSetup} connected={connected} busy={busy}
                onStart={onStart} onNewFloor={() => setLab(true)}
              />
            )}
          </div>
        ) : null}
      </section>

      {frame && mind ? (
        <RobotMind robot={frame.robots[selected]} look={frame.look} live={isLive} onHide={() => toggle('mind')} />
      ) : null}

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
                  : `${recording.setup.robots} robots, ${DRIVERS.find(({ id }) => id === recording.setup.driver).label} driver.`}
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
        {pick !== null && live ? (
          <OrderForm
            key={pick} pick={pick} stations={layout.stations} products={layout.products} busy={busy || stopped}
            onAdd={onAddFrom} onClose={() => setPick(null)}
          />
        ) : null}
        <div className="panel dock">
          <button type="button" className="primary" onClick={() => setPlaying(!playing)} disabled={stopped || !frame}>
            {playing ? 'Pause' : 'Play'}
          </button>
                    <select aria-label="Speed" value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
            {SPEEDS.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
          </select>
          {live ? (
            <>
              <button type="button" onClick={onSkip} disabled={busy || stopped}>{busy ? 'Working…' : 'Skip 10 min'}</button>
              <button type="button" onClick={() => onAdd(5)} disabled={busy || stopped}>Add 5 orders</button>
              <button type="button" onClick={() => onAdd(1, true)} disabled={busy || stopped}>Add urgent</button>
            </>
          ) : null}
          <div className="switch" role="group" aria-label="Camera">
            {VIEWS.map(({ id, label }) => (
              <button key={id} type="button" aria-pressed={view === id} onClick={() => chooseView(id)}>{label}</button>
            ))}
          </div>
          {selected !== null ? (
            <button type="button" aria-pressed={mind} onClick={() => (open.setup && open.mind ? toggle('setup') : toggle('mind'))}>
              What robot {selected} sees
            </button>
          ) : null}
          <button type="button" aria-pressed={night} onClick={() => setNight(!night)}>Night</button>
        </div>
      </div>

      {lab ? (
        <FloorLab
          floors={designs.floors} styles={designs.styles} onSaved={loadDesigns} onOpen={onWatchFloor}
          onClose={closeLab}
        />
      ) : null}
    </main>
  );
}
