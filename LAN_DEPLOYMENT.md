# CampusQuery — Windows LAN Deployment

Run one Windows laptop as the central server. Every other laptop and phone on
the same Wi-Fi reaches the chatbot through a browser, no install needed.

```
[student phones / laptops]  --Wi-Fi-->  [server laptop]  --same browser URL-->
   http://<SERVER-LAN-IP>:8000            FastAPI + React + SQLite + FAISS
```

## 1. First-time setup (one laptop only)

```powershell
# Python 3.10+ and Node.js 18+ must be installed and on PATH.
cd campusquery-integration

# Backend dependencies
pip install -r backend/requirements.txt

# Copy env files (create the real ones; .env.example files are templates)
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Edit the files you just created:

**`backend/.env`** — the important ones:
- `HOST=0.0.0.0` — listen on every interface so LAN devices can connect.
- `PORT=8000`
- `SECRET_KEY` — **change this** to a long random string before any real use.
  It signs the admin JWTs. Anyone who gets it can forge admin tokens.
- `CORS_ORIGINS` — add the frontend origin you will build with, e.g.
  `http://YOUR_LAN_IP:5173` if using the Vite dev server, or leave the defaults
  for a same-origin production build (the built frontend calls the API on the
  same port it was served from, so CORS is same-origin and already allowed).

**`frontend/.env`** — for a **production build** set:
- `VITE_API_BASE_URL=` empty **or** the LAN URL, e.g. `http://192.168.1.10:8000`.
  Empty works when the built app is served by FastAPI itself (recommended,
  single URL). If you host the static files elsewhere, point it at the backend.

## 2. Start the server

```powershell
cd campusquery-integration
.\start-server.ps1
```

The script:
1. checks Python/Node are available,
2. builds `frontend/dist` if missing (skips if already built),
3. loads `backend/.env`,
4. prints the exact URL clients should open,
5. starts FastAPI as a **single** uvicorn worker (one process → one FAISS
   index + one embedding model, kept in memory for the whole run).

You'll see a banner like:

```
  Server will listen on:  http://0.0.0.0:8000
  Clients open:           http://192.168.1.10:8000
```

## 3. Windows Firewall (one-time, manual)

The script does **not** touch the firewall. For other devices to connect,
allow inbound traffic on the port through Windows Firewall. Open **PowerShell
as Administrator** once:

```powershell
# Replace 8000 with your PORT, and the display name as you like.
New-NetFirewallRule -DisplayName "CampusQuery-Backend" `
    -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
```

- This rule is scoped to the port, not the internet. Keep the rule **private**
  or **domain** profile only; do **not** open it on the *public* profile.
- Do **not** disable Windows Firewall.
- If the server laptop is on a corporate/guest Wi-Fi that blocks client-to-
  client traffic, the firewall rule alone won't help — the network will.

## 4. How students connect

On any phone or laptop on the same Wi-Fi, open a browser and go to:

```
http://<SERVER-LAN-IP>:8000
```

- No app install, no build step, no Node/Python needed on the client.
- The same URL works for the student chat and the admin panel
  (admin login uses the backend's JWT auth; the token lives in the browser).

To find `<SERVER-LAN-IP>` on the server laptop:
`Get-NetIPAddress | Where-Object IPAddress -like "192.168.*"` (or whatever your
subnet is), or `ipconfig`.

## 5. Stopping the server safely

- In the startup window, press **Ctrl+C**. Uvicorn shuts down cleanly and
  SQLite (WAL mode) checkpoints its transaction log, so the DB, uploaded PDFs,
  feedback, unanswered questions and approved answers all persist for the next
  start.
- The AI/FAISS index and embedding model are re-initialized on every start
  (once per process); no state is lost between runs.

## 6. Keeping development mode

Local dev still works exactly as before, unaffected by the above:

```powershell
# Terminal 1 — backend
cd backend
python -m app.main            # or: uvicorn app.main:app --reload

# Terminal 2 — frontend dev server (Vite)
cd frontend
npm run dev                   # http://localhost:5173, proxy to :8000
```

Production serving does **not** require the Vite dev server; the built
`frontend/dist` is mounted directly into FastAPI.

## 7. Remaining limitations

- **Single process / single worker** by design. Don't launch multiple uvicorn
  workers: each would hold its own in-memory FAISS index and diverge.
- **One DB + one index per laptop.** If two laptops run the server, they are
  separate systems (no shared state between them).
- **Firewall + Wi-Fi isolation.** Some networks block device-to-device traffic;
  nothing in the code can override that.
- **No TLS (HTTPS) in this setup.** The LAN is assumed private. If you expose
  it beyond the trusted network, put it behind a reverse proxy with HTTPS and
  keep the backend off the public internet.
- **First start is slow** because the embedding model loads into memory once;
  subsequent starts in the same process are fast.
