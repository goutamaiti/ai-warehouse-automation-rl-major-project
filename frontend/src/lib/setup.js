/** What a run can be set up with, and which choices do not go together. */

export const FLOORS = [
  { id: 'rmfs', label: 'Large, 46 × 30' },
  { id: 'default', label: 'Small, 21 × 15' },
];

export const DRIVERS = [
  {
    id: 'astar',
    label: 'A* route planner',
    note: 'Plans a shortest route for each robot, and plans again when the way is blocked.',
  },
  {
    id: 'marl',
    label: 'Multi-agent RL',
    note: 'One policy, trained with every robot together, chooses each move. Fixed rules assign orders and goals.',
  },
  {
    id: 'ppo',
    label: 'Single-agent PPO',
    note: 'Trained with one robot, so it sees the others only as moving obstacles and can jam. Fixed rules assign orders and drive charging trips.',
  },
];

/** Each set of battery rules, and what it starts the other settings from. */
export const RULES = [
  { id: 'default', label: 'Standard', traffic: 0, startBattery: 100 },
  { id: 'dynamic_obstacles', label: 'Standard, moving traffic', traffic: 8, startBattery: 100 },
  // Each tight battery is sized for one floor. The small floor's covers 67 moves,
  // about one round trip on the large floor, so robots there run flat.
  { id: 'battery_large_floor', label: 'Tight', floor: 'rmfs', traffic: 0, startBattery: 45 },
  { id: 'battery_tuned', label: 'Tight', floor: 'default', traffic: 0, startBattery: 45 },
];

export const ORDER_FLOWS = [
  { id: 0, label: 'None' },
  { id: 20, label: 'Every 20 steps' },
  { id: 12, label: 'Every 12 steps' },
  { id: 6, label: 'Every 6 steps' },
];

export const FIRST_ORDERS = [0, 5, 20, 40].map((id) => ({ id, label: id ? String(id) : 'None' }));

export const URGENT_SHARES = [
  { id: 0, label: 'None' },
  { id: 0.2, label: '1 in 5' },
  { id: 0.5, label: 'Half' },
];

export const PRODUCT_MIXES = [
  { id: 'mixed', label: 'Mixed, 1 to 20 kg' },
  { id: 'light', label: 'Light, 1 to 3 kg' },
  { id: 'heavy', label: 'Heavy, 9 to 20 kg' },
];

/** The most people and forklifts offered. In 800-step trials with the route
 *  planner no floor jammed at these numbers; at 20 on the small floor one did. */
export const TRAFFIC_LIMIT = { default: 12, rmfs: 25 };

/** The most robots the trained team was tested with on each floor. */
const TEAM_LIMIT = { default: 8, rmfs: 20 };

export const robotLimit = ({ driver, floor }) => (driver === 'marl' ? TEAM_LIMIT[floor] : undefined);

/** Single-agent PPO has only seen the small floor, and runs flat on a tight battery. */
export const driverFits = (driver, floor) => driver !== 'ppo' || floor === 'default';
export const rulesFit = (rules, { floor, driver }) =>
  (!rules.floor || rules.floor === floor) && (driver !== 'ppo' || !rules.floor);

export const FIRST_SETUP = {
  floor: 'rmfs',
  driver: 'astar',
  rules: 'battery_large_floor',
  robots: 10,
  traffic: 8,
  startBattery: 45,
  firstOrders: 20,
  orderEvery: 12,
  urgentShare: 0.2,
  productMix: 'mixed',
};

/** Applies one change, then moves anything it rules out to the nearest choice. */
export function changeSetup(setup, change) {
  const next = { ...setup, ...change };
  if (!driverFits(next.driver, next.floor)) next.driver = 'astar';
  const chosen = RULES.find((rules) => rules.id === next.rules);
  if (!rulesFit(chosen, next)) {
    const same = RULES.find((rules) => rules.label === chosen.label && rulesFit(rules, next));
    next.rules = (same ?? RULES[0]).id;
  }
  if (next.rules !== setup.rules) {
    const { traffic, startBattery } = RULES.find((rules) => rules.id === next.rules);
    Object.assign(next, { traffic, startBattery });
  }
  next.traffic = Math.min(next.traffic, TRAFFIC_LIMIT[next.floor]);
  const limit = robotLimit(next);
  if (limit && next.robots > limit) next.robots = limit;
  return next;
}
