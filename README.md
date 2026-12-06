# 油墨研磨配色台（inkgrind）

**所属领域**：应用开发 · 全栈  
**端口**：13511  

研磨批次以看板四列流转：研磨中 → 待色样比对 → 已锁定配方 → 可调度。主界面为 Kanban 卡片 + 右侧详情抽屉（非侧栏向导、非 MES 大表）。

## 技术栈

- 后端：FastAPI，扁平模块 `lot_board.py`、`kettle_ops.py`、`color_lab.py`、`viscosity_desk.py`、`dispatch_desk.py`、`wash_gate.py`、`auth_session.py`、`sqlite_boot.py`
- 前端：Vue 3（CDN）+ 暖色油墨主题
- 数据：SQLite 文件库 + `fixtures/seed_board.json`

## 登录

- 账号：`mixer01`
- 密码：`mixer01`

## 本地开发

```bash
cd projects/33-inkgrind
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 13511
```

浏览器打开 http://127.0.0.1:13721

## 测试

```bash
pytest -q
```

## 容器

```bash
docker compose up -d --build
```

服务监听 http://localhost:13511

## 裁切口

见 [CUTS.md](./CUTS.md)。

### ig_f11 锁定未生效前色相栏禁手改

- 正式色相栏（`ink_lots.hue_l/hue_a/hue_b`）与锁定位同事务写；锁定未生效时正式栏只读。
- 未生效的手改/色样实测只进影子待锁栏（`pending_hue_*`），`hue_rev` 乐观版本串行化并发写，冲突返回 409。
- `POST /api/lab/lock-effective` 在生效瞬间把影子待锁栏原子升正；看板色相芯片与 `/api/dispatch/queue` 只读正式色相。
- 改色相栏需锁定权：`viewer` 角色返回 403（`backend/auth_session.py:require_hue_lock_authority`）。
- 回归：`tests/ig_f11_prelock_hue_jia.py`、`tests/ig_f11_lab_edit_yi.py`、`tests/ig_f11_hue_race.py`；并发脚本 `race_ig_f11_prelock_duel.py`。