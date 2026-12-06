"""ig_f11 复现：配方锁定尚未生效，正式色相栏却被改成偏黄。

直接运行（不改任何业务代码）：
    PYTHONPATH=. python3 tests/repro_ig_f11_prelock_hue.py

预期（修复前）：紫罗兰批次 IG-2401-B 的正式色相由 (38, 32, -28) 变成偏黄，
研磨看板的色相芯片同步显示偏黄。
"""

from __future__ import annotations

import os
import tempfile

VIOLET = (38.0, 32.0, -28.0)
YELLOWISH = (70.0, 6.0, 45.0)  # 偏黄实测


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

        lots = client.get("/api/lots", headers=headers).json()["lots"]
        lot = next(l for l in lots if l["lot_code"] == "IG-2401-B")
        lot_id = lot["id"]

        # 把紫罗兰批次摆到“比对未完成、锁定未生效、正式色相为紫罗兰原值”的状态
        conn = db.conn
        conn.execute(
            "UPDATE ink_lots SET hue_l=?,hue_a=?,hue_b=?,formula_locked=0,"
            "lock_effective_at=NULL,swatch_compared=0 WHERE id=?",
            (*VIOLET, lot_id),
        )
        conn.execute(
            "UPDATE swatch_board SET approved=0,compared_at=NULL WHERE lot_id=?",
            (lot_id,),
        )
        conn.commit()

        before = client.get(f"/api/lots/{lot_id}", headers=headers).json()["hue"]
        print("锁定未生效 · 改写前正式色相 =", before)

        res = client.post(
            "/api/lab/swatch",
            headers=headers,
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
        print("色样比对接口状态 =", res.status_code, "ΔE =", res.json().get("delta_e"))

        after_card = client.get(f"/api/lots/{lot_id}", headers=headers).json()
        after = after_card["hue"]
        board = client.get("/api/board", headers=headers).json()
        chip = None
        for col in board["columns"]:
            for card in col["cards"]:
                if card["id"] == lot_id:
                    chip = card["hue"]
        print("锁定未生效 · 改写后正式色相 =", after)
        print("研磨看板色相芯片 =", chip)

        bug = (
            tuple(float(after[k]) for k in ("l", "a", "b"))
            != VIOLET
            or tuple(float(chip[k]) for k in ("l", "a", "b")) != VIOLET
        )
        print("复现结果：", "锁定未生效却改了正式色相（红）" if bug else "正式色相保持紫罗兰原值")
        return 1 if bug else 0

    db.close()


if __name__ == "__main__":
    raise SystemExit(main())
