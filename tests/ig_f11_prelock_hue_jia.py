"""ig_f11 甲口径：锁定未生效前，正式色相栏不得被色样实验室改写。

正式色相栏与“锁定生效位”必须卷进同一数据库事务：
锁定未生效时，正式 hue_l/hue_a/hue_b 不增，只允许影子待锁栏承接候选。
"""

from __future__ import annotations

VIOLET = (38.0, 32.0, -28.0)
YELLOWISH = (70.0, 6.0, 45.0)


def _hue(card: dict) -> tuple[float, float, float]:
    return (card["hue"]["l"], card["hue"]["a"], card["hue"]["b"])


def _pending(card: dict):
    p = card.get("pending_hue") or {}
    vals = (p.get("l"), p.get("a"), p.get("b"))
    return None if all(v is None for v in vals) else vals


def test_lab_swatch_must_not_touch_formal_hue_before_lock(
    client, auth_headers, violet_pending_lot, db
):
    lot_id = violet_pending_lot
    before = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    assert _hue(before) == VIOLET
    assert before["lock_effective_at"] is None

    res = client.post(
        "/api/lab/swatch",
        headers=auth_headers,
        json={
            "lot_id": lot_id,
            "target_l": VIOLET[0],
            "target_a": VIOLET[1],
            "target_b": VIOLET[2],
            "measured_l": YELLOWISH[0],
            "measured_a": YELLOWISH[1],
            "measured_b": YELLOWISH[2],
        },
    )
    assert res.status_code == 200

    after = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    # 红：当前色样实验室在锁定未生效时把正式色相栏改成了偏黄
    assert _hue(after) == VIOLET, "锁定未生效，正式色相栏必须保持紫罗兰原值"
    assert after["formula_locked"] is False
    assert after["lock_effective_at"] is None
    # 候选只能落在影子待锁栏
    assert _pending(after) == YELLOWISH

    # 待锁栏不进色相历史（正式栏没动，就不该有历史）
    history = db.conn.execute(
        "SELECT COUNT(*) AS c FROM hue_history WHERE lot_id=?", (lot_id,)
    ).fetchone()
    assert history["c"] == 0


def test_deferred_lock_does_not_raise_formal_hue_until_effective(
    client, auth_headers, violet_pending_lot, db
):
    lot_id = violet_pending_lot
    # 先比对通过，让锁定闸放行
    client.post(
        "/api/lab/swatch",
        headers=auth_headers,
        json={
            "lot_id": lot_id,
            "target_l": VIOLET[0],
            "target_a": VIOLET[1],
            "target_b": VIOLET[2],
            "measured_l": VIOLET[0],
            "measured_a": VIOLET[1],
            "measured_b": VIOLET[2],
        },
    )
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )

    # 延后生效的锁定：同一事务里只写锁定位，不动正式色相
    res = client.post(
        "/api/lab/lock-formula",
        headers=auth_headers,
        json={"lot_id": lot_id, "effective_immediately": False},
    )
    assert res.status_code == 200
    card = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    assert card["formula_locked"] is True
    assert card["lock_effective_at"] is None
    assert _hue(card) == VIOLET
    assert _pending(card) == YELLOWISH


def test_lock_effectivation_promotes_pending_atomically(
    client, auth_headers, violet_pending_lot, db
):
    lot_id = violet_pending_lot
    client.post(
        "/api/lab/swatch",
        headers=auth_headers,
        json={
            "lot_id": lot_id,
            "target_l": VIOLET[0],
            "target_a": VIOLET[1],
            "target_b": VIOLET[2],
            "measured_l": VIOLET[0],
            "measured_a": VIOLET[1],
            "measured_b": VIOLET[2],
        },
    )
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )
    client.post(
        "/api/lab/lock-formula",
        headers=auth_headers,
        json={"lot_id": lot_id, "effective_immediately": False},
    )

    res = client.post(
        "/api/lab/lock-effective",
        headers=auth_headers,
        json={"lot_id": lot_id},
    )
    assert res.status_code == 200
    card = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    # 生效瞬间：影子待锁栏原子升正
    assert card["lock_effective_at"] is not None
    assert _hue(card) == YELLOWISH
    assert _pending(card) is None
    assert card["hue_rev"] >= 1


def test_viewer_cannot_run_swatch_or_lock(client, viewer_headers, violet_pending_lot):
    """色样实验室服务自身的锁定权校验（与看板、鉴权会话分开各测各的）。"""
    lot_id = violet_pending_lot
    res = client.post(
        "/api/lab/swatch",
        headers=viewer_headers,
        json={
            "lot_id": lot_id,
            "target_l": VIOLET[0],
            "target_a": VIOLET[1],
            "target_b": VIOLET[2],
            "measured_l": YELLOWISH[0],
            "measured_a": YELLOWISH[1],
            "measured_b": YELLOWISH[2],
        },
    )
    assert res.status_code == 403
    lock = client.post(
        "/api/lab/lock-formula",
        headers=viewer_headers,
        json={"lot_id": lot_id, "effective_immediately": False},
    )
    assert lock.status_code == 403
