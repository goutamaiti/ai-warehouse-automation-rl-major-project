Written by scripts/evaluate.py: 30 warehouse minutes per run, seeds 9100 to 9109, the same for every driver.

Deliveries are per robot per hour, mean and 95% interval over the seeds. A bump is one
contact with a rack, a robot or a person. Stuck counts minutes-long stops on the way.

| Floor | Robots | People | Vision | Driver | Deliveries | Bumps per km | of these, people | Stuck per robot hour |
|---|---|---|---|---|---|---|---|---|
| small | 4 | 2 | 360° | A* | 51.6 ± 1.13 | 0.45 | 0.08 | 0.0 |
| small | 4 | 2 | 360° | dynamic window | 50.7 ± 1.18 | 12.16 | 0.78 | 0.05 |
| small | 4 | 2 | 360° | learned, training seed 0 | 55.3 ± 0.83 | 2.26 | 0.4 | 0.0 |
| small | 4 | 2 | 360° | learned, training seed 1 | 54.7 ± 0.86 | 3.54 | 0.4 | 0.0 |
| small | 4 | 2 | 360° | learned, training seed 2 | 54.75 ± 0.91 | 5.65 | 0.6 | 0.0 |
| small | 4 | 2 | 180° | A* | 50.5 ± 1.37 | 1.42 | 0.13 | 0.5 |
| small | 4 | 2 | 180° | dynamic window | 50.9 ± 1.2 | 16.9 | 0.73 | 0.1 |
| small | 4 | 2 | 180° | learned, training seed 0 | 54.75 ± 0.94 | 3.31 | 0.44 | 0.05 |
| small | 4 | 2 | 180° | learned, training seed 1 | 55.05 ± 0.85 | 3.78 | 0.64 | 0.0 |
| small | 4 | 2 | 180° | learned, training seed 2 | 54.55 ± 1.12 | 5.29 | 0.52 | 0.0 |
| small | 8 | 4 | 360° | A* | 47.0 ± 0.6 | 1.4 | 0.36 | 0.03 |
| small | 8 | 4 | 360° | dynamic window | 41.7 ± 1.74 | 19.89 | 1.82 | 1.43 |
| small | 8 | 4 | 360° | learned, training seed 0 | 52.05 ± 0.69 | 8.33 | 1.18 | 0.0 |
| small | 8 | 4 | 360° | learned, training seed 1 | 51.77 ± 0.56 | 8.76 | 1.2 | 0.05 |
| small | 8 | 4 | 360° | learned, training seed 2 | 51.42 ± 0.71 | 14.16 | 1.27 | 0.1 |
| small | 8 | 4 | 180° | A* | 36.58 ± 6.85 | 25.56 | 0.36 | 3.45 |
| small | 8 | 4 | 180° | dynamic window | 40.15 ± 1.72 | 70.55 | 1.31 | 2.45 |
| small | 8 | 4 | 180° | learned, training seed 0 | 51.02 ± 1.28 | 9.57 | 0.83 | 0.23 |
| small | 8 | 4 | 180° | learned, training seed 1 | 51.98 ± 0.66 | 8.68 | 1.53 | 0.0 |
| small | 8 | 4 | 180° | learned, training seed 2 | 51.05 ± 0.83 | 17.72 | 1.49 | 0.03 |
| large | 10 | 4 | 360° | A* | 24.26 ± 0.42 | 0.06 | 0.06 | 0.0 |
| large | 10 | 4 | 360° | dynamic window | 24.18 ± 0.43 | 5.06 | 0.37 | 0.02 |
| large | 10 | 4 | 360° | learned, training seed 0 | 25.2 ± 0.48 | 1.06 | 0.18 | 0.0 |
| large | 10 | 4 | 360° | learned, training seed 1 | 25.08 ± 0.53 | 1.41 | 0.11 | 0.0 |
| large | 10 | 4 | 360° | learned, training seed 2 | 24.76 ± 0.47 | 2.97 | 0.21 | 0.0 |
| large | 10 | 4 | 180° | A* | 24.14 ± 0.47 | 0.17 | 0.04 | 0.02 |
| large | 10 | 4 | 180° | dynamic window | 24.0 ± 0.52 | 10.26 | 0.32 | 0.28 |
| large | 10 | 4 | 180° | learned, training seed 0 | 25.22 ± 0.5 | 1.71 | 0.22 | 0.0 |
| large | 10 | 4 | 180° | learned, training seed 1 | 25.28 ± 0.54 | 2.1 | 0.25 | 0.0 |
| large | 10 | 4 | 180° | learned, training seed 2 | 24.98 ± 0.52 | 5.47 | 0.27 | 0.0 |
| large | 20 | 12 | 360° | A* | 22.71 ± 0.27 | 0.59 | 0.25 | 0.03 |
| large | 20 | 12 | 360° | dynamic window | 20.76 ± 2.74 | 10.62 | 0.96 | 0.88 |
| large | 20 | 12 | 360° | learned, training seed 0 | 24.31 ± 0.21 | 3.54 | 0.58 | 0.0 |
| large | 20 | 12 | 360° | learned, training seed 1 | 24.03 ± 0.25 | 3.17 | 0.67 | 0.0 |
| large | 20 | 12 | 360° | learned, training seed 2 | 23.85 ± 0.23 | 6.14 | 0.73 | 0.0 |
| large | 20 | 12 | 180° | A* | 20.44 ± 2.89 | 13.53 | 0.22 | 1.15 |
| large | 20 | 12 | 180° | dynamic window | 21.38 ± 1.24 | 33.09 | 0.92 | 0.9 |
| large | 20 | 12 | 180° | learned, training seed 0 | 24.26 ± 0.27 | 3.93 | 0.58 | 0.0 |
| large | 20 | 12 | 180° | learned, training seed 1 | 24.27 ± 0.28 | 4.09 | 0.7 | 0.0 |
| large | 20 | 12 | 180° | learned, training seed 2 | 24.02 ± 0.25 | 9.37 | 0.65 | 0.0 |
| fort_pierce | 9 | 6 | 360° | A* | 7.02 ± 0.34 | 0.01 | 0.01 | 0.0 |
| fort_pierce | 9 | 6 | 360° | dynamic window | 6.96 ± 0.33 | 0.29 | 0.01 | 0.0 |
| fort_pierce | 9 | 6 | 360° | learned, training seed 0 | 7.0 ± 0.31 | 0.08 | 0.04 | 0.0 |
| fort_pierce | 9 | 6 | 360° | learned, training seed 1 | 7.04 ± 0.36 | 0.03 | 0.01 | 0.0 |
| fort_pierce | 9 | 6 | 360° | learned, training seed 2 | 7.04 ± 0.34 | 0.44 | 0.03 | 0.0 |
| fort_pierce | 9 | 6 | 180° | A* | 6.98 ± 0.32 | 0.0 | 0.0 | 0.0 |
| fort_pierce | 9 | 6 | 180° | dynamic window | 6.98 ± 0.3 | 0.45 | 0.01 | 0.0 |
| fort_pierce | 9 | 6 | 180° | learned, training seed 0 | 7.02 ± 0.33 | 0.16 | 0.06 | 0.0 |
| fort_pierce | 9 | 6 | 180° | learned, training seed 1 | 7.02 ± 0.33 | 0.15 | 0.01 | 0.0 |
| fort_pierce | 9 | 6 | 180° | learned, training seed 2 | 7.04 ± 0.34 | 1.39 | 0.04 | 0.0 |
| fort_pierce | 18 | 12 | 360° | A* | 7.0 ± 0.32 | 0.0 | 0.0 | 0.0 |
| fort_pierce | 18 | 12 | 360° | dynamic window | 6.94 ± 0.33 | 0.81 | 0.09 | 0.0 |
| fort_pierce | 18 | 12 | 360° | learned, training seed 0 | 7.08 ± 0.35 | 0.14 | 0.03 | 0.0 |
| fort_pierce | 18 | 12 | 360° | learned, training seed 1 | 7.1 ± 0.34 | 0.07 | 0.04 | 0.0 |
| fort_pierce | 18 | 12 | 360° | learned, training seed 2 | 7.09 ± 0.33 | 0.92 | 0.03 | 0.0 |
| fort_pierce | 18 | 12 | 180° | A* | 7.02 ± 0.36 | 0.0 | 0.0 | 0.0 |
| fort_pierce | 18 | 12 | 180° | dynamic window | 7.02 ± 0.33 | 1.19 | 0.12 | 0.0 |
| fort_pierce | 18 | 12 | 180° | learned, training seed 0 | 7.1 ± 0.33 | 0.38 | 0.02 | 0.0 |
| fort_pierce | 18 | 12 | 180° | learned, training seed 1 | 7.11 ± 0.31 | 0.3 | 0.05 | 0.0 |
| fort_pierce | 18 | 12 | 180° | learned, training seed 2 | 7.09 ± 0.33 | 2.58 | 0.08 | 0.0 |
