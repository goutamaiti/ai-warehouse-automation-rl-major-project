# Deployment

The site is static files. The simulator is a Python process that the site finds if
it is running, and training only ever happens offline.

## On one computer

See [Run it](../README.md#run-it). The dev server passes `/api` on to
`http://127.0.0.1:8000`; set `SIMULATOR_URL` before starting it to use another
address.

## Cloudflare

`wrangler.jsonc` publishes `frontend/dist` to
https://floorcheck.ai-warehouse-automation-rl-major-project.workers.dev. The Worker
keeps its original name because the name is the address.

```powershell
npx wrangler login                            # once
.\scripts\publish_cloudflare.ps1 -StaticOnly  # the site, playing the recorded run
.\scripts\publish_cloudflare.ps1              # the site and this computer's simulator
```

The second form opens a Cloudflare quick tunnel to the simulator and writes its
address to `api-config.json` beside the page, because a quick tunnel gets a new
address each time. It lasts until the window closes; after that visitors get the
recorded run again.

* The simulator answers browsers only from the addresses in `ALLOWED_ORIGINS`.
* Every visitor shares one floor, because the backend runs a single one.
* Live runs use server-sent events, which Cloudflare's documentation says quick
  tunnels do not support. This has not been tested through a tunnel.

A simulator with a fixed address can be built in instead, by setting
`VITE_API_BASE` when running `npm run build --prefix frontend`.
