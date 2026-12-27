import { useCallback, useEffect, useRef, useState } from 'react';

import {
  generateFloor, readFloor, saveFloor, startFloorTest, stopFloorTest, floorTestState,
} from '../lib/simulator';

/** What a square metre can be. simulation/picture.py reads the same colours. */
const TOOLS = [
  { symbol: 'R', label: 'Racking', colour: '#2f66b2' },
  { symbol: '#', label: 'Wall', colour: '#1e242c' },
  { symbol: '.', label: 'Floor', colour: '#ffffff' },
  { symbol: 's', label: 'Pick point', colour: '#2f9e55' },
  { symbol: 'P', label: 'Packing', colour: '#dc2626' },
  { symbol: 'D', label: 'Dock', colour: '#7c3aed' },
];
const COLOURS = Object.fromEntries(TOOLS.map(({ symbol, colour }) => [symbol, colour]));

const SIZES = [
  { id: 'small', label: 'Small, about 24 × 18 m' },
  { id: 'medium', label: 'Medium, about 40 × 28 m' },
  { id: 'large', label: 'Large, about 64 × 42 m' },
];

const NAMES = { driver_seed0: 'PPO', classical: 'DWA', astar: 'A*' };
const LEARNED = 'driver_seed0';

const grid = (drawing) => drawing.trimEnd().split('\n').map((line) => [...line]);

/** The design as coloured squares that can be painted over. */
function Plan({ drawing, tool, onPaint }) {
  const canvas = useRef(null);
  const cells = grid(drawing);
  const [rows, cols] = [cells.length, cells[0].length];
  const px = Math.max(8, Math.floor(1200 / cols));

  useEffect(() => {
    const ctx = canvas.current.getContext('2d');
    ctx.fillStyle = '#d3dae1';
    ctx.fillRect(0, 0, cols * px, rows * px);
    cells.forEach((line, r) => line.forEach((symbol, c) => {
      ctx.fillStyle = COLOURS[symbol];
      ctx.fillRect(c * px, r * px, px - 1, px - 1);
    }));
  }, [drawing, px]);

  const paint = (event) => {
    if (!(event.buttons & 1)) return;
    const box = canvas.current.getBoundingClientRect();
    const c = Math.floor(((event.clientX - box.left) / box.width) * cols);
    const r = Math.floor(((event.clientY - box.top) / box.height) * rows);
    // The outer wall stays: robots must not be able to leave.
    if (r < 1 || c < 1 || r >= rows - 1 || c >= cols - 1 || cells[r][c] === tool) return;
    cells[r][c] = tool;
    onPaint(cells.map((line) => line.join('')).join('\n'));
  };

  return (
    <canvas
      ref={canvas} width={cols * px} height={rows * px} style={{ aspectRatio: `${cols} / ${rows}` }}
      role="img" aria-label={`Floor plan, ${cols} by ${rows} metres`}
      onPointerDown={paint} onPointerMove={paint}
    />
  );
}

/** How much more PPO delivered than another driver, and whether that is more than chance. */
function Gain({ gain }) {
  if (!gain) return '–';
  const { percent, interval } = gain;
  const clear = Math.abs(percent) > interval;
  return <span className={clear ? (percent > 0 ? 'better' : 'worse') : ''}>{percent > 0 ? '+' : ''}{percent}% ± {interval}</span>;
}

/** One figure for every driver, so that what PPO does worse shows as well. */
function Each({ group, figure }) {
  return Object.entries(NAMES).filter(([id]) => group.drivers[id]).map(([id, label]) => (
    <span key={id} className="each"><small>{label}</small> {group.drivers[id][figure]}</span>
  ));
}

function Results({ floors, test, busy, shown, onShow, onTest, onStop, onOpen }) {
  // A* joined later than the first tests, so only some floors may have it.
  const others = ['astar', 'classical'].filter((id) => floors.some(({ result }) => result?.summary[0].ppo_gain[id]));
  const running = (id) => test.running && test.floor === id;
  return (
    <table className="orders results">
      <thead>
        <tr>
          <th>Floor</th><th>Robots</th><th>PPO deliveries</th>
          {others.map((id) => <th key={id}>PPO against {NAMES[id]}</th>)}
          <th>Bumps per km</th><th>Times stuck</th><th aria-label="Actions" />
        </tr>
      </thead>
      {floors.map((floor) => {
        const groups = floor.result?.summary ?? [null];
        return (
          <tbody key={floor.id} className={floor.id === shown ? 'is-shown' : ''}>
            {groups.map((group, i) => (
              <tr key={group?.robots ?? 'none'}>
                {i === 0 ? (
                  <td rowSpan={groups.length}>
                    <button type="button" className="link" onClick={() => onShow(floor)}>{floor.id.replaceAll('_', ' ')}</button>
                    <small>{floor.width} × {floor.height} m</small>
                  </td>
                ) : null}
                {group ? (
                  <>
                    <td>{group.robots}</td>
                    <td>{group.drivers[LEARNED].deliveries_per_robot_hour} ± {group.drivers[LEARNED].interval}</td>
                    {others.map((id) => <td key={id}><Gain gain={group.ppo_gain[id]} /></td>)}
                    <td><Each group={group} figure="bumps_per_km" /></td>
                    <td><Each group={group} figure="stuck_per_robot_hour" /></td>
                  </>
                ) : (
                  <td colSpan={5 + others.length - 1}>
                    {running(floor.id) ? `Testing: ${test.done} of ${test.total || '…'} runs` : 'Not tested yet'}
                  </td>
                )}
                {i === 0 ? (
                  <td rowSpan={groups.length} className="actions">
                    {running(floor.id) ? (
                      <button type="button" onClick={onStop}>Stop</button>
                    ) : floor.result ? null : (
                      <button type="button" onClick={() => onTest(floor.id)} disabled={test.running || busy}>Test</button>
                    )}
                    <button type="button" onClick={() => onOpen(floor)} disabled={busy}>Watch in 3D</button>
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        );
      })}
    </table>
  );
}

/** Make a floor, or bring one, and measure the trained driver on it as it is. */
export default function FloorLab({ floors, styles, onSaved, onOpen, onClose }) {
  const [style, setStyle] = useState(styles[0]?.id);
  const [size, setSize] = useState('medium');
  const [width, setWidth] = useState(40);
  const [tool, setTool] = useState('R');
  const [name, setName] = useState('');
  // ``saved`` is the id of the floor on show, or null once it differs from any saved one.
  const [design, setDesign] = useState(null);
  const [notes, setNotes] = useState([]);
  const [test, setTest] = useState({ running: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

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

  const generate = () =>
    guard(async () => {
      const seed = Math.floor(Math.random() * 1e6);
      const made = await generateFloor({ style, size, seed });
      setDesign({ drawing: made.drawing, saved: null });
      setName(`${style} ${size} ${seed}`);
      setNotes([]);
    });

  const upload = (file) =>
    file && guard(async () => {
      const read = await readFloor(file, width);
      setDesign({ drawing: read.drawing, saved: null });
      setName(file.name.replace(/\.[^.]*$/, ''));
      setNotes(read.notes);
    });

  const show = useCallback((floor) => {
    setDesign({ drawing: floor.drawing, saved: floor.id });
    setName(floor.id.replaceAll('_', ' '));
    setNotes([]);
  }, []);

  useEffect(() => {
    if (!design && floors.length) show(floors[0]);
  }, [design, floors, show]);

  const save = async () => {
    const kept = await saveFloor(name, design.drawing);
    const floor = (await onSaved()).find(({ id }) => id === kept.id);
    show(floor);
    setNotes(kept.notes);
    return floor;
  };

  const measure = (id) => guard(async () => setTest(await startFloorTest(id)));

  // A test goes on in the simulator when this page is closed, so ask on opening too.
  useEffect(() => {
    let last = false;
    const look = () => floorTestState().then((now) => {
      setTest(now);
      if (last && !now.running) {
        onSaved();
        if (now.error) setError(now.error);
      }
      last = now.running;
    }, () => {});
    look();
    const timer = setInterval(look, 1000);
    return () => clearInterval(timer);
  }, [onSaved]);

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const tested = floors.find(({ id }) => id === design?.saved)?.result;

  return (
    <section className="panel lab" role="dialog" aria-label="New floors">
      <header>
        <h2>New floors</h2>
        <p className="note">
          The model was trained on two floors only, and is never trained on these. Every driver gets the same orders.
        </p>
        <button type="button" onClick={onClose}>Close</button>
      </header>
      <div className="lab-body">
        <div className="setup">
          <h3>Generate a floor</h3>
          <label>
            <span>Layout</span>
            <select value={style} onChange={(event) => setStyle(event.target.value)}>
              {styles.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <label>
            <span>Size</span>
            <select value={size} onChange={(event) => setSize(event.target.value)}>
              {SIZES.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <button type="button" onClick={generate} disabled={busy}>Generate</button>

          <h3>Or upload your design</h3>
          <label>
            <span>Real width, metres</span>
            <input type="number" min="8" max="100" value={width} onChange={(event) => setWidth(Number(event.target.value))} />
          </label>
          <input
            type="file" accept="image/*,.txt" aria-label="Picture or text file" disabled={busy}
            onChange={(event) => {
              upload(event.target.files[0]);
              // So that the same file can be chosen again with another width.
              event.target.value = '';
            }}
          />
          <p className="note">A plan seen from above, with racking darker than the floor. PNG, JPG or TXT.</p>

          <h3>Paint to change it</h3>
          <div className="tools">
            {TOOLS.map(({ symbol, label, colour }) => (
              <button key={symbol} type="button" aria-pressed={tool === symbol} onClick={() => setTool(symbol)}>
                <i style={{ background: colour }} />{label}
              </button>
            ))}
          </div>

          {design ? (
            <>
              <label>
                <span>Name</span>
                <input type="text" maxLength="40" value={name} onChange={(event) => setName(event.target.value)} disabled={design.saved !== null} />
              </label>
              {design.saved === null ? (
                <>
                  <button
                    type="button" className="primary" disabled={busy || test.running}
                    onClick={() => guard(async () => setTest(await startFloorTest((await save()).id)))}
                  >
                    Save and test the model
                  </button>
                  <button type="button" onClick={() => guard(save)} disabled={busy}>Only save</button>
                </>
              ) : (
                <p className="note">{tested ? 'Saved and tested.' : 'Saved.'} Painting on it makes a new floor.</p>
              )}
            </>
          ) : null}
        </div>
        <div className="lab-main">
          {error ? <p className="message" role="alert">{error}</p> : null}
          {notes.length ? <ul className="note">{notes.map((note) => <li key={note}>{note}</li>)}</ul> : null}
          {design ? (
            <Plan
              drawing={design.drawing} tool={tool}
              onPaint={(drawing) => setDesign({ drawing, saved: null })}
            />
          ) : (
            <p className="note">Generate a floor or upload one, and it shows here.</p>
          )}
          {floors.length ? (
            <>
              <Results
                floors={floors} test={test} busy={busy} shown={design?.saved}
                onShow={show} onTest={measure} onStop={() => guard(async () => setTest(await stopFloorTest()))} onOpen={onOpen}
              />
              <p className="note">
                Deliveries are per robot per hour. ± is the 95% interval over the runs; a difference is coloured only when it is
                larger than that. Stuck is per robot per hour. A* and DWA are the classical drivers.
              </p>
            </>
          ) : null}
        </div>
      </div>
    </section>
  );
}
