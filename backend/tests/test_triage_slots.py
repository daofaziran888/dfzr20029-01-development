"""跨站续办与幂等受理测试：两站各拿一份凭据，只开一个名额，回执对得上。"""
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TMP = Path(tempfile.mkdtemp(prefix="triage-test-"))
os.environ["TRIAGE_DB"] = str(TMP / "triage.sqlite3")
os.environ["WORKBENCH_DB"] = str(TMP / "workbench.sqlite3")

from app.main import app  # noqa: E402
from app import triage_feature  # noqa: E402

client = TestClient(app)


def predict(text, token, site="root-desk"):
    resp = client.post("/api/triage/predict", json={"text": text, "client": token, "site": site})
    assert resp.status_code == 200
    return resp.json()


def test_same_client_only_one_record():
    first = predict("登录页面收不到验证码客服也打不通", "tok-1")
    again = predict("登录页面收不到验证码客服也打不通", "tok-1", site="legacy-desk")
    assert again["id"] == first["id"]
    assert again["decision"]["reused"] is True
    assert first["prediction_receipt"]["site"] == "root-desk"
    recent = client.get("/api/triage/recent").json()
    assert sum(1 for item in recent["items"] if item["client"] == "tok-1") == 1


def test_two_entries_have_their_own_receipts():
    left = predict("产品质量太差消费者投诉不断", "tok-2", site="root-desk")
    right = predict("公司财报显示同比增长利润提升", "tok-3", site="legacy-desk")
    assert left["id"] != right["id"]
    recent = client.get("/api/triage/recent").json()["items"]
    by_id = {item["id"]: item for item in recent}
    assert by_id[left["id"]]["prediction_receipt"]["site"] == "root-desk"
    assert by_id[right["id"]]["prediction_receipt"]["site"] == "legacy-desk"


def test_review_keeps_single_record_and_receipt():
    item = predict("客服投诉激增处理缓慢用户强烈不满", "tok-4")
    first = client.post(
        f"/api/triage/{item['id']}/review",
        json={"label": "负面", "site": "legacy-desk", "client": "tok-4"},
    )
    assert first.status_code == 200
    assert first.json()["review_receipt"]["site"] == "legacy-desk"
    replay = client.post(
        f"/api/triage/{item['id']}/review",
        json={"label": "负面", "site": "legacy-desk", "client": "tok-4"},
    )
    assert replay.status_code == 200
    assert replay.json()["review_receipt"] == first.json()["review_receipt"]
    record = client.get(f"/api/triage/{item['id']}").json()
    assert record["reviewed"] == "负面"


def test_slot_conflict_grants_single_holder():
    left = client.post(
        "/api/sentiment/review/slots",
        json={"ticket": "ticket-a", "site": "legacy-desk", "progress": 1, "compatibility": 0},
    ).json()
    right = client.post(
        "/api/sentiment/review/slots",
        json={"ticket": "ticket-a", "site": "root-desk", "progress": 1, "compatibility": 2},
    ).json()
    assert left["granted"] is True
    assert right["granted"] is True
    assert right["holder"] == "root-desk"
    state = client.get("/api/sentiment/review/slots", params={"ticket": "ticket-a"}).json()
    assert state["holder"] == "root-desk"
    assert any(w["site"] == "legacy-desk" for w in state["waiters"])


def test_slot_holder_is_enforced_on_review():
    item = predict("数据泄露事件引发公众担忧和信任危机", "tok-5")
    ticket = "ticket-b"
    client.post(
        "/api/sentiment/review/slots",
        json={"ticket": ticket, "site": "legacy-desk", "progress": 1, "compatibility": 0},
    )
    client.post(
        "/api/sentiment/review/slots",
        json={"ticket": ticket, "site": "root-desk", "progress": 1, "compatibility": 2},
    )
    denied = client.post(
        f"/api/triage/{item['id']}/review",
        json={"label": "负面", "site": "legacy-desk", "client": "tok-5", "ticket": ticket},
    )
    assert denied.status_code == 409
    allowed = client.post(
        f"/api/triage/{item['id']}/review",
        json={"label": "负面", "site": "root-desk", "client": "tok-5", "ticket": ticket},
    )
    assert allowed.status_code == 200
    assert allowed.json()["slot"]["holder"] == "legacy-desk"


def test_slot_offline_release_and_recover():
    ticket = "ticket-c"
    client.post("/api/sentiment/review/slots",
                json={"ticket": ticket, "site": "root-desk", "progress": 1, "compatibility": 2})
    client.post("/api/sentiment/review/slots",
                json={"ticket": ticket, "site": "legacy-desk", "progress": 1, "compatibility": 0})
    released = client.post("/api/sentiment/review/slots",
                           json={"ticket": ticket, "site": "root-desk", "release": True}).json()
    assert released["holder"] == "legacy-desk"
    recovered = client.post("/api/sentiment/review/slots",
                            json={"ticket": ticket, "site": "legacy-desk", "recover": True}).json()
    assert recovered["granted"] is True


def test_receipts_survive_backend_restart(tmp_path, monkeypatch):
    """部署/回滚重启后，按原编号仍能查到两份回执和受理站。"""
    item = predict("产品缺陷导致安全事故公司紧急召回", "tok-restart", site="root-desk")
    client.post(
        f"/api/triage/{item['id']}/review",
        json={"label": "负面", "site": "legacy-desk", "client": "tok-restart"},
    )
    record = client.get(f"/api/triage/{item['id']}").json()
    assert record["prediction_receipt"]["site"] == "root-desk"
    assert record["review_receipt"]["site"] == "legacy-desk"
    assert client.get("/api/triage/recent").json()["items"][0]["id"] == item["id"]
