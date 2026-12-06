"""锁定未生效前色相栏禁手改。"""

from __future__ import annotations

from typing import Any


class PrelockHueError(RuntimeError):
    pass


class PrelockHueConflict(PrelockHueError):
    """乐观版本已过期，另一路已写入。"""


def hue_lock_active(lot: dict[str, Any]) -> bool:
    """配方已锁定且锁定尚未生效。"""
    return bool(lot.get("formula_locked")) and not lot.get("lock_effective_at")


def assert_hue_locked_when_formula_pending(lot: dict[str, Any], editing: bool) -> None:
    """保留旧入口：锁未生效时禁止直接改正式色相栏。

    正式栏只能由 lock-effective 原子升正写入；手改一律去影子待锁栏，
    因此这里对“写正式栏”始终保持拒绝。
    """
    if not editing:
        return
    if hue_lock_active(lot):
        raise PrelockHueError("配方锁定未生效，正式色相栏只读；手改进入影子待锁栏")


def assert_hue_revision(lot: dict[str, Any], expected_rev: int | None) -> int:
    """乐观版本校验：并发两路同 rev 只允许一路推进。"""
    current = int(lot.get("hue_rev") or 0)
    if expected_rev is None:
        raise PrelockHueError("手改色相须带 expected_rev")
    if int(expected_rev) != current:
        raise PrelockHueConflict(f"色相版本已过期：期望 {expected_rev}，当前 {current}")
    return current


def stage_pending_hue(lot: dict[str, Any], hue: tuple[float, float, float], expected_rev: int | None) -> dict[str, Any]:
    """把候选色相写入影子待锁栏，正式色相栏保持不变。"""
    if lot.get("formula_locked") and lot.get("lock_effective_at"):
        raise PrelockHueError("配方锁定已生效，色相栏只读")
    rev = assert_hue_revision(lot, expected_rev)
    merged = dict(lot)
    merged["pending_hue_l"], merged["pending_hue_a"], merged["pending_hue_b"] = hue
    merged["hue_rev"] = rev + 1
    return merged


def lock_effective(lot: dict[str, Any], effective_at: str) -> dict[str, Any]:
    """生效瞬间：影子待锁栏原子升正为正式色相栏。"""
    merged = dict(lot)
    merged["lock_effective_at"] = effective_at
    if merged.get("pending_hue_l") is not None:
        merged["hue_l"] = merged["pending_hue_l"]
        merged["hue_a"] = merged["pending_hue_a"]
        merged["hue_b"] = merged["pending_hue_b"]
        merged["pending_hue_l"] = None
        merged["pending_hue_a"] = None
        merged["pending_hue_b"] = None
        merged["hue_rev"] = int(merged.get("hue_rev") or 0) + 1
    return merged
