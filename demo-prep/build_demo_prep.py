"""Build the final-demo preparation PDFs (one for the team, one per member).

Every number below is taken from the repository's data/ folder or from
docs/final-exam-demo.md and docs/rl-formulation.md. Run:
    python build_demo_prep.py
It writes HTML next to this file and prints each one to PDF with Chrome.
"""
import html
import pathlib
import subprocess

HERE = pathlib.Path(__file__).parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TITLE = "AI-Based Warehouse Automation System Using Reinforcement Learning"

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: Cambria, Georgia, serif; font-size: 10.5pt; color: #000; line-height: 1.38; }
h1 { font-size: 17pt; margin: 0 0 2pt 0; }
.sub { font-size: 10pt; margin: 0 0 10pt 0; border-bottom: 2px solid #000; padding-bottom: 6pt; }
h2 { font-size: 12.5pt; margin: 14pt 0 5pt 0; border-bottom: 1px solid #000; padding-bottom: 2pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 9pt 0 3pt 0; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 8pt 0; break-inside: auto; }
tr { break-inside: avoid; }
th, td { border: 1px solid #000; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #d9d9d9; }
code, .mono { font-family: Consolas, 'Courier New', monospace; font-size: 9.2pt; }
pre { font-family: Consolas, 'Courier New', monospace; font-size: 9pt; border: 1px solid #000;
      padding: 5pt 7pt; white-space: pre-wrap; margin: 4pt 0 8pt 0; break-inside: avoid; }
ul, ol { margin: 3pt 0 7pt 0; padding-left: 18pt; }
li { margin: 1.5pt 0; }
.box { border: 2px solid #000; padding: 6pt 9pt; margin: 6pt 0 10pt 0; break-inside: avoid; }
.check li { list-style: none; margin-left: -14pt; }
.check li::before { content: "\\2610  "; font-size: 11pt; }
.qa { margin: 0 0 6pt 0; break-inside: avoid; }
.q { font-weight: bold; }
.small { font-size: 9pt; }
"""

esc = html.escape


def table(headers, rows):
    h = "".join(f"<th>{esc(x)}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{h}</tr>{b}</table>"


def qa(items):
    return "".join(f'<div class="qa"><div class="q">Q. {esc(q)}</div><div>{a}</div></div>' for q, a in items)


def checklist(items):
    return '<ul class="check">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


# ----------------------------------------------------------------- shared parts

TEAM = [
    ("Goutam A Iti", "2BA23CS035", "Slides 1-4, demo steps 1-2", "Simulation, environment and PPO"),
    ("Prerana C Patil", "2BA23CS073", "Slides 5-7, demo steps 3-5", "Backend, analytics and data"),
    ("Srushti Bingikoppad", "2BA23CS109", "Slides 8-11, demo steps 6-7", "Website and documentation"),
]

OPEN_ITEMS = checklist([
    "<b>Slide 1:</b> the guide's designation (Associate Professor) is missing. The report already has it.",
    "<b>Unseen-floor result</b> is in neither the slides nor the report. Decide: add the optional slide, or keep it as a spoken answer.",
    "<b>Guide's approval</b> for the three local commits (71aa3e4, 628d32c, 8fe4ae1) and for feature/marl. Until then, demo from the laptop, not the website.",
    "<b>IJARCCE paper:</b> replace the \"[Designation]\" placeholder.",
    "<b>Print</b> the report in black and white. Check one chart page (battery or ablation) before printing all copies.",
])

NIGHT_BEFORE = """
<p>From the repository root, on the laptop you will present from, charger plugged in:</p>
<pre>git status                  # clean, apart from graphify-out/
python -m pytest            # 414 passed  (do not add -q)
.\\start_demo.ps1 -Verify    # 8/8 live-floor scenarios, 540/540 episodes</pre>
<p>Stop what <code>start_demo.ps1</code> started with the <code>Stop-Process</code> line it prints, then do one full rehearsal: slides and live demo, with a timer.</p>
<div class="box"><b>Never run</b> <code>python -m rl_agent.evaluate</code> or <code>python -m baselines.evaluate_baselines</code>.
They silently overwrite the saved 30-episode results in <code>data/results/</code>. If it happens: <code>git checkout -- data/results/ data/episodes/</code>.</div>
"""

ON_THE_DAY = """
<p>Close every other copy of the project, and anything using ports 8000 or 5173. From the repository root:</p>
<p><b>Window 1</b>, the backend with live training:</p>
<pre>cmd /c "set WAREHOUSE_LIVE_TRAINING=1&amp;&amp; python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"</pre>
<p><b>Window 2</b>, the website:</p>
<pre>npm run dev --prefix frontend</pre>
<p>Open <code>http://localhost:5173</code>, at 100% zoom, then press F11 for full screen. <b>Train live</b> must be in the top menu.
Do <b>not</b> use <code>start_demo.ps1</code> on the day: it starts a second backend without live training.</p>
<p>The public site (floorcheck.ai-warehouse-automation-rl-major-project.workers.dev) does <b>not</b> have Train live, and its backend link is
down. Use it only as a backup for the static pages.</p>
"""

DEMO_STEPS = [
    ("1", "Goutam", "<b>Train live</b> -> floor <i>default</i>, steps <i>300000</i> -> <b>Start training</b>. Leave it running.",
     "Eight robots learning from scratch, on this laptop, now. The bold line is the current attempt; the reward curve climbs.",
     "If Train live is missing, skip it and show the learning curve on The research -> Findings."),
    ("2", "Goutam", "<b>The research -> Findings</b> -> <i>2. Standard warehouse</i> -> <b>Trained AI</b> -> Play, then <b>Route planner</b> -> Play.",
     "Same delivery, same 31 steps. A* searched the whole map; PPO was never given a route.",
     "Recordings are files; works without the backend."),
    ("3", "Prerana", "Same page -> <i>4. Moving traffic</i> -> Trained AI, then Route planner.",
     "PPO squeezes past and bumps; A* waits. 28.93 vs 30.50 steps, 0.47 vs 0 bumps.",
     "Same as step 2."),
    ("4", "Prerana", "<b>The research -> How it was built</b> -> <i>Reward function, on a real episode</i> -> <b>5. Tight battery, first attempt</b> -> drag the slider to the end; then <b>after the fix</b>.",
     "Step 30: battery flat, total still +21.60. Dying paid. Penalty raised to 60: now it charges and delivers.",
     "Static data; always works."),
    ("5", "Prerana", "Back to <b>Train live</b>: the run has finished.",
     "Ninety seconds ago these robots wandered. Now they drive straight to the goal.",
     "If still running, say how far it has got and move on."),
    ("6", "Srushti", "<b>Watch it run</b> -> <b>Run the example</b>.",
     "Ten robots, the large floor, a tight battery, 20 orders. Route planner and rules, not RL. This is the practical use.",
     "Needs the backend. If it fails, show the recorded floor on Home."),
    ("7", "Srushti", "<b>Home</b> -> scroll to <i>Same warehouse. One change to the battery.</i>",
     "Plan A looks fine on paper and fails in every test run. That is what the simulator is for.",
     "Static data; always works."),
]


def demo_table(only=None):
    rows = [(n, w, c, f"\u201c{esc(s)}\u201d", esc(f)) for n, w, c, s, f in DEMO_STEPS if only is None or w == only]
    return table(["#", "Who", "Click", "Say", "If it goes wrong"], rows)


NUMBERS = table(["Finding", "Number", "Source"], [
    ("Fixed floors: PPO = A*", "19.60 / 27.87 / 44.37 steps on 15×11 / 21×15 / 31×21; 30/30 each", "<code>data/results/</code>"),
    ("Moving traffic (8 obstacles)", "PPO 28.93 steps, 0.47 bumps; A* 30.50 steps, 0 bumps; reward 49.67 vs 50.02", "<code>data/results/</code>"),
    ("Battery trap", "First reward: 0/30, dying averaged +33. After the fix: 27/30; 82/90 over 3 seeds with the best checkpoint. A* 30/30", "<code>data/results/</code>, <code>data/stability/</code>"),
    ("Ablation", "Without progress shaping 45/90 instead of 90/90; without the collision penalty, collisions about 2.3× higher", "<code>data/ablation/</code>"),
    ("DQN check", "30/30 on 3 seeds", "<code>data/dqn/</code>"),
    ("Unseen floors", "Trained on 21×15: 179/180 on the two unseen floors; trained on 15×11: 86/180", "<code>data/unseen_floor/</code>"),
    ("FloorCheck", "Plan A (67 moves a charge): 0/90 runs finish, 1,021 of 1,050 robots ran flat. Plan B (175 moves): 90/90, none flat", "<code>data/fleet/reliability.json</code>"),
    ("Tests", "414 passed; 540/540 published episodes replay; 8/8 live-floor scenarios; 27/27 demo test cases", "pytest, <code>scripts/verify_*.py</code>"),
    ("What the robot sees", "37 numbers: position, target and offset, distance around the shelves, battery, carrying flag, nearest charger, 5×5 patch", "<code>docs/rl-formulation.md</code>"),
])

NEVER_SAY = """<ul>
<li>\u201cRL beats A*.\u201d It does not, and the project never claims it.</li>
<li>\u201cRL is faster.\u201d A* was quicker per move in a quick check; both decide in well under a millisecond.</li>
<li>\u201cThe team-trained robots beat the rule.\u201d Say only: <i>PPO learned what a short written rule already does, and the rule is simpler.</i></li>
<li>\u201cThe fleet page is RL.\u201d By default it is A* with classical dispatch and charging rules.</li>
<li>\u201cIt sees only a 5×5 patch.\u201d It also gets the distance to the target around the shelves (but never a route).</li>
</ul>"""

COMMON_QA = [
    ("Where is the RL in FloorCheck?",
     "The RL is the navigation research (answers 1-3). FloorCheck is the same simulator used as a planning tool; its fleet runs A* by default."),
    ("Why use RL if A* is optimal?",
     "On a fixed, fully known map you would not. The question was whether a robot never given a route can learn to drive as well, and where it breaks. It matches A* on fixed floors; where it fails (battery, bumps) is a finding, not hidden."),
    ("Doesn't the distance in the observation give the map away?",
     "Partly, and we say so. It is one number per step, the distance to the target around the shelves, from the floor plan. It says how far, not which way round, and moving obstacles are not in it. Without the progress reward built on it, only 45 of 90 runs succeed."),
    ("Didn't it just memorise the map?",
     "Not when trained on the 21×15 floor: on the two floors it never saw it delivered 179 of 180 episodes over three seeds, and seed 0 matched A* (44.37 steps) on 31×21. Trained on the small 15×11 floor it did not carry over (86 of 180), so the training floor needs enough variety."),
    ("What is PPO?",
     "An actor-critic method. The actor picks moves, the critic estimates how good a state is, and the advantage says how much better an action was than expected. Updates are clipped (0.2) so the policy changes only a little each time, which keeps training stable."),
    ("What is reward shaping?",
     "Extra reward for getting closer to the target, from a potential function (Ng, Harada and Russell, 1999), so the robot gets feedback before it reaches the goal. Without it only 45 of 90 runs succeed."),
    ("Why did the battery fail first?",
     "Running flat cost only 10, less than the pickup and progress reward banked first, so dying scored +33 on average. The policy was right for that reward; the reward was wrong. Penalty 60 plus a battery-reserve term fixed it."),
    ("Is it one lucky run?",
     "No. Three training seeds per policy, 30 paired test episodes each (seeds 1000-1029), 95% confidence intervals."),
    ("Why PPO and not DQN?",
     "Stable with a dense reward and five actions, no replay buffer. DQN was tried as a check: 30/30 on three seeds."),
    ("Is the multi-robot part RL?",
     "By default no: A*, nearest-robot dispatch and charging rules. A team-trained policy (IPPO/MAPPO) can drive instead. At 8 robots it finished more runs than the rule (40 vs 34 of 40), but at 5 robots the rule also finished 40 of 40, and the test fixed before training required a win at both sizes. So the only claim: PPO learned what a short rule already does, and the rule is simpler."),
    ("Is RL faster?",
     "No. Both decide a move in well under a millisecond, and A* was quicker in a quick check. Speed is not the point."),
    ("What is not done?",
     "Real robots, real warehouse data, learned order assignment and charging, battery PPO at 90/90, an obstacle-density sweep."),
]


def page(title, subtitle, body):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><h1>{esc(title)}</h1><div class="sub">{esc(subtitle)}</div>{body}</body></html>"""


def shared_tail():
    return f"""
<h2>Numbers to know by heart</h2>{NUMBERS}
<h2>Never say</h2>{NEVER_SAY}
<h2>Questions any member may be asked</h2>
<p class="small">Examiners ask RL questions to everyone, not only the module owner. Practise answering these aloud in under 30 seconds each.</p>
{qa(COMMON_QA)}
"""


# ----------------------------------------------------------------- team checklist

def team_pdf():
    body = f"""
<h2>Who does what</h2>
{table(["Member", "USN", "Presents", "Module"], [(esc(a), b, c, d) for a, b, c, d in TEAM])}
<p>Total time: about 7 minutes of slides, then about 6 minutes of live demo, then questions.
Order of the story: <b>the warehouse problem first, RL second</b>. One question, three answers, then the practical use.</p>

<h2>1. Already checked (18 December 2026)</h2>
<ul>
<li>Repository on branch <code>feature/live-training</code>, clean apart from <code>graphify-out/</code>.</li>
<li><code>python -m pytest</code>: 414 passed.</li>
<li>Report: 107 pages, black-and-white figures, header and footer as in the sample report.</li>
<li>Exam slides: <code>presentation/Final_Exam_Presentation.pptx</code> (11 slides) and its PDF.</li>
</ul>

<h2>2. Still open: finish before the demo</h2>{OPEN_ITEMS}

<h2>3. The night before</h2>{NIGHT_BEFORE}

<h2>4. On the day: start the app</h2>{ON_THE_DAY}

<h2>5. Slides</h2>
{table(["Slides", "Presenter", "Message"], [
    ("1. Title", "All", "Team, guide, the one question."),
    ("2-4. Problem, question, how the robot learns", "Goutam", "Robots must deliver through busy aisles on a battery. Can a robot never given a route learn it? Sees 37 numbers, 5 moves, a score."),
    ("5-7. Architecture, answers 1-2, battery trap", "Prerana", "Same rules for every driver. Ties A* on fixed floors; quicker but bumps in traffic. A badly set score taught it to run flat."),
    ("8-11. Reliability, FloorCheck, conclusion, status", "Srushti", "3 seeds, ablation, DQN, 414 tests. Test a robot plan before buying robots. Limits said plainly."),
])}

<h2>6. Live demo</h2>{demo_table()}
<p>If the examiners ask to see testing: open a terminal, type <code>python -m pytest</code>, and show <b>414 passed</b>.</p>

<h2>7. Bring</h2>
{checklist([
    "Laptop, charger and HDMI/VGA adapter.",
    "Printed, bound report copies.",
    "USB stick with the slides (.pptx and .pdf), the report PDF, and a copy of the repository.",
    "This sheet and each member's own sheet.",
])}
{shared_tail()}
"""
    return page("Final demo: team checklist", f"{TITLE}  ·  everything to go through before the final demo", body)


# ----------------------------------------------------------------- per member

GOUTAM = dict(
    file="2_Goutam_Demo_Prep",
    name="Goutam A Iti (2BA23CS035)",
    slides=table(["Slide", "Say this"], [
        ("1. Title", "Introduce the team and the guide, Prof. Jyoti M. Hurakadli, Associate Professor. Then start with the problem, not with RL."),
        ("2. Problem", "Robots must pick up a parcel and bring it to a packing station through narrow aisles, past moving traffic, before the battery runs out. Today a planner like A* is used, and it needs the whole map."),
        ("3. The question", "Read it once, slowly: <i>can a robot that is never given a route learn the same job by trial and error, and where does it fail?</i> Stress \u201cnever given a route\u201d. Then the four objectives: build, learn, compare, show. Software only."),
        ("4. How it learns", "It <b>sees</b> 37 numbers, <b>does</b> one of five moves, and <b>is scored</b>: + for getting closer, +5 pickup, +20 delivery, minus per step, bump and flat battery. PPO changes its choices after each batch of attempts to raise the score. After 8,000 steps it doubles back; after 300,000 it drives straight. Then hand over to Prerana."),
    ]),
    demo="Goutam",
    module_title="Your module: simulation, environment and PPO",
    module_facts=table(["Item", "Value"], [
        ("Floors", "simple_static 15×11, default 21×15, complex_static 31×21; dynamic_obstacles adds 8 moving obstacles (random walk, move probability 0.6)"),
        ("Observation", "37 values: robot row/col, target row/col, target offset, shortest-path distance to target, battery, carrying flag, offset and distance to nearest charger, 5×5 patch (0 free, 0.5 moving obstacle, 1 wall/shelf)"),
        ("Actions", "0 up, 1 down, 2 left, 3 right, 4 wait. Pickup, delivery and charging happen automatically on the right cell"),
        ("Reward weights", "step 0.05, progress 1.0, pickup 5, delivery 20, collision 1.0, wait 0.1, energy 0.02, battery flat 10 (60 in battery_tuned), timeout 5"),
        ("Episode ends", "All tasks delivered (success), battery empty (failure), or 400 steps (timeout)"),
        ("PPO settings", "Stable-Baselines3; 8 parallel environments × 512 steps; batch 1024; 10 epochs; learning rate 3e-4; gamma 0.99; GAE lambda 0.95; clip 0.2; entropy 0.01; network 128×128"),
        ("Training", "500,000 steps by default; battery policy 2 million; live demo 300,000 (about 1.5 minutes plugged in)"),
        ("Battery (default)", "Capacity 100, 0.5 per move, so about 200 moves on a full charge; charges 8 per step on a charger"),
    ]),
    module_qa=[
        ("Is this an MDP or a POMDP?",
         "Partially observable. The robot sees 37 numbers, not the whole map; moving obstacles outside its 5×5 patch are invisible to it. A* sees everything, so the comparison favours A*."),
        ("Why is pickup automatic and not an action?",
         "An extra action would grow the action space by 60% without changing the navigation problem we study, and adds a dull failure: standing on the cell but never pressing the button."),
        ("Why keep a 'wait' action?",
         "It is the right move when traffic blocks the only aisle, and it is how the robot charges."),
        ("What is the advantage in PPO, and what is GAE?",
         "Advantage = how much better an action did than the critic expected. GAE (lambda 0.95) blends short and long look-ahead estimates of it to cut noise."),
        ("What does the clip do?",
         "It limits how much the probability of an action can change in one update (ratio kept within 0.8 to 1.2), so one lucky batch cannot wreck the policy."),
        ("Why shaping gamma 1.0 when PPO uses 0.99?",
         "With 0.99 a robot standing still 20 cells away earns 20 × 0.01 = +0.2 per step, more than the 0.05 step penalty, so it would loiter. With 1.0 standing still earns exactly 0. The cost: shaping is exactly policy-invariant only for the undiscounted return. We state this in the report as a known limit."),
        ("Can the robot farm the progress reward by going back and forth?",
         "No. Shaping telescopes: a step towards and a step back sum to 0, and each step costs 0.05. There are regression tests for this."),
        ("What is the battery-reserve term?",
         "A second potential: how much charge the robot is short of what it needs to reach a charger. It is 0 while a charger is in reach, so it only charges the mistake at the moment it is made, not 40 steps later. It cannot be farmed, because a round trip pays 0."),
        ("Why 128×128?",
         "A small task: 37 inputs, 5 outputs. Two hidden layers of 128 (larger than the library default of 64×64) trained reliably on every floor. It was chosen, not tuned by a search, and we say so."),
        ("What happens in Train live?",
         "The backend trains a fresh PPO policy on 8 environments in the background and streams the reward curve and robot positions to the page. It writes only to data/live/, which is not in git, so the published models and results are never touched."),
    ],
)

PRERANA = dict(
    file="3_Prerana_Demo_Prep",
    name="Prerana C Patil (2BA23CS073)",
    slides=table(["Slide", "Say this"], [
        ("5. Architecture", "Walk left to right: scenario file -> simulator -> environment -> driver (PPO, A*, BFS) -> analytics -> website. Key sentence: <i>the simulator only reports what happened; only the environment turns it into a score</i>, so every driver runs on identical rules and identical runs. A* gets the whole map, PPO its 37 numbers: the test favours A*."),
        ("6. Answers 1 and 2", "Fixed floors: an exact tie, 30 of 30; A* is provably shortest there, so matching it is the ceiling. Moving traffic: PPO 28.93 vs 30.50 steps, but 0.47 bumps a run vs 0. The score prices that trade-off, so totals are tied (49.67 vs 50.02). Never say PPO beats A*."),
        ("7. Battery trap", "The slide examiners remember. At step 30 the battery is flat one cell from the station and the score is still +21.60. Running flat cost 10, less than the points already banked, so it learned to die. We fixed the score, not the robot: penalty 60, a reserve term, 2 million steps. 0/30 -> 27/30; best checkpoint 82/90 over 3 seeds. A* still 30/30. Hand over to Srushti."),
    ]),
    demo="Prerana",
    module_title="Your module: backend, analytics and data",
    module_facts=table(["Item", "Value"], [
        ("Pipeline", "configs/*.yaml -> simulation/ (engine, robots, tasks, obstacles, battery) -> environment/warehouse_env.py (observation and reward) -> rl_agent/ or baselines/ -> analytics/ (runner, metrics, reports) -> backend/ (FastAPI) -> frontend/ (React + Vite)"),
        ("Fair test", "Every driver runs the same 30 episodes, seeds 1000-1029, paired; PPO deterministic; mean ± 95% confidence interval"),
        ("Metrics", "Success rate, steps, path length, path efficiency, collisions, energy %, charging events, total reward, termination reason"),
        ("Battery scenario", "battery_constrained: 1.5 per move. battery_tuned: same floor, penalty 60, reserve term on, 2 million training steps"),
        ("Battery result", "PPO 27/30, 87.89 steps, 15.43 charging events; A* 30/30, 70.50 steps, 9.17 charging events (data/results/battery_tuned_ppo_vs_baselines.md)"),
        ("Seeds", "Battery fix on 3 seeds: 27, 26, 19 of 30 (72/90; 6/90 under the old reward). Best checkpoint chosen on validation episodes, never test ones: 82/90"),
        ("API (single robot)", "/api/health, /api/scenarios, /api/episodes, /api/results, /api/run"),
        ("API (live training, fleet)", "/floors, /start, /stop, /status, /curve, /frame; fleet /start, /task, /state, /stream"),
        ("Data folders", "results, episodes, training, seeds, stability, ablation, dqn, dijkstra, fleet, marl, unseen_floor"),
    ]),
    module_qa=[
        ("Why separate the simulator from the reward?",
         "So no driver can get a different rulebook. The simulator only reports facts (moved, bumped, picked up); the environment alone turns facts into a score. A* and PPO face identical dynamics."),
        ("What is a 95% confidence interval here?",
         "The range in which the true mean would lie 95% of the time if we repeated the 30-run test. Narrow intervals mean the comparison is stable."),
        ("Why paired seeds?",
         "Each seed fixes the start, target and traffic. Running every driver on the same seeds means a difference comes from the driver, not from luck in the layout."),
        ("Why does PPO bump and A* not?",
         "A* replans each step around every moving obstacle it can see on the whole map. PPO only sees a 5×5 patch and learned that squeezing past is worth the small bump penalty (1.0). The reward prices it, so totals tie."),
        ("Why does battery PPO need more steps than A*?",
         "It charges more often than needed (15.4 vs 9.2 charging events) to stay safe, so it takes 87.89 steps against 70.50."),
        ("How did you choose the best checkpoint fairly?",
         "On separate random validation episodes, never on test seeds 1000-1029. That raised 72/90 to 82/90."),
        ("What happens if someone reruns the evaluation?",
         "The evaluate commands overwrite data/results/. Results are in git, so they can be restored with git checkout. For a full regeneration use scripts/run_experiments.py at 30 episodes."),
        ("How does the website get the results?",
         "Recorded episodes and result JSON files are read by the FastAPI backend and also bundled with the website, so the research pages work even without the backend."),
        ("Why FastAPI?",
         "Python like the rest of the project, so the backend can import the simulator directly; it is fast and gives automatic API documentation."),
    ],
)

SRUSHTI = dict(
    file="4_Srushti_Demo_Prep",
    name="Srushti Bingikoppad (2BA23CS109)",
    slides=table(["Slide", "Say this"], [
        ("8. Not one lucky run", "Four reasons to trust the results: 3 training seeds; an ablation (45 of 90 without progress shaping vs 90 of 90 with it); a second method, DQN, 30 of 30 on 3 seeds; 414 tests and all 540 published runs replay exactly. If asked, type <code>python -m pytest</code>."),
        ("9. Practical use", "The same simulator can test a robot plan before buying robots. Plan A, 67 moves a charge, looks fine on paper: 0 of 90 runs finish, 1,021 of 1,050 robots ran flat. Plan B, 175 moves: 90 of 90. Say clearly: this fleet is driven by A* and rules, not RL, and has not been compared with a real warehouse."),
        ("10. Conclusion and limits", "Read the four findings. Then the limits, without apology: RL does not beat A*; software only; battery 82 of 90; rules still assign orders and charging; for the team-trained robots, only that PPO learned what a short rule already does."),
        ("11. Status", "Built, tested, documented, all in git. Future scope: obstacle-density sweep, learned order assignment and charging, battery 90 of 90, real robots. Then: \u201cNow the live demo\u201d, and Goutam starts Train live."),
    ]),
    demo="Srushti",
    module_title="Your module: website, documentation and testing",
    module_facts=table(["Item", "Value"], [
        ("Website", "React + Vite frontend, FastAPI backend. Pages: Home, Watch it run, Test a plan, The research (Findings, How it was built), Train live (only with live training on)"),
        ("Public copy", "Cloudflare: floorcheck.ai-warehouse-automation-rl-major-project.workers.dev. Static pages work; the backend link is down; no Train live"),
        ("Tests", "414 automated tests (pytest). verify_single_robot.py: 540/540 episodes replay. verify_live_floor.py: 8/8 scenarios, 112/112 products delivered. 27/27 demo test cases"),
        ("Stress test", "stress_live_floor.py: 3-8 robots, bursts and idle gaps, 4 seeds, 60 runs per floor; found 5 real bugs, all fixed with regression tests"),
        ("Dispatch", "Nearest free robot by path distance, not straight line. Urgent orders go before normal ones; a robot carrying a parcel is never reassigned"),
        ("FloorCheck", "Plan A 67 moves a charge: 0/90 runs finish, 1,021 of 1,050 robots ran flat. Plan B 175 moves: 90/90, none flat"),
        ("Documents", "Report (107 pages), IJARCCE paper draft, docs/architecture.md, rl-formulation.md, experiments.md, test-cases.md, final-exam-demo.md"),
    ]),
    module_qa=[
        ("How do you know the results are reproducible?",
         "verify_single_robot.py replays all 540 published episodes with today's code and checks every step matches: 540/540, 0 problems."),
        ("What do your 414 tests cover?",
         "The simulator rules, the reward (including the loitering and farming traps), the planners, the fleet dispatch, the API and the data files. Bugs found by the stress tests each got a regression test."),
        ("What is an ablation study?",
         "Retrain with one reward term switched off, 3 seeds each, and compare. Without progress shaping only 45 of 90 succeed; without the collision penalty collisions go up about 2.3 times; energy, step and wait terms made no measurable difference in traffic."),
        ("Why should a company trust FloorCheck?",
         "It should not yet, and we say so: it is software only and has not been compared with a real warehouse. What it shows is that a plan that looks fine on paper can fail in simulation, cheaply, before buying robots."),
        ("Is the Watch it run floor RL?",
         "No. Ten robots on the 46×30 floor, driven by A*, nearest-robot dispatch and charging rules."),
        ("Do one-way lanes help?",
         "Not on this floor. With 12 robots they gave more refusals (27.4 vs 24.0) and about 6% fewer deliveries (54.6 vs 58.0) because of detours. Earlier, larger claims were withdrawn."),
        ("How do urgent orders work?",
         "Two levels. Every waiting urgent order is dispatched before any normal one; within a level, first come first served. Measured: 5 late products took 57.7 ticks marked urgent vs 194.0 marked normal, and the rest waited about 29% longer."),
        ("Is the website deployed?",
         "Yes, on Cloudflare, for the static pages. Live training stays on the laptop on purpose: on a public site anyone could start training runs on our machine."),
        ("What is future scope?",
         "An obstacle-density sweep to find when A* struggles, learned order assignment and charging, the battery policy to 90 of 90, and real robots with ROS and sensors."),
    ],
)


def member_pdf(m):
    body = f"""
<div class="box"><b>Your part:</b> {esc([t for t in TEAM if t[0] in m['name']][0][2])}.
<b>Module:</b> {esc([t for t in TEAM if t[0] in m['name']][0][3])}.
Read this sheet twice, then rehearse your part aloud with a timer. Also read the team checklist.</div>

<h2>Before the demo: your checklist</h2>
{checklist([
    "Rehearse your slides aloud, under the time (about 2-3 minutes in total).",
    "Rehearse your live-demo steps on the laptop, including what to do if each one fails.",
    "Learn the numbers table below by heart; say each with its source folder.",
    "Answer every question on this sheet aloud, under 30 seconds each, without reading.",
    "Know the \u201cnever say\u201d list.",
    "Attend the full rehearsal the night before.",
])}

<h2>Your slides</h2>{m['slides']}

<h2>Your live-demo steps</h2>{demo_table(m['demo'])}

<h2>{esc(m['module_title'])}</h2>
<p class="small">Examiners ask the module owner the deeper questions. These facts come from the code and the result files.</p>
{m['module_facts']}
<h3>Questions on your module</h3>{qa(m['module_qa'])}
{shared_tail()}
"""
    return page("Final demo preparation: " + m["name"], f"{TITLE}  ·  what to go through before the final demo", body)


def to_pdf(name, html_text):
    h = HERE / f"{name}.html"
    p = HERE / f"{name}.pdf"
    h.write_text(html_text, encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={p}", h.as_uri()], check=True, capture_output=True)
    print("wrote", p)


if __name__ == "__main__":
    to_pdf("1_Team_Demo_Checklist", team_pdf())
    for m in (GOUTAM, PRERANA, SRUSHTI):
        to_pdf(m["file"], member_pdf(m))
