from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes import agents, auth, check_ins, dashboard, evals, pairs, profiles

app = FastAPI(title="MatchPoint API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(agents.router)
app.include_router(pairs.router)
app.include_router(check_ins.router)
app.include_router(dashboard.router)
app.include_router(evals.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
