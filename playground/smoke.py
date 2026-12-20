"""Check the local fixture through the edge, including refusal before Python."""
import argparse
import json
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--before-install", action="store_true")
    parser.add_argument("--scope", default="pythonpreview")
    args = parser.parse_args()
    before = args.before_install
    edge = subprocess.check_output([
        "codefly", "endpoint", "authority/edge", "--naming-scope", args.scope,
        "--require-up",
    ], text=True).strip()
    if urlsplit(edge).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("This test is for a local fixture only")

    reader_status = 403 if before else 200
    for person, status in [(None, 401), ("bob", 403), ("carol", reader_status), ("dana", reader_status)]:
        session = build_opener(HTTPCookieProcessor())
        if person:
            request = Request(edge + "/auth/sign-in",
                              json.dumps({"fixtureToken": "dev-" + person}).encode(),
                              {"Content-Type": "application/json", "Origin": edge})
            with session.open(request, timeout=10) as response:
                assert response.status == 200

        def get(path, body=None):
            target = edge + "/v1/preview/" + path
            if body is not None:
                target = Request(edge + "/preview.v1.ShortlistService/ListCandidates",
                                 json.dumps(body).encode(), {"Content-Type": "application/json",
                                 "Connect-Protocol-Version": "1", "Origin": edge})
            try:
                with session.open(target, timeout=10) as response:
                    assert response.status == status, (person, response.status)
                    return json.load(response)
            except HTTPError as exc:
                if before and person in {"carol", "dana"} and exc.code == 403:
                    assert "not installed" in str(json.load(exc))
                elif exc.code != status:
                    raise AssertionError((person, exc.code, exc.read()[:350])) from exc

        result = get("candidates")
        rpc = get("", {})
        if status == 200:
            assert rpc == result, rpc
            assert len(result["items"]) == 6
            assert get("capabilities")["capabilities"] == ["candidates.filter"]
            selected = get("candidates?role=Engineering&minimum=4")
            assert get("", {"role": "Engineering", "minimum": 4}) == selected
            assert not get("", {"role": "Operations", "minimum": 5}).get("items")
            assert [item["name"] for item in selected["items"]] == ["Drew Rivera"]
        print(person or "anonymous", status)


if __name__ == "__main__":
    main()
