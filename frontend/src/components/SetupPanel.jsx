import {
  DRIVERS, FIRST_ORDERS, ORDER_FLOWS, PRODUCT_MIXES, SPEED_LIMITS, URGENT_SHARES, VISIONS,
  changeSetup,
} from '../lib/setup';

function Choice({ label, value, options, onChange }) {
  return (
    <label>
      <span>{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(options.find(({ id }) => String(id) === event.target.value).id)}
      >
        {options.map(({ id, label: name }) => <option key={id} value={id}>{name}</option>)}
      </select>
    </label>
  );
}

function Amount({ label, unit = '', value, onChange, ...range }) {
  return (
    <label className="amount">
      <span>{label}</span>
      <output>{value}{unit}</output>
      <input type="range" value={value} onChange={(event) => onChange(Number(event.target.value))} {...range} />
    </label>
  );
}

/** Everything a run starts from. */
export default function SetupPanel({ setup, floors, onChange, connected, busy, onStart, onNewFloor }) {
  const change = (part) => onChange(changeSetup(setup, part, floors));
  const floor = floors.find(({ id }) => id === setup.floor);
  return (
    <form
      className="setup"
      onSubmit={(event) => {
        event.preventDefault();
        onStart();
      }}
    >
      <Choice label="Floor" value={setup.floor} options={floors} onChange={(next) => change({ floor: next })} />
      <button type="button" onClick={onNewFloor} disabled={!connected}>New floors and tests</button>
      <Choice label="Driver" value={setup.driver} options={DRIVERS} onChange={(driver) => change({ driver })} />
      <p className="note">{DRIVERS.find(({ id }) => id === setup.driver).note}</p>
      <Choice label="Robot vision" value={setup.vision} options={VISIONS} onChange={(vision) => change({ vision })} />
      <Choice label="Speed limit" value={setup.speedLimit} options={SPEED_LIMITS} onChange={(speedLimit) => change({ speedLimit })} />
      <Amount label="Robots" min="1" max={floor.robots} value={setup.robots} onChange={(robots) => change({ robots })} />
      <Amount label="People walking" min="0" max={floor.people} value={setup.people} onChange={(people) => change({ people })} />
      <Amount
        label="Starting charge" unit="%" min="15" max="100" step="5"
        value={setup.startBattery} onChange={(startBattery) => change({ startBattery })}
      />
      <Choice label="Orders at the start" value={setup.firstOrders} options={FIRST_ORDERS} onChange={(firstOrders) => change({ firstOrders })} />
      <Choice label="New orders" value={setup.orderEvery} options={ORDER_FLOWS} onChange={(orderEvery) => change({ orderEvery })} />
      <Choice label="Urgent new orders" value={setup.urgentShare} options={URGENT_SHARES} onChange={(urgentShare) => change({ urgentShare })} />
      <Choice label="Products" value={setup.productMix} options={PRODUCT_MIXES} onChange={(productMix) => change({ productMix })} />
      <button type="submit" className="primary" disabled={!connected || busy}>
        {busy ? 'Starting…' : 'Start live run'}
      </button>
      {connected ? null : (
        <p className="note">
          The simulator is not running, so a recorded run is playing. To set up your own, start it on
          this computer with <code>uvicorn backend.main:app</code>, then come back to this page.
        </p>
      )}
    </form>
  );
}
