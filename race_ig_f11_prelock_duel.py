#!/usr/bin/env python3
"""ig_f11 并发双请求：同时改未生效批次的色相。

对锁定未生效的紫罗兰批次发两路 PATCH /api/lots/{id}/hue，两路都拿同一
expected_rev 冲正式色相栏。正确口径：正式栏不变，仅一路进入影子待锁栏，
另一路因版本过期失败。

    PYTHONPATH=. python3 race_ig_f11_prelock_duel.py
"""

from __future__ import annotations

import os
import tempfile
import threading

VIOLET = (38.0, 32.0, -28.0)
YELLOWISH = (70.0, 6.0, 45.0)
AMBER = (72.0, 8.0, 48.0)


def main() -> int:
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    os.environ["INKGRIND_DB"] = path

    import backend.sqlite_boot as boot

    boot._shared_db = None
    db = boot.Database(path)
    boot._shared_db = db

    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app) as client:
        token = client.post(
            "/api/auth/login", json={"username": "mixer01", "password": "mixer01"}
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        lot_id = db.conn.execute(
            "SELECT id FROM ink_lots WHERE lot_code='IG-2401-B'"
        ).fetchone()["id"]
        db.conn.execute(
            "UPDATE ink_lots SET hue_l=?,hue_a=?,hue_b=?,pending_hue_l=NULL,"
            "pending_hue_a=NULL,pending_hue_b=NULL,hue_rev=0,formula_locked=0,"
            "lock_effective_at=NULL WHERE id=?",
            (*VIOLET, lot_id),
        )
        db.conn.commit()

        results: list[int] = [0, 0]
        barrier = threading.Barrier(2)

        def duel(hue, idx):
            barrier.wait()
            r = client.patch(
                f"/api/lots/{lot_id}/hue",
                headers=headers,
                json={
                    "hue_l": hue[0],
                    "hue_a": hue[1],
                    "hue_b": hue[2],
                    "expected_rev": 0,
                },
            )
            results[idx] = r.status_code

        threads = [
            threading.Thread(target=duel, args=(YELLOWISH, 0)),
            threading.Thread(target=duel, args=(AMBER, 1)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        card = client.get(f"/api/lots/{lot_id}", headers=headers).json()
        formal = (card["hue"]["l"], card["hue"]["a"], card["hue"]["b"])
        ph = card.get("pending_hue") or {}
        pending = (ph.get("l"), ph.get("a"), ph.get("b"))
        print("两路状态码 =", sorted(results))
        print("正式色相 =", formal)
        print("影子待锁栏 =", pending, "hue_rev =", card.get("hue_rev"))

        ok = (
            formal == VIOLET
            and pending in (YELLOWISH, AMBER)
            and sorted(results) == [200, 409]
            and card["hue_rev"] == 1
        )
        print("争用结果：", "符合口径" if ok else "并发双写/正式栏被改（红）")
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
