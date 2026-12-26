import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, decisions, exports, imports, queue, summary

app = FastAPI(title="Fleetwatch", version="1.0.0")

# The Vite dev server runs on another port. Override with CORS_ORIGINS (comma separated).
origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

for module in (imports, agents, decisions, queue, summary, exports):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
