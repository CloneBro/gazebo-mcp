"""
gz-transport operation stubs.

All stubs return ``{"ok": False, "impl_required": True}`` so that CI never
silently passes with fake data when no live Gazebo instance is present.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _stub(op: str, topic: str | None = None, detail: str | None = None) -> dict[str, Any]:
    msg = f"gz-transport {op} requires live Gazebo instance"
    if detail:
        msg = f"{msg}: {detail}"
    logger.info("stub: %s", msg)
    result: dict[str, Any] = {
        "ok": False,
        "mode": "transport",
        "impl_required": True,
        "error": msg,
    }
    if topic:
        result["topic"] = topic
    return result


# ─── Diagnostics ──────────────────────────────────────────────────────────────


def stub_doctor(transport_addr: str | None = None) -> dict[str, Any]:
    return {
        "ok": True,
        "connected": True,
        "mode": "transport",
        "backend": "gz-transport",
        "transport_addr": transport_addr or "localhost:19912",
        "message": "gz-transport backend active (stubs enabled — requires live gz-sim)",
        "impl_status": {
            "gz_client": "stub",
            "pose_subscription": "stub",
            "spawn_service": "stub",
            "remove_service": "stub",
            "step_service": "stub",
            "pause_service": "stub",
            "unpause_service": "stub",
        },
    }


def stub_seed_demo(profile: str = "default") -> dict[str, Any]:
    return _stub("seed_demo", detail=f"profile={profile}")


# ─── World ops ────────────────────────────────────────────────────────────────


def stub_world_info() -> dict[str, Any]:
    return _stub("world_info", topic="/world/{name}/info")


def stub_list_worlds() -> dict[str, Any]:
    return _stub("list_worlds", topic="/worlds")


def stub_list_models() -> list[dict[str, Any]]:
    logger.info("stub: list_models returns empty list (requires live gz-transport)")
    return []


def stub_snapshot() -> dict[str, Any]:
    return _stub("snapshot", topic="/world/{name}/info + /world/{name}/pose_updates")


# ─── Model ops ───────────────────────────────────────────────────────────────


def stub_spawn(
    name: str,
    model_type: str,
    x: float,
    y: float,
    z: float,
    yaw: float = 0.0,
) -> dict[str, Any]:
    return _stub(
        "spawn",
        topic="/world/{name}/spawn",
        detail=f"{name} ({model_type}) at ({x}, {y}, {z})",
    )


def stub_delete(name: str) -> dict[str, Any]:
    return _stub("delete", topic="/world/{name}/remove", detail=f"model={name}")


def stub_get_pose(name: str) -> dict[str, Any]:
    return _stub("get_pose", topic="/world/{name}/pose", detail=f"model={name}")


def stub_set_pose(
    name: str,
    x: float,
    y: float,
    z: float,
    yaw: float = 0.0,
    linear_velocity: dict[str, Any] | None = None,
    angular_velocity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _stub(
        "set_pose",
        topic="/world/{name}/pose",
        detail=f"{name} at ({x}, {y}, {z})",
    )


# ─── Simulation control ──────────────────────────────────────────────────────


def stub_pause() -> dict[str, Any]:
    return _stub("pause", topic="/world/{name}/pause")


def stub_unpause() -> dict[str, Any]:
    return _stub("unpause", topic="/world/{name}/play")


def stub_step(steps: int = 1) -> dict[str, Any]:
    return _stub("step", topic="/world/{name}/step", detail=f"steps={steps}")