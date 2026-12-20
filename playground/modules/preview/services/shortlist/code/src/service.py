"""Synthetic candidates for the Connect demo, behind Authority admission."""
from connectrpc.code import Code
from connectrpc.errors import ConnectError

from src.gen.api_connect import ShortlistService
from src.gen.api_pb2 import Candidate, ListCandidatesRequest, ListCandidatesResponse

CANDIDATES = [
    ("Mari Chen", "Product design", 5),
    ("Bea Singh", "Engineering", 3),
    ("Cam Brooks", "Product design", 4),
    ("Drew Rivera", "Engineering", 5),
    ("Ellis Park", "Operations", 4),
    ("Finley Shah", "Operations", 2),
]


class Shortlist(ShortlistService):
    async def list_candidates(self, request: ListCandidatesRequest, ctx) -> ListCandidatesResponse:
        minimum = request.minimum if request.HasField("minimum") else 1
        if not 1 <= minimum <= 5 or len(request.role) > 60:
            raise ConnectError(Code.INVALID_ARGUMENT, "Invalid candidate filter")
        return ListCandidatesResponse(
            total=len(CANDIDATES),
            roles=sorted({role for _, role, _ in CANDIDATES}),
            items=[
                Candidate(name=name, role=role, rating=rating)
                for name, role, rating in CANDIDATES
                if rating >= minimum and (not request.role or request.role == role)
            ],
        )
