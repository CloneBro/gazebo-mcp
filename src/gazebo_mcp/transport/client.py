"""gz-transport client and backend implementation.

Provides a ``GzTransportClient`` wrapper for low-level gz-transport
operations and a ``TransportBackend`` that uses this client to implement
the standard MCP backend interface.

**Note:** This is a partial implementation. Many operations are still stubbed
out and require a live Gazebo instance with gz-transport configured.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any, Literal, Optional, Sequence, cast

from pydantic import BaseModel, Field
from typer import Typer

from gazebo_mcp.config import bridge_file, bridge_url, spawn_allowlist
from gazebo_mcp.transport import topics
from gazebo_mcp.transport.stubs import (
    stub_delete,
    stub_doctor,
    stub_get_pose,
    stub_list_models,
    stub_list_worlds,
    stub_pause,
    stub_photon_updates,  # TODO: Remove when implemented
    stub_seed_demo,
    stub_set_pose,
    stub_snapshot,
    stub_spawn,
    stub_step,
    stub_unpause,
    stub_world_info,
)
from gazebo_mcp.transport.topics import Topic, resolve_topic, TopicType

try:
    # Attempt to import the real gztransport library
    from gztransport import Node, ServiceClient, TopicSubscriber
    from gztransport.msgs import Boolean, Entity, EntityFactory, Pose, Pose_v, ServerControl, World, WorldStatistics
    GZTRANSPORT_AVAILABLE = True
except ImportError:
    Node = object  # type: ignore
    ServiceClient = object  # type: ignore
    TopicSubscriber = object  # type: ignore
    Boolean = object  # type: ignore
    Entity = object  # type: ignore
    EntityFactory = object  # type: ignore
    Pose = object  # type: ignore
    Pose_v = object  # type: ignore
    ServerControl = object  # type: ignore
    World = object  # type: ignore
    WorldStatistics = object  # type: ignore
    GZTRANSPORT_AVAILABLE = False

logger = logging.getLogger(__name__)


# ─── Models for Request/Response ─────────────────────────────────────────────


class SpawnRequestModel(BaseModel):
    name: str
    model_type: str
    x: float = 0.0
    y: float = 0.0
    z: float = 0.5
    yaw: float = 0.0


class SetPoseRequestModel(
    SpawnRequestModel
):
    linear_x: float = 0.0
    linear_y: float = 0.0
    linear_z: float = 0.0
    angular_x: float = 0.0
    angular_y: float = 0.0
    angular_z: float = 0.0


# ─── gz-transport Client ─────────────────────────────────────────────────────


class GzTransportClient:
    def __init__(self, node: Node | None = None, ns: str = "/gazebo") -> None:
        self.node = node or Node()
        self.ns = ns
        self.services: dict[str, ServiceClient] = {}
        self.subscribers: dict[str, TopicSubscriber] = {}
        self.ready = False

    def _get_topic_path(self, topic_def: Topic, **kwargs: Any) -> str:
        return resolve_topic(topic_def, name=self.ns.strip("/"), **kwargs)

    def _get_service_client(self, topic_def: Topic, **kwargs: Any) -> ServiceClient:
        path = self._get_topic_path(topic_def, **kwargs)
        if path not in self.services:
            self.services[path] = ServiceClient(path, self.node)
        return self.services[path]

    def _get_topic_subscriber(self, topic_def: Topic, **kwargs: Any) -> TopicSubscriber:
        path = self._get_topic_path(topic_def, **kwargs)
        if path not in self.subscribers:
            # We need to specify the message type for the subscriber
            # This is a bit of a hack, ideally msg_type would be part of Topic definition
            msg_type_str = topic_def.gz_type
            try:
                # Dynamically import the message type
                module_name, class_name = msg_type_str.rsplit(".", 1)
                msg_module = __import__(module_name, fromlist=[class_name])
                msg_type = getattr(msg_module, class_name)
                self.subscribers[path] = TopicSubscriber(path, msg_type)
            except (ImportError, AttributeError) as e:
                logger.error(f"Failed to import message type {msg_type_str}: {e}")
                raise
        return self.subscribers[path]

    def connect(self) -> bool:
        if not GZTRANSPORT_AVAILABLE:
            logger.warning("gztransport library not available, cannot connect.")
            return False
        try:
            # Initialize the node (if not already done)
            if not self.node.initialized():
                self.node.init("mcp_client")
            self.ready = True
            return True
        except Exception as e:
            logger.error(f"Failed to initialize gztransport node: {e}")
            return False

    def close(self) -> None:
        if self.node and self.node.initialized():
            self.node.shutdown()
            self.ready = False

    def call_service(self, topic_def: Topic, request: Any, **kwargs: Any) -> dict[str, Any]:
        if not self.ready:
            return {"ok": False, "error": "gztransport client not ready"}

        try:
            service_client = self._get_service_client(topic_def, **kwargs)
            # The request object needs to be of the correct gztransport message type
            # This requires dynamic instantiation based on topic_def.gz_type
            msg_type_str = topic_def.gz_type
            module_name, class_name = msg_type_str.rsplit(".", 1)
            msg_module = __import__(module_name, fromlist=[class_name])
            msg_type = getattr(msg_module, class_name)

            # Create request message and populate fields from the input request dict
            req_msg = msg_type()
            if isinstance(request, dict):
                for key, value in request.items():
                    if hasattr(req_msg, key):
                        setattr(req_msg, key, value)
                    else:
                        logger.warning(f"Field '{key}' not found in message type {msg_type_str}")
            else:
                # If request is not a dict, assume it's already the correct message type
                req_msg = request

            future = service_client.call_async(req_msg)
            response = future.result(timeout=5.0)  # Adjust timeout as needed

            # Convert the gztransport response message back to a dict
            resp_dict = self._msg_to_dict(response)
            return {"ok": True, **resp_dict}

        except Exception as e:
            logger.log(logging.ERROR if not isinstance(e, TimeoutError) else logging.WARNING, f"gztransport service call failed: {e}", exc_info=True)
            return {"ok": False, "error": str(e)}

    def subscribe(self, topic_def: Topic, callback, **kwargs: Any) -> TopicSubscriber | None:
        if not self.ready:
            logger.warning("gztransport client not ready, cannot subscribe.")
            return None

        try:
            subscriber = self._get_topic_subscriber(topic_def, **kwargs)
            subscriber.register_callback(callback)
            return subscriber
        except Exception as e:
            logger.error(f"Failed to subscribe to topic {topic_def.path}: {e}")
            return None

    def _msg_to_dict(self, msg: Any) -> dict[str, Any]:
        """Convert a gztransport message object to a dictionary."""
        if isinstance(msg, BaseModel):
            return msg.model_dump(mode='json') # Use json mode for serialization compatibility
        elif isinstance(msg, list):
            return [self._msg_to_dict(item) for item in msg]
        elif hasattr(msg, "ListFields"):
            # Protobuf-like message conversion
            d = {}
            for field, _value in msg.ListFields():
                field_name = field.name
                field_value = getattr(msg, field_name)
                d[field_name] = self._msg_to_dict(field_value)
            return d
        elif hasattr(msg, "__dict__"):
            # Generic object with a __dict__
            return {
                k: self._msg_to_dict(v) for k, v in vars(msg).items() if not k.startswith("_")
            }
        else:
            # Simple types (int, float, str, bool, None)
            return msg


# ─── Backend Implementation ──────────────────────────────────────────────────


class TransportBackend:
    name = "transport"

    def __init__(self, ns: str = "/gazebo") -> None:
        self.ns = ns
        self.client = GzTransportClient(ns=ns)
        self.world: Optional[str] = None
        self.pose_subscriber: Optional[TopicSubscriber] = None
        self._current_models: dict[str, dict[str, Any]] = {}
        self._pose_updates_callback_registered = False

    def connect(self) -> bool:
        return self.client.connect()

    def close(self) -> None:
        self.client.close()

    def doctor(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_doctor(transport_addr=os.environ.get("GAZEBO_MCP_TRANSPORT_ADDR"))

        if not self.client.ready:
            return {
                "ok": False,
                "connected": False,
                "mode": "transport",
                "message": "gztransport client not initialized",
            }

        # TODO: Perform actual connection check with gz-transport
        # For now, assume connected if client is ready
        return stub_doctor(transport_addr=os.environ.get("GAZEBO_MCP_TRANSPORT_ADDR"))

    def seed_demo(self, profile: str = "default") -> dict[str, Any]:
        # Seeding demo is not directly supported via gz-transport; defer to stubs
        return stub_seed_demo(profile=profile)

    def world_info(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_world_info()

        if not self.client.ready:
            return {"ok": False, "error": "gztransport client not ready"}

        if not self.world:
            # If world is not set, try to list worlds first
            worlds_data = self.list_worlds()
            if not worlds_data["ok"] or not worlds_data.get("worlds"):
                return {"ok": False, "error": "Could not determine active world"}
            self.world = worlds_data["worlds"][0]["name"] # Take the first one

        try:
            # Subscribe to world info topic for the current world
            topic_def = topics.TOPIC_WORLD_INFO
            # Use a temporary subscriber for a single message or poll
            # For simplicity, we'll just call the stub for now.
            # In a real implementation, we'd need to manage subscriptions
            # and potentially wait for a message.
            logger.warning("world_info: using stub, real subscription not implemented")
            return stub_world_info()

        except Exception as e:
            logger.error(f"Error getting world info: {e}", exc_info=True)
            return {"ok": False, "error": str(e)}

    def list_worlds(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_list_worlds()

        if not self.client.ready:
            return {"ok": False, "error": "gztransport client not ready"}

        try:
            topic_def = topics.TOPIC_WORLDS
            # We need to make a service call or subscribe and wait for a message.
            # For now, stubbing.
            logger.warning("list_worlds: using stub, real subscription not implemented")
            return stub_list_worlds()

        except Exception as e:
            logger.error(f"Error listing worlds: {e}", exc_info=True)
            return {"ok": False, "error": str(e)}

    def list_models(self) -> list[dict[str, Any]]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_list_models()

        # This requires querying the state of the world, likely via a service call
        # or by maintaining state from pose updates.
        # For now, returning stub result.
        logger.warning("list_models: using stub, requires live implementation")
        return stub_list_models()

    def _handle_pose_updates(self, msg: Any) -> None:
        """Callback for processing pose updates."""
        # msg is expected to be gz.msgs.Pose_v
        if not isinstance(msg, Pose_v):
            logger.warning(f"Unexpected message type for pose updates: {type(msg)}")
            return

        for pose in msg.pose:
            if pose.id in self._current_models:
                self._current_models[pose.id]["pose"] = {
                    "name": pose.id,
                    "x": pose.position.x,
                    "y": pose.position.y,
                    "z": pose.position.z,
                    "yaw": pose.orientation.z,  # Assuming orientation.z for yaw
                }
            else:
                # New model detected, initialize its state
                self._current_models[pose.id] = {
                    "name": pose.id,
                    "type": "unknown",  # Type is not available from pose updates
                    "pose": {
                        "name": pose.id,
                        "x": pose.position.x,
                        "y": pose.position.y,
                        "z": pose.position.z,
                        "yaw": pose.orientation.z,
                    },
                }
        logger.debug(f"Processed {len(msg.pose)} pose updates.")

    def _ensure_pose_subscriber(self) -> bool:
        """Ensures the pose subscriber is active for the current world."""
        if not GZTRANSPORT_AVAILABLE or not self.client.ready:
            return False

        if not self.world:
            logger.warning("Cannot set up pose subscriber: world not defined.")
            return False

        if self._pose_subscriber is None or not self._pose_subscriber.is_valid():
            topic_def = topics.TOPIC_POSE_UPDATES
            try:
                self.pose_subscriber = self.client.subscribe(
                    topic_def,
                    self._handle_pose_updates,
                    name=self.world, # Interpolate world name into topic path
                )
                if self.pose_subscriber:
                    logger.info(f"Subscribed to pose updates for world: {self.world}")
                    self._pose_updates_callback_registered = True
                    return True
                else:
                    logger.warning("Failed to create pose subscriber.")
                    return False
            except Exception as e:
                logger.error(f"Failed to subscribe to pose updates: {e}")
                return False
        return True

    def snapshot(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_snapshot()

        # To get a full snapshot, we'd need to combine data from multiple topics/services:
        # - World info (time, paused state)
        # - Pose updates (current model poses)
        # - List models (if available via service)
        # This is complex and likely requires waiting for several async operations.
        # For now, stubbing.
        logger.warning("snapshot: using stub, requires live implementation")
        return stub_snapshot()

    def spawn(self, name: str, model_type: str, x: float, y: float, z: float, yaw: float = 0.0) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_spawn(name, model_type, x, y, z, yaw)

        # Implement using ServiceClient for /world/{name}/spawn service
        # Request payload needs to be an EntityFactory message
        request_data = {
            "name": name,
            "type": model_type,
            "pose": {"position": {"x": x, "y": y, "z": z}, "orientation": {"z": yaw}},
        }
        return self.client.call_service(topics.SVC_SPAWN, request_data, name=self.world)

    def delete(self, name: str) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_delete(name)

        request_data = {"name": name}
        return self.client.call_service(topics.SVC_REMOVE, request_data, name=self.world)

    def get_pose(self, name: str) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_get_pose(name)

        request_data = {"name": name}
        response = self.client.call_service(topics.SVC_POSE, request_data, name=self.world)

        if response["ok"] and "pose" in response:
            # Extract pose data from the response and format it
            pose_data = response["pose"]
            return {
                "ok": True,
                "name": name,
                "pose": {
                    "x": pose_data.get("position", {}).get("x", 0.0),
                    "y": pose_data.get("position", {}).get("y", 0.0),
                    "z": pose_data.get("position", {}).get("z", 0.0),
                    "yaw": pose_data.get("orientation", {}).get("z", 0.0),
                },
            }
        else:
            return {"ok": False, "error": response.get("error", "Unknown error")}

    def set_pose(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        yaw: float = 0.0,
        linear_velocity: dict[str, Any] | None = None,
        angular_velocity: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_set_pose(
                name, x, y, z, yaw, linear_velocity, angular_velocity
            )

        request_data = {
            "name": name,
            "pose": {"position": {"x": x, "y": y, "z": z}, "orientation": {"z": yaw}},
        }
        if linear_velocity:
            request_data["twist_linear_velocity"] = linear_velocity
        if angular_velocity:
            request_data["twist_angular_velocity"] = angular_velocity

        response = self.client.call_service(topics.SVC_POSE, request_data, name=self.world)
        # Assuming the /world/{name}/pose service can also handle setting poses
        # TODO: Verify this assumption or use a dedicated set_pose service if available
        return response

    def pause(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_pause()
        request_data = {"data": True}
        return self.client.call_service(topics.SVC_PAUSE, request_data, name=self.world)

    def unpause(self) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_unpause()
        request_data = {"data": False}
        return self.client.call_service(topics.SVC_PLAY, request_data, name=self.world)

    def step(self, steps: int = 1) -> dict[str, Any]:
        if not GZTRANSPORT_AVAILABLE:
            return stub_step(steps)
        request_data = {"data": steps}
        return self.client.call_service(topics.SVC_STEP, request_data, name=self.world)


# ─── CLI Integration ─────────────────────────────────────────────────────────


app = Typer(help="MCP server for Gazebo / gz-sim (mock + live bridge)")


@app.command()
def gazebo_mode(mode: Optional[str] = None):
    """Get or set Gazebo backend mode (mock|live|transport)."""
    if mode:
        set_mode(mode)
    b = get_backend() # type: ignore
    doctor_info = b.doctor()
    print(json.dumps({"mode": get_mode(), "backend": b.name, "doctor": doctor_info}, indent=2))


@app.command()
def gazebo_doctor():
    """Check mock/live/transport Gazebo connectivity."""
    print(json.dumps(get_backend().doctor(), indent=2))


@app.command()
def gazebo_seed_demo(profile: Optional[str] = None):
    """Reset the mock Gazebo shapes world (mock only)."""
    print(json.dumps(get_backend().seed_demo(profile=profile), indent=2))


@app.command()
def gazebo_world_info():
    """World name, pause state, sim time."""
    print(json.dumps(get_backend().world_info(), indent=2))


@app.command()
def gazebo_world_list():
    """List available worlds and identify the active world."""
    print(json.dumps(get_backend().list_worlds(), indent=2))


@app.command()
def gazebo_list_models():
    """List models in the current world."""
    print(json.dumps(get_backend().list_models(), indent=2))


@app.callback()
def main(ctx: typer.Context):
    if ctx.invoked_subcommand in ["doctor", "mode"]:
        # Avoid initializing the node for these commands unless necessary
        return
    # Initialize the backend based on the current mode
    get_backend() # This ensures the correct backend is instantiated

    # Connect the client if the mode is 'transport'
    if get_mode() == "transport":
        backend = get_backend() # type: ignore
        if hasattr(backend, "client") and backend.client:
            backend.client.connect() # type: ignore


@app.command(name="call")
def call_command(tool_name: str, **kwargs: Any):
    """Call a specific tool with arguments."""
    backend = get_backend() # type: ignore
    try:
        tool = getattr(backend, tool_name)
        result = tool(**kwargs)
        print(json.dumps(result, indent=2))
    except AttributeError:
        print(f"Error: Tool '{tool_name}' not found on backend.")
    except TypeError as e:
        print(f"Error: Invalid arguments for tool '{tool_name}': {e}")


if __name__ == "__main__":
    app()
