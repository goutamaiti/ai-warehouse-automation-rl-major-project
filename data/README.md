# data/

Output of real runs of the simulator. Nothing here is written by hand.

| Path | Written by | Contents |
|---|---|---|
| `results/drivers.md`, `drivers.json` | `scripts/evaluate.py` | The learned and classical drivers on the same warehouses |
| `training/driver_seed*.json` | `python -m training.train` | Learning curve of each training run |
| `recorded_run.json` | `scripts/record_run.py` | The run the site plays when no simulator is running |

The results of the earlier grid simulator, which the report and the two papers cite,
are in the tag `checkpoint-4-final-exam`.
