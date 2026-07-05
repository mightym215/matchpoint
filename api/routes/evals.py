import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from deps import require_coordinator
from models import User
from schemas import EvalSummaryResponse, PrecisionAtK, ScoreDistributionBucket

router = APIRouter(prefix="/evals", tags=["evals"])

REPORT_JSON_PATH = (
    Path(__file__).resolve().parent.parent.parent / "evals" / "reports" / "match_eval_latest.json"
)


@router.get("/summary", response_model=EvalSummaryResponse)
def eval_summary(coordinator: User = Depends(require_coordinator)) -> EvalSummaryResponse:
    """Reads the report evals/match_eval.py writes — this endpoint has no
    scoring logic of its own, it just serves the same committed numbers the
    README quotes."""
    if not REPORT_JSON_PATH.exists():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No eval report yet. Run `python -m evals.match_eval` to generate one.",
        )

    data = json.loads(REPORT_JSON_PATH.read_text())
    return EvalSummaryResponse(
        generated_at=data["generated_at"],
        good_threshold=data["good_threshold"],
        total=data["total"],
        accuracy=data["accuracy"],
        precision_at_k=[
            PrecisionAtK(k=int(k), precision=v) for k, v in data["precision_at_k"].items()
        ],
        distribution=[
            ScoreDistributionBucket(score=int(score), good=counts["good"], bad=counts["bad"])
            for score, counts in data["distribution"].items()
        ],
    )
