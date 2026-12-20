"""Local playground. All candidate details and scores are synthetic."""
from fastapi import Query
from solution_runtime import Solution
from solution_runtime.fastapi import solution_router

from src.framework.plugin import Plugin

solution = Solution(
    id="preview",
    title="Shortlist",
    contract="preview",
    capabilities=["candidates.filter"],
)
router = solution_router(solution)

CANDIDATES = [
    ("Mari Chen", "Product design", 5),
    ("Bea Singh", "Engineering", 3),
    ("Cam Brooks", "Product design", 4),
    ("Drew Rivera", "Engineering", 5),
    ("Ellis Park", "Operations", 4),
    ("Finley Shah", "Operations", 2),
]


@router.get("/candidates", openapi_extra={"x-codefly-authority-policy": {"requires": [{"resource_kind": "preview.candidates", "actions": ["read"]}]}})
def candidates(minimum: int = Query(1, ge=1, le=5), role: str = Query("", max_length=60)) -> dict:
    return {
        "roles": sorted({job for _, job, _ in CANDIDATES}),
        "total": len(CANDIDATES),
        "items": [
            {"name": name, "role": job, "rating": rating}
            for name, job, rating in CANDIDATES
            if rating >= minimum and (not role or job == role)
        ],
    }


plugin = Plugin(name="shortlist", router=router)
