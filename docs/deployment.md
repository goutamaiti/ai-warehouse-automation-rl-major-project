# Deployment

The dashboard and the Python side deploy separately, because they have very
different needs: the dashboard is a static site, while training needs a real
machine with a CPU and no request timeout.

## What runs where

| Part | Where | Why |
|---|---|---|
| Dashboard (`frontend/`) | Cloudflare Pages or Vercel (static) | Plain Vite build, no server needed |
| Recorded episodes and results | Bundled into the site at build time | The demo works with no backend at all |
| FastAPI backend (`backend/`) | Optional, any host that runs Python | Only needed for *live* runs from the browser |
| PPO training (`rl_agent/train.py`) | Local machine | Minutes of CPU per run; never triggered over HTTP |

## Vercel

The repository root contains `vercel.json`:

```json
{
  "installCommand": "npm install --prefix frontend",
  "buildCommand": "npm run build --prefix frontend",
  "outputDirectory": "frontend/dist"
}
```

Import the repository in Vercel and deploy - keep **Root Directory** at the
repository root so the build can read `data/` (the `prebuild` step copies the
episode replays and result files into `frontend/public/data`). No environment
variable is required.

If you set the Root Directory to `frontend` instead, the build cannot see
`data/` and the dashboard will come up empty.

### Optional: connect a live backend

Deploy `backend/` somewhere that runs Python (Render, Railway, Fly.io, a VM)
and then, in Vercel's project settings, add:

```text
VITE_API_BASE = https://your-backend-host
```

Redeploy. The dashboard will detect the backend, show "Backend connected" and
enable the "Run it yourself" form under The research plus the full Test a plan
tab: PPO, moving obstacles, and running a hand-drawn warehouse through the
real Python simulation (`POST /api/run` accepts an optional `layout` grid that
overrides the named scenario's own map). Without a backend, the Editor still
works for A*, BFS and Random through an in-browser sandbox - see
`frontend/src/lib/offlineSimulation.js` - but PPO and moving obstacles are
disabled there. On the backend set:

```text
ALLOWED_ORIGINS = https://your-dashboard.vercel.app
```

so CORS accepts the dashboard's origin.

The backend is *not* deployed as a Vercel serverless function on purpose: a
live episode plus a PPO forward pass per step does not fit the model of a short
serverless invocation, and the trained policy would have to be loaded on every
cold start.

## Cloudflare, with the live backend from this laptop

The public site is served by Cloudflare as static assets (`wrangler.jsonc`,
only `frontend/dist` is uploaded) at
https://floorcheck.ai-warehouse-automation-rl-major-project.workers.dev. The live backend (Live floor, PPO runs,
the team-trained robots) is opened from this laptop through a Cloudflare quick
tunnel, so it works only while the laptop runs it.

```powershell
npx wrangler login                                             # once
.\scripts\publish_cloudflare.ps1              # site + live backend, until Ctrl+C
.\scripts\publish_cloudflare.ps1 -StaticOnly  # site only
```

How it fits together:

* The site is built with `--mode cloudflare`, whose `frontend/.env.cloudflare`
  clears `VITE_API_BASE`, so a developer's `.env.local` address never reaches
  the public build.
* A quick tunnel gets a new `*.trycloudflare.com` address on every start, so the
  address is not built in. The script writes it to `api-config.json` beside the
  page and uploads the site again; the site reads that file before it renders.
* The site uses the tunnel only if `/api/health` answers within 5 seconds.
  When the laptop is off, visitors get the static site (replays, results, Test a
  plan with A* and BFS) and the Live floor says the simulator is switched off.
* The API accepts requests only from the site's own origin (`ALLOWED_ORIGINS`).

Limits: every visitor shares one Live floor, because the backend holds a
single fleet session; and the laptop does the computing for anyone who opens it.

## Running everything locally

```bash
# Python side
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# API on http://127.0.0.1:8000
uvicorn backend.main:app --reload

# Dashboard on http://localhost:5173
npm install --prefix frontend
npm run dev --prefix frontend
```

To let the local dashboard talk to the local API, create
`frontend/.env.local`:

```text
VITE_API_BASE=http://127.0.0.1:8000
```

## Regenerating the bundled data

The dashboard only ever shows files from `data/`. To refresh them:

```bash
python scripts/run_experiments.py          # full: trains 3 policies, then evaluates
python scripts/run_experiments.py --skip-training   # evaluate with existing models
```

Then rebuild the frontend (the `prebuild` hook re-copies the data).

## Live training (local only)

The **Train live** page starts real PPO training from the dashboard and shows it
while it runs. It is off by default and is meant for the project computer only.

```bash
# PowerShell (one command, so the flag does not stay set in the window):
# cmd /c "set WAREHOUSE_LIVE_TRAINING=1&& python -m uvicorn backend.main:app --port 8000"
WAREHOUSE_LIVE_TRAINING=1 python -m uvicorn backend.main:app --port 8000
npm run dev --prefix frontend
```

Then open `http://localhost:5173/#/train`. The nav item appears only when this
backend has live training switched on.

- **Same settings as the paper.** Each floor uses the paper's PPO settings and
  step budget. Changing the step count shows "differs from the paper's run".
- **No `--reload`.** A backend restart ends the run, so start the server without
  auto-reload. A run is lost on restart. Runs over 600,000 steps are marked as long; on this computer
  training runs at roughly 2,000–4,000 steps a second, so 2,000,000 steps takes about 10–20 minutes,
  and the status line shows the time left at the current speed.
- **What you see.** The 8 robots PPO is training, refreshed about ten times a
  second from the training loop. Each draws its current path in bold and its last
  five attempts in fainter lines. Training runs far faster than the screen, so each
  picture is the latest moment, not every move. Beside them, the reward of every
  finished training episode.
- **Nothing committed changes.** A run writes only to `data/live/<run-id>/`
  (git-ignored): the final model, Monitor logs and `history.json` (status and reward curve).
- **Not from the internet.** Every live route refuses any request that came through
  a proxy or tunnel (a `cf-connecting-ip`, `x-forwarded-for` or `forwarded`
  header), and `scripts/publish_cloudflare.ps1` does not switch the flag on.
