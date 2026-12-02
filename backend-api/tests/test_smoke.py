import os
from io import BytesIO
from uuid import uuid4

from PIL import Image

os.environ["SMART_MANOUBA_DB"] = "sqlite:///./test_smoke.db"
from fastapi.testclient import TestClient
from app.main import app
from app.seed import seed

STAFF = {"X-Role": "agent_collecte", "X-User-Id": "u-agent-1"}


def test_dashboard_page_is_served():
    with TestClient(app) as c:
        response = c.get("/dashboard/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert 'id="map"' in response.text
        assert 'id="f-status"' in response.text
        assert "Démo locale uniquement" in response.text


def test_cors_is_limited_to_local_frontend_origins():
    with TestClient(app) as c:
        allowed = c.options("/tickets", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        })
        rejected = c.options("/tickets", headers={
            "Origin": "http://example.com",
            "Access-Control-Request-Method": "POST",
        })
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert rejected.status_code == 400
        assert "access-control-allow-origin" not in rejected.headers


def test_dataset_collection_checks_permission_deduplicates_and_tracks_counts(tmp_path, monkeypatch):
    from app import main as main_module

    monkeypatch.setattr(main_module, "DATASET_ROOT", tmp_path / "training-data")
    image = BytesIO()
    Image.new("RGB", (32, 24), color=(30, 120, 80)).save(image, format="JPEG")
    image_bytes = image.getvalue()
    upload = {"image": ("sample.jpg", image_bytes, "image/jpeg")}

    with TestClient(app) as c:
        invalid_image = c.post(
            "/dataset/images",
            data={"category": "plastique", "usage_confirmed": "true", "privacy_confirmed": "true"},
            files={"image": ("broken.jpg", b"not an image", "image/jpeg")},
        )
        unknown_category = c.post(
            "/dataset/images",
            data={"category": "unknown", "usage_confirmed": "true", "privacy_confirmed": "true"},
            files=upload,
        )
        rejected = c.post(
            "/dataset/images",
            data={"category": "plastique", "usage_confirmed": "false", "privacy_confirmed": "true"},
            files=upload,
        )
        assert invalid_image.status_code == 422
        assert unknown_category.status_code == 422
        assert rejected.status_code == 400

        collected = c.post(
            "/dataset/images",
            data={"category": "plastique", "usage_confirmed": "true", "privacy_confirmed": "true"},
            files=upload,
        )
        assert collected.status_code == 201
        image_id = collected.json()["image_id"]
        saved = tmp_path / "training-data" / "plastique" / f"{image_id}.jpg"
        assert saved.is_file()
        with Image.open(saved) as stored:
            assert stored.format == "JPEG"
            assert stored.size == (32, 24)

        duplicate = c.post(
            "/dataset/images",
            data={"category": "plastique", "usage_confirmed": "true", "privacy_confirmed": "true"},
            files=upload,
        )
        conflict = c.post(
            "/dataset/images",
            data={"category": "verre", "usage_confirmed": "true", "privacy_confirmed": "true"},
            files=upload,
        )
        stats = c.get("/dataset/stats").json()

        assert duplicate.status_code == 201 and duplicate.json()["duplicate"] is True
        assert conflict.status_code == 409
        assert stats["total"] == 1
        assert next(item["count"] for item in stats["categories"] if item["code"] == "plastique") == 1


def test_flow():
    with TestClient(app) as c:
        assert c.get("/health").json()["status"] == "ok"
        z = c.get("/zones").json()
        assert len(z) >= 5 and any(x["is_hotspot"] for x in z)
        env = c.get("/context/environment", params={"lat": 36.8089, "lng": 10.0972, "category": "plastique"}).json()
        assert env["zone"]["name"] == "Manouba Centre" and env["bins"]["availability"] in ("disponible", "plein", "absent")
        # hotspot (Douar Hicher) + aucun bac proche -> ticket prioritaire
        p = {"client_uuid": f"t-{uuid4()}", "lat": 36.8180, "lng": 10.0850, "description": "dépôt anarchique, tas énorme de gravats"}
        r = c.post("/tickets", json=p).json()
        assert r["in_hotspot"] and r["no_bin"] and r["priority"]["score"] >= 50
        assert c.post("/tickets", json=p).json()["duplicate"] is True          # idempotence
        tid = r["id"]
        assert c.patch(f"/tickets/{tid}/status", json={"status": "resolu"}, headers=STAFF).status_code == 409
        assert c.patch(f"/tickets/{tid}/status", json={"status": "en_traitement"}, headers=STAFF).status_code == 200
        assert c.patch(f"/tickets/{tid}/status", json={"status": "resolu"}).status_code == 403
        assert c.patch(f"/tickets/{tid}/status", json={"status": "resolu"}, headers=STAFF).json()["status"] == "resolu"
        s = c.post("/tickets/sync", json={"items": [{"client_uuid": "off-1", "lat": 36.809, "lng": 10.097, "description": "bouteilles"}]}).json()
        assert s["synced"] == 1
        k = c.get("/stats/kpis").json()
        assert k["total"] >= 16 and "evolution" in k
        ai = c.post("/classify", data={"text": "vieille bouteille", "force_confidence": "0.55"}).json()
        assert ai["needs_user_validation"] and len(ai["top2"]) == 2
        assert c.get("/stats/hotspots").json()["clusters"]

        seed()
        enriched_total = c.get("/stats/kpis").json()["total"]
        assert enriched_total >= 52
        assert len(c.get("/bins").json()) >= 24
        assert c.get("/users/u-citoyen-1").json()["reports_count"] >= 14
        seed()
        assert c.get("/stats/kpis").json()["total"] == enriched_total
