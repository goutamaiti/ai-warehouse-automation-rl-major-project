import { useState } from 'react';

import { ROBOT_STATES, robotState } from '../floor3d/WarehouseScene';

const load = (order, products) => {
  const product = products.find(({ id }) => id === order?.product);
  return product ? `${product.label}, ${product.weight_kg} kg` : 'Package';
};

function Figures({ frame }) {
  const { fleet, queue, robots, requests, ticks } = frame;
  const urgent = queue.mean_turnaround_by_priority?.urgent;
  const rows = [
    ['Delivered', `${fleet.tasks_delivered} of ${requests.length}`],
    ['Waiting for a robot', queue.waiting],
    ['Robots working', `${robots.filter((r) => r.alive && r.task).length} of ${robots.length}`],
    ['Out of charge', robots.filter((r) => !r.alive).length],
    ['Mean delivery time', queue.mean_turnaround == null ? 'None yet' : `${queue.mean_turnaround.toFixed(1)} steps`],
    urgent == null ? null : ['Mean, urgent orders', `${urgent.toFixed(1)} steps`],
    ['Times robots blocked', fleet.blocked_by_robot],
    ['Step', ticks],
  ].filter(Boolean);
  return (
    <dl className="figures">
      {rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

function Robots({ frame, layout, selected, onSelect }) {
  return (
    <ul className="list">
      {frame.robots.map((robot) => {
        const state = robotState(robot, layout);
        const open = robot.id === selected;
        const order = robot.task && frame.requests.find(({ id }) => id === robot.task.id);
        const level = Math.max(0, Math.min(100, Math.round(robot.battery)));
        return (
          <li key={robot.id} className={open ? 'is-open' : ''}>
            <button type="button" aria-expanded={open} onClick={() => onSelect(open ? null : robot.id)}>
              <i className="chip" style={{ background: ROBOT_STATES[state].colour }}>{robot.id}</i>
              <span>{ROBOT_STATES[state].label}</span>
              <span className={`battery is-${robot.battery_state}`}><i style={{ width: `${level}%` }} /></span>
              <span className="end">{level}%</span>
            </button>
            {open ? (
              <dl>
                <div><dt>Order</dt><dd>{order ? `${order.id}, ${robot.carrying ? 'on the way to packing' : 'on the way to collect'}` : 'None'}</dd></div>
                <div><dt>Load</dt><dd>{robot.carrying ? load(order, layout.products ?? []) : 'Empty'}</dd></div>
                <div><dt>Delivered</dt><dd>{robot.counters.tasks_delivered}</dd></div>
                <div><dt>Moves</dt><dd>{robot.counters.moves}</dd></div>
                <div><dt>Times blocked</dt><dd>{robot.counters.blocked_by_robot}</dd></div>
              </dl>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function status(order, robots) {
  if (order.status === 'waiting') return 'Waiting';
  if (order.status === 'delivered') return `Delivered by ${order.robot_id}`;
  const robot = robots.find(({ id }) => id === order.robot_id);
  if (order.status === 'failed' || robot?.alive === false) return `Robot ${order.robot_id} ran flat`;
  return `Robot ${order.robot_id} ${robot?.carrying ? 'carrying' : 'collecting'}`;
}

function Orders({ frame, layout }) {
  if (!frame.requests.length) return <p className="note">No orders yet. Add some below, or click a pick point.</p>;
  // What is still to do comes first, then the newest deliveries.
  const open = frame.requests.filter(({ status: s }) => s !== 'delivered');
  const done = frame.requests.filter(({ status: s }) => s === 'delivered').reverse();
  return (
    <table className="orders">
      <thead><tr><th>Order</th><th>Load</th><th>Status</th></tr></thead>
      <tbody>
        {[...open, ...done].map((order) => (
          <tr key={order.id} className={`is-${order.status}`}>
            <td>{order.id}{order.priority === 'urgent' ? <b>Urgent</b> : null}</td>
            <td>{load(order, layout.products ?? [])}</td>
            <td>{status(order, frame.robots)}</td>
          </tr>
        ))}
      </tbody>
    </table>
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
    </>
  );
}
