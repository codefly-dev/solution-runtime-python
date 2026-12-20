"""FastAPI integration for an application served behind Codefly hop admission.

The agent owns serving and the authority verifies incoming calls. This router
never starts the legacy registration threads or forwards a browser credential.
"""
from fastapi import APIRouter

from . import Solution


def solution_router(solution: Solution) -> APIRouter:
    """Expose capabilities on the solution's edge route, with explicit policy."""
    router = APIRouter(prefix=f"/v1/{solution.id}")
    router.add_api_route(
        "/capabilities",
        solution.capabilities_response,
        methods=["GET"],
        openapi_extra={"x-codefly-authority-policy": {"any_checked_caller": True}},
    )
    return router
