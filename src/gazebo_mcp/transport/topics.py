"""
gz-transport topic registry and helpers.

Provides human-readable topic name constants and validation helpers for
the Gazebo gz-transport middleware.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class TopicType(Enum):
    SUBSCRIBE = "subscribe"
    PUBLISH = "publish"
    SERVICE = "service"


@dataclass(frozen=True)
class Topic:
    path: str
    gz_type: str
    direction: TopicType
    description: str


# ─── World / Simulation ──────────────────────────────────────────────────────

TOPIC_WORLDS = Topic(
    path="/worlds",
    gz_type="gz.msgs.Worlds",
    direction=TopicType.SUBSCRIBE,
    description="List of available world names",
)

TOPIC_WORLD_INFO = Topic(
    path="/world/{name}/info",
    gz_type="gz.msgs.WorldStatistics",
    direction=TopicType.SUBSCRIBE,
    description="Simulation time, paused state, physics stats",
)

TOPIC_POSE_UPDATES = Topic(
    path="/world/{name}/pose_updates",
    gz_type="gz.msgs.Pose_v",
    direction=TopicType.SUBSCRIBE,
    description="All model pose updates in real-time",
)

# ─── Server control ──────────────────────────────────────────────────────────

TOPIC_SERVER_CONTROL = Topic(
    path="/server_control",
    gz_type="gz.msgs.ServerControl",
    direction=TopicType.SUBSCRIBE,
    description="Server state changes (pause, stop, reset)",
)

# ─── Services ────────────────────────────────────────────────────────────────

SVC_POSE = Topic(
    path="/world/{name}/pose",
    gz_type="gz.msgs.Pose",
    direction=TopicType.SERVICE,
    description="Query current pose of a named model",
)

SVC_SPAWN = Topic(
    path="/world/{name}/spawn",
    gz_type="gz.msgs.EntityFactory",
    direction=TopicType.SERVICE,
    description="Spawn a new entity (model) into the world",
)

SVC_REMOVE = Topic(
    path="/world/{name}/remove",
    gz_type="gz.msgs.Entity",
    direction=TopicType.SERVICE,
    description="Remove a model by name",
)

SVC_STEP = Topic(
    path="/world/{name}/step",
    gz_type="gz.msgs.WorldStepSize",
    direction=TopicType.SERVICE,
    description="Step the simulation N iterations",
)

SVC_PAUSE = Topic(
    path="/world/{name}/pause",
    gz_type="gz.msgs.Boolean",
    direction=TopicType.SERVICE,
    description="Pause the simulation",
)

SVC_PLAY = Topic(
    path="/world/{name}/play",
    gz_type="gz.msgs.Boolean",
    direction=TopicType.SERVICE,
    description="Resume (unpause) the simulation",
)

ALL_TOPICS = [
    TOPIC_WORLDS,
    TOPIC_WORLD_INFO,
    TOPIC_POSE_UPDATES,
    TOPIC_SERVER_CONTROL,
    SVC_POSE,
    SVC_SPAWN,
    SVC_REMOVE,
    SVC_STEP,
    SVC_PAUSE,
    SVC_PLAY,
]


def resolve_topic(topic: Topic, **kwargs: Any) -> str:
    """Interpolate a topic path with keyword arguments (e.g. name='default')."""
    return topic.path.format(**kwargs)


def topic_summary() -> list[dict[str, Any]]:
    """Human-readable summary of all known topics for docs/debugging."""
    return [
        {
            "topic": t.path,
            "gz_type": t.gz_type,
            "direction": t.direction.value,
            "description": t.description,
        }
        for t in ALL_TOPICS
    ]