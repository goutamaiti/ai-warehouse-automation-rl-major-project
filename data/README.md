# data/

Output of real runs of the simulator. Only the floors can be drawn by hand.

| Path | Written by | Contents |
|---|---|---|
| `results/drivers.md`, `drivers.json` | `scripts/evaluate.py` | The learned and classical drivers on the same warehouses |
| `results/speeds.md`, `speeds.json` | `scripts/evaluate_speeds.py` | The first learned driver, the one also trained at slow speeds, and the other two, at five speed limits |
| `floors/*.txt` | The site, or `python -m scripts.floors` | New floors, one character to a square metre. No driver was trained on them |
| `results/floors/` | `python -m scripts.floors test` | The trained driver on those floors, without retraining |
| `training/driver_seed*.json`, `driver_slow_seed*.json` | `python -m training.train` | Learning curve of each training run |
| `recorded_run.json` | `scripts/record_run.py` | The run the site plays when no simulator is running |

The results of the earlier grid simulator, which the report and the two papers cite,
are in the tag `checkpoint-4-final-exam`.
