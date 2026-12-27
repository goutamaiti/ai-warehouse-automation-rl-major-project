Written by scripts/floors.py. PPO was trained only on the floors `small` and `large`; none of
these floors was used for training or tuning. 30 warehouse minutes per run, the same seeds for
every driver. Deliveries are per robot per hour, mean and 95% interval over the seeds. The gain
is PPO against that driver, seed by seed, with its 95% interval.

| Floor | Size | Robots | People | Vision | Seeds | Driver | Deliveries | PPO gain | Bumps per km | Stuck per robot hour |
|---|---|---|---|---|---|---|---|---|---|---|
| dead_ends_medium_10 | 44 × 28 m | 10 | 6 | 360° | 10 | PPO | 23.46 ± 0.77 |  | 2.64 | 0.0 |
| dead_ends_medium_10 | 44 × 28 m | 10 | 6 | 360° | 10 | DWA | 22.72 ± 0.75 | +3.3% ± 2.1 | 3.43 | 0.0 |
| dead_ends_medium_10 | 44 × 28 m | 10 | 6 | 360° | 10 | A* | 20.52 ± 1.41 | +14.3% ± 5.3 | 0.25 | 1.26 |
| dead_ends_medium_10 | 44 × 28 m | 20 | 12 | 360° | 10 | PPO | 22.75 ± 0.59 |  | 5.21 | 0.0 |
| dead_ends_medium_10 | 44 × 28 m | 20 | 12 | 360° | 10 | DWA | 21.34 ± 0.4 | +6.6% ± 1.4 | 7.01 | 0.06 |
| dead_ends_medium_10 | 44 × 28 m | 20 | 12 | 360° | 10 | A* | 16.62 ± 1.24 | +36.9% ± 8 | 0.38 | 2.58 |
| fishbone_large_10 | 59 × 45 m | 10 | 6 | 360° | 10 | PPO | 16.48 ± 0.28 |  | 2.23 | 0.0 |
| fishbone_large_10 | 59 × 45 m | 10 | 6 | 360° | 10 | DWA | 16.04 ± 0.28 | +2.7% ± 1.2 | 2.22 | 0.0 |
| fishbone_large_10 | 59 × 45 m | 10 | 6 | 360° | 10 | A* | 15.94 ± 0.28 | +3.4% ± 1 | 0.01 | 0.0 |
| fishbone_large_10 | 59 × 45 m | 20 | 12 | 360° | 10 | PPO | 15.98 ± 0.26 |  | 5.39 | 0.0 |
| fishbone_large_10 | 59 × 45 m | 20 | 12 | 360° | 10 | DWA | 15.55 ± 0.33 | +2.8% ± 1.2 | 4.13 | 0.03 |
| fishbone_large_10 | 59 × 45 m | 20 | 12 | 360° | 10 | A* | 15.34 ± 0.25 | +4.2% ± 1.2 | 0.11 | 0.0 |
| islands_medium_10 | 38 × 29 m | 8 | 5 | 360° | 10 | PPO | 31.15 ± 0.75 |  | 2.82 | 0.0 |
| islands_medium_10 | 38 × 29 m | 8 | 5 | 360° | 10 | DWA | 30.2 ± 0.69 | +3.1% ± 1.4 | 5.17 | 0.0 |
| islands_medium_10 | 38 × 29 m | 8 | 5 | 360° | 10 | A* | 29.68 ± 0.61 | +5% ± 1.2 | 0.07 | 0.05 |
| islands_medium_10 | 38 × 29 m | 17 | 10 | 360° | 10 | PPO | 30.14 ± 0.38 |  | 5.95 | 0.0 |
| islands_medium_10 | 38 × 29 m | 17 | 10 | 360° | 10 | DWA | 28.58 ± 0.53 | +5.5% ± 1.1 | 10.92 | 0.06 |
| islands_medium_10 | 38 × 29 m | 17 | 10 | 360° | 10 | A* | 27.89 ± 0.53 | +8.1% ± 1 | 0.37 | 0.15 |
| l_shape_medium_10 | 41 × 28 m | 9 | 5 | 360° | 10 | PPO | 31.98 ± 0.61 |  | 2.77 | 0.0 |
| l_shape_medium_10 | 41 × 28 m | 9 | 5 | 360° | 10 | DWA | 30.11 ± 0.57 | +6.2% ± 1.8 | 5.94 | 0.16 |
| l_shape_medium_10 | 41 × 28 m | 9 | 5 | 360° | 10 | A* | 28.2 ± 0.99 | +13.4% ± 4 | 0.39 | 1.11 |
| l_shape_medium_10 | 41 × 28 m | 19 | 11 | 360° | 10 | PPO | 30.72 ± 0.36 |  | 6.55 | 0.0 |
| l_shape_medium_10 | 41 × 28 m | 19 | 11 | 360° | 10 | DWA | 27.73 ± 0.33 | +10.8% ± 1.6 | 11.36 | 0.14 |
| l_shape_medium_10 | 41 × 28 m | 19 | 11 | 360° | 10 | A* | 25.01 ± 0.33 | +22.8% ± 1.8 | 0.66 | 1.87 |
| rows_medium_10 | 44 × 26 m | 10 | 6 | 360° | 10 | PPO | 29.58 ± 0.45 |  | 3.09 | 0.0 |
| rows_medium_10 | 44 × 26 m | 10 | 6 | 360° | 10 | DWA | 27.98 ± 0.43 | +5.7% ± 1.7 | 4.91 | 0.08 |
| rows_medium_10 | 44 × 26 m | 10 | 6 | 360° | 10 | A* | 27.9 ± 0.49 | +6% ± 1.1 | 0.16 | 0.0 |
| rows_medium_10 | 44 × 26 m | 20 | 12 | 360° | 10 | PPO | 28.68 ± 0.36 |  | 7.05 | 0.0 |
| rows_medium_10 | 44 × 26 m | 20 | 12 | 360° | 10 | DWA | 24.57 ± 2.05 | +16.7% ± 8 | 11.6 | 1.15 |
| rows_medium_10 | 44 × 26 m | 20 | 12 | 360° | 10 | A* | 26.22 ± 0.33 | +9.4% ± 1.2 | 0.55 | 0.0 |
| zones_large_10 | 61 × 37 m | 10 | 6 | 360° | 10 | PPO | 30.54 ± 0.48 |  | 0.91 | 0.02 |
| zones_large_10 | 61 × 37 m | 10 | 6 | 360° | 10 | DWA | 29.62 ± 0.38 | +3.1% ± 1.1 | 4.42 | 0.04 |
| zones_large_10 | 61 × 37 m | 10 | 6 | 360° | 10 | A* | 26.16 ± 3.06 | +16.7% ± 10.8 | 0.27 | 1.52 |
| zones_large_10 | 61 × 37 m | 20 | 12 | 360° | 10 | PPO | 28.82 ± 0.43 |  | 3.02 | 0.34 |
| zones_large_10 | 61 × 37 m | 20 | 12 | 360° | 10 | DWA | 25.88 ± 1.2 | +11.4% ± 4.3 | 9.43 | 1.27 |
| zones_large_10 | 61 × 37 m | 20 | 12 | 360° | 10 | A* | 23.55 ± 1.8 | +22.4% ± 7.8 | 1.18 | 2.13 |
