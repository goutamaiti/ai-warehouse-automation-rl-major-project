# Final demo checklist

AI-Based Warehouse Automation System Using Reinforcement Learning.
Checked on 2026-12-18. The full run sheet is in the repository at
`docs/final-exam-demo.md`.

## 1. Already checked today

- [x] Repository `L:\Major_Project\ai-warehouse-automation-rl-major-project`, branch `feature/live-training`, clean apart from `graphify-out/`.
- [x] `python -m pytest`: **414 passed**.
- [x] Report: 107 pages, black-and-white figures (`L:\Major_Project\Project_Report\ECE_format\Project_Report.pdf`).
- [x] Exam slides exist: `presentation\Final_Exam_Presentation.pptx`, 11 slides, in the OneDrive/Documents copy of the repository.

## 2. Still open: decide or fix before the demo

- [ ] **Guide's designation on slide 1.** The deck does not say "Associate Professor"; the report now does.
- [ ] **Unseen-floor result.** It is in neither the report nor the deck: 179 of 180 on floors it never saw, and only 86 of 180 when trained on the small floor. Either add it as the optional slide or keep it as a spoken answer.
- [ ] **Guide's approval.** Three local commits are not pushed (`71aa3e4`, `628d32c`, `8fe4ae1`), and `feature/marl` is not merged. Decide whether the live website needs them. If not, demo from the laptop.
- [ ] **Paper.** `IJARCCE_Paper_Warehouse_RL.docx` still has a "[Designation]" placeholder.
- [ ] **Printing.** Print and bind the report in black and white. Check one figure page first, for example the battery or ablation chart.

## 3. The night before

From the repository root:

```powershell
git status
python -m pytest
.\start_demo.ps1 -Verify
```

- `git status` must be clean apart from `graphify-out/`.
- `python -m pytest` must show 414 passed. Do not add `-q`.
- `.\start_demo.ps1 -Verify` must show 8/8 scenarios and 540/540 episodes. Then stop it with the `Stop-Process` line it prints.
- Do one full rehearsal on the laptop you will present from, with the **charger plugged in**.
- **Never run** `rl_agent.evaluate` or `baselines.evaluate_baselines`. They overwrite the saved 30-episode results in `data/results/`.

## 4. On the day: start the app

Close every other copy of the project, and anything on ports 8000 and 5173.

Window 1, the backend with live training:

```powershell
cmd /c "set WAREHOUSE_LIVE_TRAINING=1&& python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
```

Window 2, the website:

```powershell
npm run dev --prefix frontend
```

- Open `http://localhost:5173`, at 100% zoom, then press F11 for full screen.
- **Train live** must appear in the top menu.
- Do **not** use `start_demo.ps1` on the day. It starts a second backend without live training.

## 5. Order of the talk (about 7 min of slides, 6 min of demo)

Lead with the problem, then RL. The judges said earlier demos were hard to follow.

| Slides | Presenter | Message |
|---|---|---|
| 1-4: title, problem, question, how the robot learns | Goutam | Can a robot that is never given a route learn the job, and where does it fail? |
| 5-7: architecture, answers 1-2, battery trap | Prerana | Ties A* on fixed floors. Quicker but bumps in traffic. A wrong reward taught it to die. |
| 8-11: reliability, FloorCheck, conclusion, status | Srushti | 3 seeds, ablation, DQN check, 414 tests. Practical use. Limits said plainly. |

Live demo, in this order:

1. **Train live**: Goutam starts it first and lets it run.
2. **Findings**: standard warehouse, PPO and then A*.
3. **Findings**: moving traffic.
4. **How it was built**: tight battery, before and after the fix.
5. **Train live**: show the finished run.
6. **Watch it run**.
7. **Home**: Plan A and Plan B.

If **Train live** is missing, skip it and show the learning curve on Findings instead. The recorded replays work without the backend.

## 6. Numbers every member must know

| Finding | Number | Source |
|---|---|---|
| Static floors, PPO = A* | 19.60 / 27.87 / 44.37 steps, 30/30 each | `data/results/` |
| Moving traffic | PPO 28.93 steps with 0.47 bumps; A* 30.50 steps with 0 bumps; reward 49.67 vs 50.02 | `data/results/` |
| Battery trap | First reward 0/30 (dying paid +33). After the fix 27/30; 82/90 over 3 seeds. A* 30/30 | `data/results/`, `data/stability/` |
| No progress shaping | 45/90 instead of 90/90 | ablation |
| DQN check | 30/30 on 3 seeds | `data/results/` |
| FloorCheck | Plan A 0/90 runs finish, 1,021 of 1,050 robots go flat; Plan B 90/90 | `data/fleet/reliability.json` |
| Unseen floors | 179/180 (trained on 21×15); 86/180 (trained on 15×11) | `data/unseen_floor/summary.json` |
| What the robot sees | 37 numbers: a 5×5 patch, positions, distance around the shelves, battery, carrying flag, nearest charger | `docs/rl-formulation.md` |

## 7. Never say

- "RL beats A*." It does not, and the project never claims it.
- "RL is faster." A* was quicker per move. Both decide in under 1 ms.
- "The team-trained robots beat the rule." Say only: *PPO learned what a short written rule already does, and the rule is simpler.*
- "The fleet page is RL." It runs A* with classical dispatch by default.
- "It sees only a 5×5 patch." It also gets the distance around the shelves.

## 8. Likely questions

Every member should be able to answer all of these. Short answers are in `docs/final-exam-demo.md`; longer ones are in `docs/demo-script.md`.

- Where is the RL in FloorCheck?
- Why RL if A* is optimal?
- Doesn't the distance give the map away?
- Did it just memorise the map?
- What is PPO?
- What is reward shaping?
- Why did the battery fail?
- Is it one lucky run?
- Why PPO and not DQN?
- Is the multi-robot part RL?
- Is RL faster?
- What is not done?

## 9. Bring

- The charged laptop, its charger, and the HDMI/VGA adapter.
- Printed report copies.
- The deck as both .pptx and .pdf on a USB stick.
- `Final_Exam_Presentation.pdf` as a fallback if PowerPoint fails.
