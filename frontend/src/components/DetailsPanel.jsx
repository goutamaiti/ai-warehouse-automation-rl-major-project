import { useState } from 'react';

import { ROBOT_STATES, robotState } from '../floor3d/WarehouseScene';
import { clock, duration } from '../lib/format';

const load = (order, products) => {
  const product = products.find(({ id }) => id === order?.product);
  return product ? `${product.label}, ${product.weight_kg} kg` : 'Empty';
};

const sum = (robots, key) => robots.reduce((total, robot) => total + robot[key], 0);

function Figures({ frame }) {
  const { robots } = frame;
  const rows = [
    ['Warehouse clock', clock(frame.time)],
    ['Delivered', `${frame.delivered} of ${frame.placed}`],
    ['Waiting for a robot', frame.orders.filter(({ status }) => status === 'waiting').length],
    ['Robots on an order', `${robots.filter(({ order }) => order !== null).length} of ${robots.length}`],
    ['Robots charging', robots.filter((robot) => robotState(robot) === 'charging').length],
    ['Mean delivery time', frame.mean_delivery_s === null ? 'None yet' : clock(frame.mean_delivery_s)],
    frame.mean_urgent_s === null ? null : ['Mean, urgent orders', clock(frame.mean_urgent_s)],
    ['Distance driven', `${(sum(robots, 'driven_m') / 1000).toFixed(2)} km`],
    ['Bumps', sum(robots, 'touches')],
  ].filter(Boolean);
  return (
    <dl className="figures">
      {rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

function RobotDetails({ robot, order, layout }) {
  const docked = robot.state === 'docked';
  const wh = (robot.battery / 100) * layout.robot.battery_wh;
  const rows = [
    ['Speed', `${Math.abs(robot.speed).toFixed(2)} m/s`],
    ['Battery', `${wh.toFixed(1)} of ${layout.robot.battery_wh} Wh`],
    robot.watts < 0 ? ['Charging at', `${(-robot.watts).toFixed(1)} W`] : ['Using', `${robot.watts.toFixed(1)} W`],
    robot.state === 'off' ? null : [docked ? 'Full in' : 'Empty in about', duration(robot.minutes_left)],
    ['Order', order ? `${order.id}, to packing ${order.station + 1}` : 'None'],
    ['Load', robot.load_kg > 0 ? load(order, layout.products) : 'Empty'],
    ['Delivered', robot.delivered],
    ['Driven', `${robot.driven_m.toFixed(0)} m`],
    ['Bumps', robot.touches],
  ].filter(Boolean);
  return <dl>{rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>;
}

function Robots({ frame, layout, selected, onSelect }) {
  return (
    <ul className="list">
      {frame.robots.map((robot) => {
        const state = robotState(robot);
        const open = robot.id === selected;
        const level = Math.round(robot.battery);
        const health = level < 15 ? 'critical' : level < 35 ? 'low' : 'ok';
        return (
          <li key={robot.id} className={open ? 'is-open' : ''}>
            <button type="button" aria-expanded={open} onClick={() => onSelect(open ? null : robot.id)}>
              <i className="chip" style={{ background: ROBOT_STATES[state].colour }}>{robot.id}</i>
              <span>{ROBOT_STATES[state].label}</span>
              <span className={`battery is-${health}`}><i style={{ width: `${level}%` }} /></span>
              <span className="end">{level}%</span>
            </button>
            {open ? (
              <RobotDetails robot={robot} order={frame.orders.find(({ id }) => id === robot.order)} layout={layout} />
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

const STATUS = {
  waiting: () => 'Waiting',
  assigned: (order) => `Robot ${order.robot} collecting`,
  carried: (order) => `Robot ${order.robot} carrying`,
  delivered: (order) => `Delivered in ${clock(order.delivered - order.placed)}`,
};

function Orders({ frame, layout }) {
  if (!frame.orders.length) return <p className="note">No orders yet. Add some below, or click a pick point.</p>;
  // What is still to do comes first, then the newest deliveries.
  const open = frame.orders.filter(({ status }) => status !== 'delivered');
  const done = frame.orders.filter(({ status }) => status === 'delivered').sort((a, b) => b.delivered - a.delivered);
  return (
    <table className="orders">
      <thead><tr><th>Order</th><th>Load</th><th>Status</th></tr></thead>
      <tbody>
        {[...open, ...done].map((order) => (
          <tr key={order.id} className={`is-${order.status}`}>
            <td>{order.id}{order.urgent ? <b>Urgent</b> : null}</td>
            <td>{load(order, layout.products)}</td>
            <td>{STATUS[order.status](order)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The robot's published figures, which the simulation runs on. */
function RobotModel({ robot }) {
  const [short, long] = robot.runtime_hours;
  return (
    <p className="note">
      Robot: {robot.name}. Top speed {robot.max_speed} m/s, {robot.battery_wh} Wh battery
      lasting {short} to {long} hours, {robot.charge_hours} hours to charge, carries {robot.max_payload_kg} kg.
    </p>
  );
}

/** What is happening on the floor: figures for the run, then each robot or order. */
export default function DetailsPanel({ frame, layout, selected, onSelect }) {
  const [list, setList] = useState('robots');
  return (
    <>
      <Figures frame={frame} />
      <div className="switch" role="group" aria-label="List">
        <button type="button" aria-pressed={list === 'robots'} onClick={() => setList('robots')}>Robots</button>
        <button type="button" aria-pressed={list === 'orders'} onClick={() => setList('orders')}>Orders</button>
      </div>
      <div className="scroll">
        {list === 'robots'
          ? <Robots frame={frame} layout={layout} selected={selected} onSelect={onSelect} />
          : <Orders frame={frame} layout={layout} />}
      </div>
      <RobotModel robot={layout.robot} />
    </>
  );
}
