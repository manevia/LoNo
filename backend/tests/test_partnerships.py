import asyncio
from datetime import date, timedelta
from uuid import uuid4

ROOT = "/api/admin/partnerships"


def test_distribution_scope_lifecycle(client, user, admin):
    today = date.today()
    h = admin["h"]
    deal = {"partner": "Synthetic broadcaster", "title": "Test carriage", "mode": "channel_carriage",
            "direction": "outgoing", "asset_kind": "external", "asset_ref": "synthetic-channel",
            "delivery": "satellite"}
    assert client.get(ROOT).status_code == 401
    assert client.get(ROOT, headers=user["h"]).status_code == 403
    assert client.post(ROOT, headers=user["h"], json=deal).status_code == 403
    r = client.post(ROOT, headers=h, json=deal)
    assert r.status_code == 200, r.text
    row = r.json()
    path = ROOT + "/" + row["id"]
    assert row["stage"] == "prospect" and not row["planning_ready"]
    def decision(stage, revision):
        return client.post(path + "/decision", headers=h, json={"stage": stage, "revision": revision, "reason": "Synthetic internal review"})
    assert decision("approved", 0).status_code == 409
    assert decision("negotiation", 0).status_code == 200
    assert decision("review", 1).status_code == 200
    assert decision("approved", 2).status_code == 422
    assert decision("negotiation", 2).status_code == 200
    deal.update(territories=["lr", "GH", "LR"], rights_holder="Synthetic rights holder",
                agreement_ref="TEST-CONTRACT", rights_start=str(today - timedelta(days=1)),
                rights_end=str(today + timedelta(days=10)), rights_verified=True,
                technical_reviewed=True, commercial_reviewed=True, revision=3)
    assert client.put(path, headers=user["h"], json=deal).status_code == 403
    r = client.put(path, headers=h, json=deal)
    assert r.status_code == 200, r.text
    assert r.json()["territories"] == ["GH", "LR"]
    assert client.put(path, headers=h, json=deal).status_code == 409
    assert decision("review", 4).status_code == 200
    r = decision("approved", 5)
    assert r.status_code == 200 and r.json()["planning_ready"], r.text
    assert client.put(path, headers=h, json={**deal, "revision": 6}).status_code == 409
    assert client.get(path + "/guide-preview", headers=h, params={"territory": "LR"}).status_code == 403
    assert decision("revoked", 6).json()["planning_ready"] is False
    assert decision("approved", 7).status_code == 409
    assert client.get(ROOT, headers=h).json()["counts"]["revoked"] >= 1
    from app.db import db
    assert asyncio.run(db.audit_log.count_documents({"target": row["id"], "action": "distribution_deal_revoked"})) == 1


def test_distribution_validation_and_expired_rights(client, admin):
    h = admin["h"]
    base = {"partner": "Synthetic partner", "title": "Synthetic link", "mode": "external_link",
            "direction": "incoming", "asset_kind": "external", "asset_ref": "test", "delivery": "link"}
    for bad in ({"official_url": "http://example.org"}, {"official_url": "https://example.org/?token=secret"},
                {"territories": ["WORLD"]}, {"delivery": "HLS"}, {"rights_start": "2030-01-01", "rights_end": "2020-01-01"}):
        assert client.post(ROOT, headers=h, json={**base, **bad}).status_code == 422
    today = date.today()
    row = client.post(ROOT, headers=h, json={**base, "rights_start": str(today - timedelta(days=20)),
             "rights_end": str(today - timedelta(days=1)), "territories": ["LR"], "official_url": "https://example.org/",
             "rights_holder": "Synthetic", "agreement_ref": "REF", "rights_verified": True,
             "technical_reviewed": True, "commercial_reviewed": True}).json()
    assert "Rights expired" in row["blockers"]
    path = ROOT + "/" + row["id"] + "/decision"
    for rev, stage, status in [(0, "negotiation", 200), (1, "review", 200), (2, "approved", 422)]:
        assert client.post(path, headers=h, json={"stage": stage, "reason": "Testing expired rights", "revision": rev}).status_code == status


def test_station_epg_preview_is_private_and_territory_scoped(client, admin, user):
    from app.db import db
    from app.util import now
    station_id = str(uuid4())
    start = now() + timedelta(hours=1)
    end = start + timedelta(hours=1)
    asyncio.run(db.stations.insert_one({"id": station_id, "name": "Synthetic station", "owner_id": user["id"],
        "kind": "tv", "programmes": [{"title": "Synthetic programme", "start": start.isoformat(), "end": end.isoformat(),
                                      "format": "live", "file_id": "private-file"}]}))
    body = {"partner": "Synthetic satellite", "title": "Synthetic station agreement", "mode": "channel_carriage",
            "direction": "outgoing", "asset_kind": "station", "asset_ref": station_id, "delivery": "satellite",
            "rights_start": str(date.today() - timedelta(days=1)), "rights_end": str(date.today() + timedelta(days=10)),
            "territories": ["LR"], "rights_holder": "Synthetic", "agreement_ref": "REF",
            "rights_verified": True, "technical_reviewed": True, "commercial_reviewed": True}
    h = admin["h"]
    r = client.post(ROOT, headers=h, json=body)
    assert r.status_code == 200, r.text
    path = ROOT + "/" + r.json()["id"]
    guide = path + "/guide-preview"
    assert client.get(guide, headers=h, params={"territory": "LR"}).status_code == 403
    for rev, stage in enumerate(["negotiation", "review", "approved"]):
        r = client.post(path + "/decision", headers=h, json={"stage": stage, "revision": rev, "reason": "Synthetic test"})
        assert r.status_code == 200, r.text
    assert client.get(guide, headers=user["h"], params={"territory": "LR"}).status_code == 403
    assert client.get(guide, headers=h, params={"territory": "GH"}).status_code == 403
    r = client.get(guide, headers=h, params={"territory": "LR"})
    assert r.status_code == 200, r.text
    assert r.json()["preview_only"] and r.json()["programmes"][0]["title"] == "Synthetic programme"
    assert "private-file" not in r.text
    asyncio.run(db.stations.update_one({"id": station_id}, {"$set": {"hidden": True}}))
    assert client.get(guide, headers=h, params={"territory": "LR"}).status_code == 403
    asyncio.run(db.stations.delete_one({"id": station_id}))
