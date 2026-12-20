async def test_preview(client, stamp):
    prefix = "/v1/preview"
    for path in ["/capabilities", "/candidates"]:
        assert (await client.get(prefix + path)).status_code == 401

    async def read(path, **params):
        return await client.get(prefix + path, params=params, headers=stamp("GET " + prefix + path))

    assert (await read("/capabilities")).json()["capabilities"] == ["candidates.filter"]
    assert len((await read("/candidates")).json()["items"]) == 6
    result = (await read("/candidates", role="Engineering", minimum=4)).json()
    assert result["items"] == [{"name": "Drew Rivera", "role": "Engineering", "rating": 5}]
    assert (await read("/candidates", minimum=6)).status_code == 422
