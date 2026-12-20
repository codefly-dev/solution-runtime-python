"""ShortlistService as a caller reaches it: through the agent's entry, behind the
hop's admission, over Connect's JSON protocol (the one curl speaks)."""

from src.hop import CALLER

LIST = "/preview.v1.ShortlistService/ListCandidates"
JSON = {"content-type": "application/json"}


async def test_an_admitted_call_is_served_for_its_verified_owner(client, stamp):
    response = await client.post(
        LIST, json={"role": "Engineering", "minimum": 4}, headers=JSON | stamp(LIST)
    )
    assert response.status_code == 200, response.text
    assert [item["name"] for item in response.json()["items"]] == ["Drew Rivera"]
    # The identity is the call's alone: nothing of it outlives the call.
    assert CALLER.get() is None


async def test_an_unstamped_call_is_refused_in_connects_own_shape(client):
    response = await client.post(LIST, json={"role": "Engineering", "minimum": 4}, headers=JSON)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthenticated"


async def test_an_admission_for_another_procedure_is_refused(client, stamp):
    stamped = stamp("/preview.v1.ShortlistService/ListCandidatesStream")
    response = await client.post(
        LIST, json={"role": "Engineering", "minimum": 4}, headers=JSON | stamped
    )
    assert response.status_code == 401


async def test_an_admission_is_single_use(client, stamp):
    stamped = JSON | stamp(LIST)
    first = await client.post(LIST, json={}, headers=stamped)
    assert first.status_code == 200, first.text
    replayed = await client.post(LIST, json={}, headers=stamped)
    assert replayed.status_code == 401
    assert "stamp_replayed" in replayed.json()["message"]


async def test_a_procedure_nobody_serves_is_not_disclosed_to_an_unstamped_caller(
    client,
):
    response = await client.post("/api.v1.Nope/Nothing", json={}, headers=JSON)
    assert response.status_code == 401


async def test_the_probes_are_open(client, admission):
    assert (await client.get("/health")).status_code == 200
    ready = await client.get("/ready")
    assert ready.status_code == 200, ready.text
    admission.release()
    assert (await client.get("/ready")).status_code == 503


FRONT_END = "https://app.example.invalid"
PREFLIGHT = {
    "origin": FRONT_END,
    "access-control-request-method": "POST",
    "access-control-request-headers": "content-type,connect-protocol-version",
}


async def test_an_unlisted_origin_is_refused_its_preflight(client):
    # The scaffold lists no origin, so no page on another origin may call it.
    response = await client.options(LIST, headers=PREFLIGHT)
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers


async def test_a_listed_origin_may_call_from_a_browser(stamp):
    from httpx import ASGITransport, AsyncClient

    from src.gen.api_connect import ShortlistServiceASGIApplication
    from src.hop import HopAdmission
    from src.server import Server
    from src.service import Shortlist

    app = HopAdmission(
        Server([ShortlistServiceASGIApplication(Shortlist())], cors_origins=(FRONT_END,))
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://service.invalid"
    ) as browser:
        preflight = await browser.options(LIST, headers=PREFLIGHT)
        assert preflight.status_code == 204
        assert preflight.headers["access-control-allow-origin"] == FRONT_END
        assert (
            "connect-protocol-version"
            in preflight.headers["access-control-allow-headers"]
        )

        response = await browser.post(
            LIST,
            json={"role": "Engineering", "minimum": 4},
            headers=JSON | stamp(LIST) | {"origin": FRONT_END},
        )
        assert response.status_code == 200, response.text
        assert response.headers["access-control-allow-origin"] == FRONT_END
        assert "grpc-status" in response.headers["access-control-expose-headers"]


def test_a_wildcard_origin_is_refused():
    import pytest

    from src.gen.api_connect import ShortlistServiceASGIApplication
    from src.server import Server
    from src.service import Shortlist

    with pytest.raises(ValueError):
        Server([ShortlistServiceASGIApplication(Shortlist())], cors_origins=("*",))


async def test_invalid_filters_are_rejected(client, stamp):
    for body in ({"minimum": 0}, {"minimum": 6}, {"role": "x" * 61}):
        response = await client.post(LIST, json=body, headers=JSON | stamp(LIST))
        assert response.status_code == 400
        assert response.json()["code"] == "invalid_argument"


async def test_empty_filter_result_keeps_roles_and_count(client, stamp):
    response = await client.post(
        LIST, json={"role": "Operations", "minimum": 5}, headers=JSON | stamp(LIST)
    )
    assert response.status_code == 200
    body = response.json()
    assert not body.get("items")
    assert body["total"] == 6
    assert body["roles"] == ["Engineering", "Operations", "Product design"]
