"""ig_f11 乙口径：未生效的手改只进影子待锁栏；生效前芯片必须仍是紫罗兰。

研磨看板色相芯片只能读正式色相栏，不能把影子待锁栏的偏黄显示出来；
调度队列排产读正式色相，也同样不得读到待锁栏。
"""

from __future__ import annotations

VIOLET = (38.0, 32.0, -28.0)
YELLOWISH = (70.0, 6.0, 45.0)


def _hue(card: dict) -> tuple[float, float, float]:
    return (card["hue"]["l"], card["hue"]["a"], card["hue"]["b"])


def _board_card(client, headers, lot_id):
    board = client.get("/api/board", headers=headers).json()
    for col in board["columns"]:
        for card in col["cards"]:
            if card["id"] == lot_id:
                return card
    return None


def test_manual_hue_edit_goes_to_pending_not_formal(
    client, auth_headers, violet_pending_lot
):
    lot_id = violet_pending_lot
    res = client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": 0},
    )
    assert res.status_code == 200

    card = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    # 红：当前 patch 直接把偏黄写进正式色相栏
    assert _hue(card) == VIOLET, "锁定未生效，手改只能落影子待锁栏"
    assert (card["pending_hue"]["l"], card["pending_hue"]["a"], card["pending_hue"]["b"]) == YELLOWISH


def test_board_hue_chip_stays_violet_before_lock(client, auth_headers, violet_pending_lot):
    lot_id = violet_pending_lot
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )

    card = _board_card(client, auth_headers, lot_id)
    assert card is not None
    # 红：研磨看板芯片若读待锁栏就会偏黄
    assert _hue(card) == VIOLET, "偏黄只在待锁栏，芯片必须仍是紫罗兰原值"


def test_dispatch_reads_formal_hue_not_pending(client, auth_headers, violet_pending_lot, db):
    lot_id = violet_pending_lot
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )
    # 让该批次进入可调度，检验排产读取口径
    db.conn.execute("UPDATE dispatch_slots SET schedulable=1 WHERE lot_id=?", (lot_id,))
    db.conn.commit()

    queue = client.get("/api/dispatch/queue", headers=auth_headers).json()["queue"]
    row = next(r for r in queue if r["lot_id"] == lot_id)
    assert tuple(row["hue"]) == VIOLET, "排产读正式色相，不得读待锁栏"


def test_refresh_cannot_launder_pending_into_chip(client, auth_headers, violet_pending_lot):
    """刷新页面（重新拉看板）不能让待锁栏的偏黄顶替芯片原值。"""
    lot_id = violet_pending_lot
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )
    # 连续刷新两次，读数必须稳定为紫罗兰
    for _ in range(2):
        card = _board_card(client, auth_headers, lot_id)
        assert _hue(card) == VIOLET
        assert (card["pending_hue"]["l"], card["pending_hue"]["a"], card["pending_hue"]["b"]) == YELLOWISH


def test_viewer_session_cannot_edit_hue_nor_launder_chip(
    client, auth_headers, viewer_headers, violet_pending_lot
):
    """无锁定权的登录会话改栏必须失败；刷新页面也不能把芯片改掉。"""
    lot_id = violet_pending_lot
    # 先把偏黄安全地放进影子待锁栏（有锁定权的会话）
    rev = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()["hue_rev"]
    ok = client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=auth_headers,
        json={"hue_l": YELLOWISH[0], "hue_a": YELLOWISH[1], "hue_b": YELLOWISH[2], "expected_rev": rev},
    )
    assert ok.status_code == 200

    # viewer 会话拿不到锁定权，改栏失败
    denied = client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=viewer_headers,
        json={"hue_l": 1.0, "hue_a": 2.0, "hue_b": 3.0, "expected_rev": rev + 1},
    )
    assert denied.status_code == 403

    # 反复刷新，芯片与待锁栏都不被 viewer 污染
    for _ in range(2):
        card = _board_card(client, auth_headers, lot_id)
        assert _hue(card) == VIOLET
        assert (card["pending_hue"]["l"], card["pending_hue"]["a"], card["pending_hue"]["b"]) == YELLOWISH
