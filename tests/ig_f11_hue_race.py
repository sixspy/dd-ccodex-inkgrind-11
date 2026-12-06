"""ig_f11 争用：两人同时改未锁定色相，不得都落到正式栏。

锁定未生效时，两个并发手改要么被影子待锁栏串行化（有乐观版本校验），
要么其中一个因版本过期失败；总之正式色相栏不能被并发双写。
"""

from __future__ import annotations

import threading

VIOLET = (38.0, 32.0, -28.0)
YELLOWISH = (70.0, 6.0, 45.0)
AMBER = (72.0, 8.0, 48.0)


def _post_patch(client, headers, lot_id, hue, rev, out, idx):
    r = client.patch(
        f"/api/lots/{lot_id}/hue",
        headers=headers,
        json={"hue_l": hue[0], "hue_a": hue[1], "hue_b": hue[2], "expected_rev": rev},
    )
    out[idx] = r.status_code


def test_concurrent_prelock_edits_cannot_both_touch_formal(
    client, auth_headers, violet_pending_lot, db
):
    lot_id = violet_pending_lot
    out = [None, None]
    barrier = threading.Barrier(2)

    def worker(hue, idx):
        barrier.wait()
        _post_patch(client, auth_headers, lot_id, hue, 0, out, idx)

    t1 = threading.Thread(target=worker, args=(YELLOWISH, 0))
    t2 = threading.Thread(target=worker, args=(AMBER, 1))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    card = client.get(f"/api/lots/{lot_id}", headers=auth_headers).json()
    # 正式色相栏始终保持紫罗兰原值
    assert (card["hue"]["l"], card["hue"]["a"], card["hue"]["b"]) == VIOLET
    # 影子待锁栏只有一个最终值（串行化），不会两路都写入
    pend = (card["pending_hue"]["l"], card["pending_hue"]["a"], card["pending_hue"]["b"])
    assert pend in (YELLOWISH, AMBER)
    # 版本编号只递增一次：并发里有且只有一个成功
    assert card["hue_rev"] == 1
    assert sorted(s for s in out if s is not None) == [200, 409]
