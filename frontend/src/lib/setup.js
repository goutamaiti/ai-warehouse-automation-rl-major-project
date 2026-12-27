/** What a run can be set up with. The limits are the simulator's own. */

export const FLOORS = [
  { id: 'fort_pierce', label: 'Amazon, Fort Pierce, 194 × 55 m', robots: 18, people: 12 },
  { id: 'large', label: 'Drawn, large, 46 × 30 m', robots: 20, people: 12 },
  { id: 'small', label: 'Drawn, small, 21 × 15 m', robots: 8, people: 4 },
];

export const DRIVERS = [
  {
    id: 'learned',
    label: 'Learned (RL)',
    note: 'One trained network, shared by every robot, turns what the lidar sees into wheel speeds five times a second.',
  },
  {
    id: 'classical',
    label: 'Classical (DWA)',
    note: 'Tries out arcs the wheels could follow five times a second and takes the best one that hits nothing.',
  },
  {
    id: 'astar',
    label: 'Classical (A*)',
    note: 'Plans the shortest path round everything the lidar sees with A* five times a second, and steers along it.',
  },
];

export const VISIONS = [
  { id: 360, label: 'All round, 360°' },
  { id: 180, label: 'Front only, 180°' },
];

export const SPEED_LIMITS = [
  { id: 0.46, label: 'Full, 0.46 m/s' },
  { id: 0.306, label: 'Safe, 0.31 m/s' },
];

export const ORDER_FLOWS = [
  { id: 0, label: 'None' },
  { id: 60, label: 'Every minute' },
  { id: 20, label: 'Every 20 seconds' },
  { id: 10, label: 'Every 10 seconds' },
];

export const FIRST_ORDERS = [0, 5, 10, 20].map((id) => ({ id, label: id ? String(id) : 'None' }));

export const URGENT_SHARES = [
  { id: 0, label: 'None' },
  { id: 0.2, label: '1 in 5' },
  { id: 0.5, label: 'Half' },
];

export const PRODUCT_MIXES = [
  { id: 'mixed', label: 'Mixed, 1 to 9 kg' },
  { id: 'light', label: 'Light, 1 to 2 kg' },
  { id: 'heavy', label: 'Heavy, 6 to 9 kg' },
];

export const FIRST_SETUP = {
  floor: 'fort_pierce',
  driver: 'learned',
  vision: 360,
  speedLimit: 0.46,
  robots: 18,
  people: 12,
  startBattery: 100,
  firstOrders: 10,
  orderEvery: 20,
  urgentShare: 0.2,
  productMix: 'mixed',
};

/** The built-in floors and the saved designs. */
export const allFloors = (saved) => [
  ...FLOORS,
  ...saved.map(({ id, width, height, robots }) => ({
    id, robots, people: 12, label: `${id.replaceAll('_', ' ')}, ${width} × ${height} m`,
  })),
];

/** Applies one change, and keeps the numbers within what the floor holds. */
export function changeSetup(setup, change, floors) {
  const next = { ...setup, ...change };
  const floor = floors.find(({ id }) => id === next.floor);
  if (next.robots > floor.robots) next.robots = floor.robots;
  if (next.people > floor.people) next.people = floor.people;
  return next;
}
