import { useState } from 'react';

/** An order from the pick point that was just clicked. */
export default function OrderForm({ cell, stations, busy, onAdd, onClose }) {
  const [station, setStation] = useState(0);
  const [priority, setPriority] = useState('normal');
  return (
    <form
      className="panel order-form"
      onSubmit={(event) => {
        event.preventDefault();
        onAdd({ pickup: cell, dropoff: stations[station], priority });
      }}
    >
      <strong>Pick point, row {cell[0]}, column {cell[1]}</strong>
      <label>
        <span>Deliver to</span>
        <select value={station} onChange={(event) => setStation(Number(event.target.value))}>
          {stations.map((place, index) => <option key={place.join()} value={index}>Packing {index + 1}</option>)}
        </select>
      </label>
      <label>
        <span>Priority</span>
        <select value={priority} onChange={(event) => setPriority(event.target.value)}>
          <option value="normal">Normal</option>
          <option value="urgent">Urgent</option>
        </select>
      </label>
      <button type="submit" className="primary" disabled={busy}>Add order</button>
      <button type="button" onClick={onClose}>Cancel</button>
    </form>
  );
}
