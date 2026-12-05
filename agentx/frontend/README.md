# AgentX frontend (Next.js + React)

This folder is the dedicated home for the replacement UI. It is separate from
the legacy zero-build demo in `agentx/web/`, which still works at `/ui/`.

## Current project

The Next.js/React project dropped under `agentx/frontend/frontend/` has been
promoted into this folder. The nested folder was removed after moving its files,
so this is now the single frontend project root.

| Project files | Location |
| --- | --- |
| App Router pages | `agentx/frontend/app/` |
| React components | `agentx/frontend/components/` |
| Helpers | `agentx/frontend/lib/` |
| Images, fonts, favicon, etc. | `agentx/frontend/public/` |
| Global CSS | `agentx/frontend/app/globals.css` |
| Next config | `agentx/frontend/next.config.mjs` |

`next.config.mjs` now includes `output: "export"` and `trailingSlash: true` so
the generated `out/` directory can be served by FastAPI. Dependencies were
installed with npm, producing `package-lock.json`; the original
`pnpm-lock.yaml` is kept for reference.

Use the `@/` alias for imports, e.g. `@/components/agentx/workspace`.

## Run locally

```powershell
cd agentx/frontend
npm.cmd run dev      # http://localhost:3000
```

The API runs on `http://localhost:8000`. If your code uses a hard-coded base
URL, set it for the dev server:

```powershell
$env:NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000"
npm.cmd run dev
```

If you use relative paths such as `/tasks`, no env var is needed in production
because FastAPI serves the built frontend from the same origin.

## Build and attach to the main app

```powershell
cd agentx/frontend
npm.cmd run build    # creates frontend/out/
```

The backend mounts `frontend/out` at `/` when `frontend/out/index.html`
exists. If it does not exist, `/` keeps redirecting to the legacy `/ui/`.

`docker compose up -d --build` also builds the frontend via the multi-stage
Dockerfile and serves it from the same FastAPI container on port `8000`.

## API endpoints your UI can call

- `POST /tasks` — JSON question-only tasks
- `POST /tasks/upload` — multipart PDF upload (`file`, optional `query`)
- `GET /tasks/{task_id}` — poll status/result
- `GET /logs/{task_id}` — agent hand-off trace
- `GET /agents`, `GET /health`

No agent logic, routing, memory, or workflow code was changed for this setup.
