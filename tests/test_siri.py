from fastapi.testclient import TestClient

from test_app import FakeClaude, event, make, text, tool  # noqa: F401


def key_for(client):
    return {"Authorization": f"Bearer {client.post('/api/siri/key').json()['key']}"}


def test_siri_answers_in_plain_text_as_the_person(make):
    claude = FakeClaude(tool("list_events", start_date="2020-01-01", end_date="2099-01-01"), text("Heute ist frei."))
    app, anna, join = make(claude)
    anna.post("/api/events", json=event("Geschenk für Ben", False))
    ben = key_for(join("Ben", "member"))
    reply = TestClient(app).post("/api/siri", json={"text": "Was steht an?"}, headers=ben)
    assert reply.status_code == 200 and reply.text == "Heute ist frei."
    assert reply.headers["content-type"] == "text/plain; charset=utf-8"
    question = claude.requests[0]["messages"][0]["content"]
    assert "Ben" in question and "vorgelesen" in question
    # Private Termine anderer Personen kommen auch über Siri nicht an.
    assert claude.requests[1]["messages"][-1]["content"][0]["content"] == "[]"


def test_siri_continues_the_conversation(make):
    claude = FakeClaude(text("Um wie viel Uhr?"), text("Eingetragen."))
    app, anna, _ = make(claude)
    headers, phone = key_for(anna), TestClient(app)
    phone.post("/api/siri", json={"text": "Morgen Zahnarzt"}, headers=headers)
    phone.post("/api/siri", json={"text": "Um neun"}, headers=headers)
    assert len(claude.requests[1]["messages"]) == 3


def test_siri_errors_can_be_read_aloud(make):
    app, anna, _ = make()
    phone, headers = TestClient(app), key_for(anna)
    for sent in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": "Bearer "}):
        reply = phone.post("/api/siri", json={"text": "hallo"}, headers=sent)
        assert reply.status_code == 401 and reply.text.startswith("Der Siri-Schlüssel")
    # Die Anmeldung im Browser ersetzt den Schlüssel nicht.
    assert anna.post("/api/siri", json={"text": "hallo"}).status_code == 401
    assert phone.post("/api/siri", json={"text": " "}, headers=headers).text == "Ich habe nichts verstanden."
    reply = phone.post("/api/siri", json={"text": "hallo"}, headers=headers)
    assert reply.status_code == 503 and reply.text.startswith("Für Gespräche fehlt")


def test_siri_key_opens_nothing_else_and_ends(make):
    app, anna, join = make(FakeClaude())
    phone = TestClient(app)

    def valid(headers):
        return phone.post("/api/siri", json={}, headers=headers).status_code == 200
    first = key_for(anna)
    assert valid(first) and anna.get("/api/siri/key").json() == {"active": True}
    assert phone.get("/api/overview", headers=first).status_code == 401
    second = key_for(anna)
    assert valid(second) and not valid(first)
    assert anna.delete("/api/siri/key").status_code == 204 and not valid(second)

    ben = join("Ben", "member")
    third = key_for(ben)
    ben_id = next(u["id"] for u in anna.get("/api/users").json() if u["name"] == "Ben")
    anna.put(f"/api/users/{ben_id}/password", json={"new": "vonanna12"})
    assert not valid(third)
    assert join("Flur", "display").post("/api/siri/key").status_code == 403
