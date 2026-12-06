import os
import tempfile

import pytest


@pytest.fixture()
def client(monkeypatch):
    import backend.sqlite_boot as boot

    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    monkeypatch.setenv("INKGRIND_DB", path)
    boot._shared_db = None
    db = boot.Database(path)
    boot._shared_db = db

    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app) as tc:
        yield tc

    db.close()
    boot._shared_db = None
    try:
        os.remove(path)
    except OSError:
        pass


@pytest.fixture()
def auth_headers(client):
    res = client.post("/api/auth/login", json={"username": "mixer01", "password": "mixer01"})
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def viewer_headers(client):
    """无锁定权的只读会话。"""
    res = client.post("/api/auth/login", json={"username": "viewer01", "password": "viewer01"})
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def db(client):
    import backend.sqlite_boot as boot

    return boot.get_database()


@pytest.fixture()
def violet_pending_lot(client, db):
    """紫罗兰批次：比对未完成、锁定未生效、正式色相为紫罗兰原值。"""
    row = db.conn.execute("SELECT id FROM ink_lots WHERE lot_code='IG-2401-B'").fetchone()
    assert row is not None
    lot_id = row["id"]
    db.conn.execute(
        """
        UPDATE ink_lots SET hue_l=38.0,hue_a=32.0,hue_b=-28.0,
            formula_locked=0,lock_effective_at=NULL,swatch_compared=0,
            pending_hue_l=NULL,pending_hue_a=NULL,pending_hue_b=NULL,
            hue_rev=0,updated_at='2026-12-06T00:00:00+00:00'
        WHERE id=?
        """,
        (lot_id,),
    )
    db.conn.execute(
        "UPDATE swatch_board SET approved=0,compared_at=NULL WHERE lot_id=?",
        (lot_id,),
    )
    db.conn.commit()
    return lot_id