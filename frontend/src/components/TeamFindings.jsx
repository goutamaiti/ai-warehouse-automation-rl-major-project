import { useEffect, useState } from 'react';

import { loadFleetStudy } from '../lib/api';

/** The rows a reader needs: the two sizes that were tested, and the known weakness. */
const SHOWN = [
  { rules: 'default', robots: 5, label: '5 robots' },
  { rules: 'default', robots: 8, label: '8 robots' },
  { rules: 'dynamic_obstacles', robots: 8, label: '8 robots in moving traffic' },
];

const finished = (entry, seeds) => (entry ? `${entry.finished} of ${seeds}` : 'n/a');

/**
 * Robots trained together, against every comparison, read from data/marl/summary.json.
 * The sentence under the table is the claim the preregistration allows, and it must
 * not be strengthened here.
 */
export default function TeamFindings() {
  const [study, setStudy] = useState(null);

  useEffect(() => {
    let cancelled = false;
    loadFleetStudy('marl_summary')
      .then((data) => !cancelled && setStudy(data))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  if (!study) return null;
  const rows = SHOWN.map((shown) => ({
    ...shown,
    ...study.conditions.find(
      (c) => c.floor === 'small' && c.rules === shown.rules && c.robots === shown.robots
    ),
  }));

  return (
    <section className="team-findings">
      <h2 className="section-title">Robots that trained together</h2>
      <p className="muted">
        Runs that delivered all {study.orders} orders, on the small floor, with orders the robots
        never trained on. The team column is the middle of five training runs.
      </p>
      <div className="table-scroll">
        <table className="info-table">
          <thead>
            <tr>
              <th>Fleet</th>
              <th>Route planner (A*)</th>
              <th>Short written rule</th>
              <th>AI trained alone</th>
              <th>Team-trained AI</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td>{finished(row.astar, row.seeds)}</td>
                <td>{finished(row.local_rule, row.seeds)}</td>
                <td>{finished(row.hybrid, row.seeds)}</td>
                <td>
                  <strong>
                    {row.mappo.finished_median_seed} of {row.seeds}
                  </strong>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        <strong>What this shows:</strong> trained robots learned to share the floor, and finished
        far more runs than a robot trained alone. They did not beat the short written rule at 5
        robots, so the honest conclusion is that PPO learned what a simple rule already does.
        Sharing a view of the whole floor during training made no measured difference.
      </p>
      <p className="muted small">
        Robots learn moves only. Routes come from the map, and classic rules assign orders and
        goals. Simulation only, not compared with a real warehouse.
      </p>
    </section>
  );
}
