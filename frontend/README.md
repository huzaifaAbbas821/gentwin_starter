# GenTwin frontend (Next.js 16)

Manager and technician web app of the GenTwin platform. It is connected to the GenTwin backend
(`../backend`, Flask on port 8000): every page reads and changes data through `/api`, which `next.config.ts`
forwards to the backend. The AI (digital twin + XGBoost) runs in the backend.

**Start everything:** double-click `START_GENTWIN.bat` in the project folder, or in two windows:

```bash
python scripts\13_run_backend.py
```

```bash
cd frontend && npm run dev
```

Then open http://localhost:3000 — manager `manager@gentwin.pk` / `manager123`, technician `imran@gentwin.pk` / `tech123`.

- `src/lib/store.ts` — state; every action is sent to `POST /api/action/<name>`
- `src/lib/api.ts` — backend client; `src/lib/clock.ts` — the backend's demo clock
- `src/lib/catalog.generated.ts` — the 10 faults and the gauges (written by `scripts/14_export_frontend_catalog.py`)

Full description: `../docs/GenTwin_full_platform.md`.
