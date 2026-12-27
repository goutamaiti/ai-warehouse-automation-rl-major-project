import { useState } from 'react';

/** An order from the pick point that was just clicked. */
export default function OrderForm({ pick, stations, products, busy, onAdd, onClose }) {
  const [station, setStation] = useState(0);
  const [product, setProduct] = useState(products[0].id);
  const [urgent, setUrgent] = useState(false);
  return (
    <form
      className="panel order-form"
      onSubmit={(event) => {
        event.preventDefault();
        onAdd({ pickup: pick, station, product, urgent });
      }}
    >
      <strong>Pick point {pick + 1}</strong>
      <label>
        <span>Product</span>
        <select value={product} onChange={(event) => setProduct(event.target.value)}>
          {products.map(({ id, label, weight_kg: kg }) => <option key={id} value={id}>{label}, {kg} kg</option>)}
        </select>
      </label>
      <label>
        <span>Deliver to</span>
        <select value={station} onChange={(event) => setStation(Number(event.target.value))}>
          {stations.map((place, index) => <option key={place.join()} value={index}>Packing {index + 1}</option>)}
        </select>
      </label>
      <label>
        <span>Priority</span>
        <select value={urgent ? 'urgent' : 'normal'} onChange={(event) => setUrgent(event.target.value === 'urgent')}>
          <option value="normal">Normal</option>
          <option value="urgent">Urgent</option>
        </select>
      </label>
      <button type="submit" className="primary" disabled={busy}>Add order</button>
      <button type="button" onClick={onClose}>Cancel</button>
    </form>
  );
}
