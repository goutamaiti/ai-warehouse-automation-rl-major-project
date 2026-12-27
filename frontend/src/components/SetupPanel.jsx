import {
  DRIVERS, FIRST_ORDERS, FLOORS, ORDER_FLOWS, PRODUCT_MIXES, RULES, TRAFFIC_LIMIT, URGENT_SHARES,
  changeSetup, driverFits, robotLimit, rulesFit,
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
export default function SetupPanel({ setup, onChange, connected, busy, onStart }) {
  const change = (part) => onChange(changeSetup(setup, part));
  const driver = DRIVERS.find(({ id }) => id === setup.driver);
  const limit = robotLimit(setup);
  return (
    <form
      className="setup"
      onSubmit={(event) => {
        event.preventDefault();
        onStart();
      }}
    >
      <Choice label="Floor" value={setup.floor} options={FLOORS} onChange={(floor) => change({ floor })} />
      <Choice
        label="Controller"
        value={setup.driver}
        options={DRIVERS.filter(({ id }) => driverFits(id, setup.floor))}
        onChange={(next) => change({ driver: next })}
      />
      <p className="note">{driver.note}</p>
      <label>
        <span>Robots</span>
        <input
          type="number" min="1" max={limit} required value={setup.robots}
          onChange={(event) => onChange({ ...setup, robots: event.target.value })}
        />
      </label>
      <Choice
        label="Battery"
        value={setup.rules}
        options={RULES.filter((rules) => rulesFit(rules, setup))}
        onChange={(rules) => change({ rules })}
      />
      <Amount
        label="Starting charge" unit="%" min="20" max="100" step="5"
        value={setup.startBattery} onChange={(startBattery) => change({ startBattery })}
      />
      <Amount
        label="People and forklifts" min="0" max={TRAFFIC_LIMIT[setup.floor]}
        value={setup.traffic} onChange={(traffic) => change({ traffic })}
      />
      <Choice label="Orders at the start" value={setup.firstOrders} options={FIRST_ORDERS} onChange={(firstOrders) => change({ firstOrders })} />
      <Choice label="New orders" value={setup.orderEvery} options={ORDER_FLOWS} onChange={(orderEvery) => change({ orderEvery })} />
      <Choice label="Urgent new orders" value={setup.urgentShare} options={URGENT_SHARES} onChange={(urgentShare) => change({ urgentShare })} />
      <Choice label="Products" value={setup.productMix} options={PRODUCT_MIXES} onChange={(productMix) => change({ productMix })} />
      <p className="note">Carrying a product costs 2% more battery per kg, an assumed figure.</p>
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
