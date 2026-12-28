# Change log and checkpoints

Every change pushed to GitHub is listed here. A checkpoint is a saved state of the
whole project with a name you can return to. Newest is at the top.

| Checkpoint | Date | What it added | On GitHub | Going back to the checkpoint below it removes |
|---|---|---|---|---|
| No tag yet | 2026-12-28 | A second PPO version trained at slow speeds too, and both versions, the dynamic window and A* measured at five speed limits. The site keeps the first version | No, waiting for approval | The slow-speed version and its results |
| No tag yet | 2026-12-27 | For a selected robot in a live run: what its lidar sees, what drives its command, and its training reward as it is earned | No, waiting for approval | That panel |
| No tag yet | 2026-12-27 | New floors: generate one, upload a plan or paint it, then test the trained driver on it without retraining, on the site or with `python -m scripts.floors` | No, waiting for approval | The New floors page, the saved floors and their results |
| No tag yet | 2026-12-27 | A floor from a real building: a true-size slice of Amazon's warehouse in Fort Pierce, Florida, with a dimensioned plan. An A* driver, and all drivers measured on that floor | No, waiting for approval | That floor, its plan and the A* driver |
| No tag yet | 2026-12-27 | Continuous motion: robots with the published speed, battery and charging of an iRobot Create 3, a 360° or 180° lidar, a newly trained driver and a dynamic window driver. Replaces the grid simulator, its models and its results | No, waiting for approval | Continuous motion. The grid simulator, its models and `data/` return |
| No tag yet | 2026-12-27 | Clean-up: the site is one full-page 3D floor with everything laid over it, and also plays a recorded run in 3D. Earlier the same day: the 3D view and the warehouse settings | No, waiting for approval | The 3D site. The old pages, slides, demo sheets, diaries and older paper drafts return |
| `checkpoint-4-final-exam` | 2026-12-19 | Multi-agent RL (IPPO/MAPPO), PPO drivers on the live floor, Dijkstra and DQN study, Cloudflare hosting, Train live, unseen-floor study, final-exam demo plan, and the report, papers, slides, demo prep and diaries | Yes, `feature/live-training` only; not merged, waiting for the guide | Everything in this row. The website returns to checkpoint 3 |
| `checkpoint-3-website-phase-1` | 2026-11-01 | FloorCheck website: home page, plain wording, new look, new tabs, change log | Yes, `multi-robot` only | The new website. The old dashboard returns |
| `checkpoint-2-traffic-and-battery` | 2026-11-01 | Live floor traffic fixes, large-floor battery rules, corrected one-way and priority figures | Yes, `multi-robot` only | The traffic fixes and battery rules, and **brings back the withdrawn 5.8x claim** |
| `checkpoint-1-guide-sheet` | 2026-10-30 | State of the project after the final demo, with the guide's interaction sheet | Yes | Starting point for this log |

## Rules for every push

1. A new feature gets its own branch, `feature/<name>`, started from the latest
   checkpoint. It joins `multi-robot` and `main` only once the guide approves.
2. Each approved feature gets a row above and a `checkpoint-<number>-<name>` tag,
   pushed with the commit.
3. History is never rewritten: no force push, and existing tags are never moved.
4. Going back adds a new commit that undoes the work, so the old work stays
   recoverable and the record stays honest. The undo gets its own row here.

## Going back

**The guide rejects a feature that is still on its branch:** do nothing. It never
reached `main`, so the project and the live site are untouched.

**The guide rejects something already merged:** go back to the checkpoint before
it. This also removes everything added after that checkpoint, so check the table
first. To go back to `checkpoint-2-traffic-and-battery`, for example:

```bash
git revert --no-commit checkpoint-2-traffic-and-battery..HEAD
```

```bash
git restore --source=HEAD --staged --worktree docs/CHANGELOG.md
```

```bash
git commit -m "Go back to checkpoint-2-traffic-and-battery"
```

The middle command keeps this log, which would otherwise be undone too. Then add
a row for the undo.

**Removing one old feature while keeping newer ones** is only clean when they
touch different files. Otherwise the conflicts have to be resolved by hand, which
is why features stay on their own branches until they are approved.

To look at an old state without changing anything, use the command below, and
`git switch multi-robot` to come back.

```bash
git switch --detach checkpoint-2-traffic-and-battery
```
