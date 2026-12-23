# Render Deployment Guide

This document documents the approved production deployment configuration for CampusQuery on Render.

## Repository Structure
- **Root directory**: Repository root.
- **Backend**: `backend/` directory contains the FastAPI application.

## Build Command
```bash
pip install -r backend/requirements.txt
```

## Start Command
```bash
cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

## Persistent Disk
- **Mount path**: `/opt/render`
- Render provides a persistent disk mounted at this path that survives restarts.

## Required Environment Variables
| Variable | Value |
|---|---|
| `DATABASE_URL` | `sqlite:////opt/render/data/campusquery.db` |
| `UPLOAD_DIR` | `/opt/render/uploads` |
| `AI_ENGINE_DATA` | `/opt/render/ai_data` |
| `HF_HOME` | `/opt/render/hf` |
| `SECRET_KEY` | Strong random value (must be set; the default insecure value will cause a `RuntimeError`) |
| `DEFAULT_ADMIN_USERNAME` | Admin username for production seeding |
| `DEFAULT_ADMIN_PASSWORD` | Admin password for production seeding |
| `CORS_ORIGINS` | Exact Vercel production origin (e.g., `https://your-app.vercel.app`) |

## Production Database Initialization
- The production database starts **separately** from the local development database.
- On first startup, if the admin table is empty, the admin account will be seeded using `DEFAULT_ADMIN_USERNAME` and `DEFAULT_ADMIN_PASSWORD` environment variables.
- If admin records already exist, no seeding occurs.

## Previously Uploaded PDFs
- Previously uploaded local PDFs **must be uploaded again** unless deliberately migrated. The persistent disk retains data, but local PDF uploads are not automatically carried over across environments.

## First Model Download
- The initial model download (Sentence Transformers, FAISS, etc.) can make the first startup slow. Subsequent startups will be faster as models are cached.

## Notes
- Only one Uvicorn worker should be running on Render.
- SQLite is retained — ensure write operations are serialized to avoid WAL issues under concurrent load.
- Do not commit `.env` files, passwords, tokens, database files, FAISS files, uploads, or model caches.