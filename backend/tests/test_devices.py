from datetime import datetime

import pytest

from app import models
from app.services import device_service


def test_create_device(client, admin_headers):
    response = client.post(
        "/api/devices",
        json={"device_uid": "dev-1", "name": "Name", "location": "Lab"},
        headers=admin_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["device_uid"] == "dev-1"
    assert body["status"] == "unknown"
    assert body["last_seen_at"] is None


def test_create_duplicate_device_returns_409(client, device, admin_headers):
    response = client.post(
        "/api/devices",
        json={"device_uid": device["device_uid"], "name": "Other", "location": "Lab"},
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device with this UID already exists."


def test_create_device_rejects_oversized_uid(client, admin_headers):
    response = client.post(
        "/api/devices",
        json={"device_uid": "x" * 101, "name": "Name", "location": "Lab"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_create_device_rejects_empty_name(client, admin_headers):
    response = client.post(
        "/api/devices",
        json={"device_uid": "dev-1", "name": "", "location": "Lab"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_get_unknown_device_returns_404(client, admin_headers):
    for path in ("", "/dashboard", "/sensors", "/measurements/latest"):
        response = client.get(f"/api/devices/missing{path}", headers=admin_headers)

        assert response.status_code == 404


def test_timestamps_are_timezone_aware(client, device):
    created_at = datetime.fromisoformat(device["created_at"])

    assert created_at.tzinfo is not None


def test_delete_device_cascades_to_sensors_and_measurements(client, sensor, db, admin_headers):
    client.post(
        "/api/measurements",
        json={
            "device_uid": sensor["device_uid"],
            "measurements": [
                {
                    "sensor_uid": sensor["sensor_uid"],
                    "metric": "temperature",
                    "value": 21.5,
                    "unit": "celsius",
                }
            ],
        },
    )
    assert db.query(models.Measurement).count() == 1

    response = client.delete(f"/api/devices/{sensor['device_uid']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert db.query(models.Device).count() == 0
    assert db.query(models.Sensor).count() == 0
    assert db.query(models.Measurement).count() == 0


def test_delete_unknown_device_returns_404(client, admin_headers):
    assert client.delete("/api/devices/missing", headers=admin_headers).status_code == 404


def test_dashboard_lists_sensors_with_latest_measurements(client, sensor, admin_headers):
    for value in (20.0, 25.0):
        client.post(
            "/api/measurements",
            json={
                "device_uid": sensor["device_uid"],
                "measurements": [
                    {
                        "sensor_uid": sensor["sensor_uid"],
                        "metric": "temperature",
                        "value": value,
                        "unit": "celsius",
                    }
                ],
            },
        )

    response = client.get(
        f"/api/devices/{sensor['device_uid']}/dashboard", headers=admin_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "online"
    assert len(body["sensors"]) == 1

    latest = body["sensors"][0]["latest_measurements"]
    assert [m["value"] for m in latest] == [25.0]


def test_create_device_race_returns_409(client, device, admin_headers, monkeypatch):
    # Two simultaneous requests can both pass the "does it exist?" check.
    # Make the check find nothing, so the insert hits the unique constraint.
    monkeypatch.setattr(device_service, "get_device_by_uid", lambda db, device_uid: None)

    response = client.post(
        "/api/devices",
        json={"device_uid": device["device_uid"], "name": "Again", "location": "Lab"},
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device with this UID already exists."


GUARDED_GETS = [
    "/api/devices",
    "/api/devices/dev-1",
    "/api/devices/dev-1/dashboard",
    "/api/devices/dev-1/sensors",
    "/api/devices/dev-1/measurements/latest",
    "/api/sensors",
    "/api/sensors/1/measurements",
    "/api/sensors/1/measurements/latest",
    "/api/sensors/1/measurements/buckets?start=2026-10-01T00:00:00Z",
    "/api/measurements",
]


@pytest.mark.parametrize("path", GUARDED_GETS)
def test_guarded_endpoints_require_a_token(client, path):
    assert client.get(path).status_code == 401


def test_create_and_delete_device_require_an_admin(client, device, user_headers, db):
    create = client.post(
        "/api/devices",
        json={"device_uid": "dev-2", "name": "Other", "location": "Lab"},
        headers=user_headers,
    )
    delete = client.delete(
        f"/api/devices/{device['device_uid']}", headers=user_headers
    )

    assert create.status_code == 403
    assert delete.status_code == 403
    assert db.query(models.Device).count() == 1
