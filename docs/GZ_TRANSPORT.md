# Gazebo Transport Integration Design

**gz-transport** is the native Gazebo communication middleware providing
publish/subscribe (pub/sub) messaging and service discovery over TCP or IPC.
This document describes how `gazebo-mcp` integrates with `gz-transport` to
replace the simple HTTP bridge with full Gazebo-native connectivity.

---

## Why gz-transport?

| Capability | HTTP bridge | gz-transport |
|---|---|---|
| Real-time pose updates | Polling | Pub/sub subscriptions |
| Service calls | HTTP REST | Native gz-service |
| Model introspection | `/models` JSON | Topic traversal |
| ROS 2 interop | None | Built-in |
| Low latency | ~100 ms poll | < 5 ms |

---

## Architecture

```
gazebo-mcp (this repo)
  ├── backend/
  │   ├── live.py        ← existing HTTP bridge (keeps default)
  │   └── transport.py   ← NEW: gz-transport client stubs + integration
  └── transport/
      ├── __init__.py     ← public API exports
      ├── client.py       ← GzTransportClient wrapper
      ├── topics.py       ← topic registry and helpers
      └── stubs.py        ← interface stubs for unimplemented operations
```

The `TransportBackend` class in `transport/client.py` implements the same
`Backend` interface as `LiveBackend` but uses `gz-transport` instead of HTTP.

`MockBackend` remains the default for CI and offline use.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `GAZEBO_MCP_TRANSPORT_ADDR` | `localhost:19912` | gz-transport TCP address |
| `GAZEBO_MCP_TRANSPORT_NS` | `/gazebo` | gz-transport namespace |
| `GAZEBO_MCP_TRANSPORT_MODE` | `tcp` | Connection type (`tcp`, `ipc`, `uds`) |

---

## gz-transport Topics

The following topics are used by `TransportBackend`:

### Read-only status topics (subscribe)

| Topic | Type | Content |
|---|---|---|
| `/worlds` | `gz.msgs.Worlds` | List of available world names |
| `/world/{name}/info` | `gz.msgs.WorldStatistics` | sim time, paused state |
| `/world/{name}/pose_updates` | `gz.msgs.Pose_v` | All model pose updates |
| `/server_control话题` | `gz.msgs.ServerControl` | Server state changes |

### Service topics (request/response)

| Service | Request type | Response type |
|---|---|---|
| `/world/{name}/pose` | `gz.msgs.Pose` | Current model pose by name |
| `/world/{name}/spawn` | `gz.msgs.EntityFactory` | Spawn entity |
| `/world/{name}/remove` | `gz.msgs.Entity` | Remove entity by name |
| `/world/{name}/step` | `gz.msgs.WorldStepSize` | Step N physics iterations |
| `/world/{name}/pause` | `gz.msgs.Boolean` | Pause simulation |
| `/world/{name}/play` | `gz.msgs.Boolean` | Resume simulation |

---

## Stub Implementation

The stubs in `transport/stubs.py` provide `NotImplementedError` responses
for gz-transport operations that require a live Gazebo instance.
Each stub logs a `INFO` message and returns a structured error dict:

```python
def stub_spawn(...) -> dict[str, Any]:
    """Stub: requires live gz-transport connection."""
    return {
        "ok": False,
        "mode": "transport",
        "error": "gz-transport spawn requires live Gazebo instance",
        "topic": "/world/{name}/spawn",
        "impl_required": True,
    }
```

See `docs/STUBS.md` for the full stub registry.

---

## Switching to gz-transport

To use the transport backend instead of the HTTP bridge:

```bash
export GAZEBO_MCP_TRANSPORT_ADDR="localhost:19912"
export GAZEBO_MCP_MODE="transport"
gazebo-mcp doctor
```

Or via CLI:

```bash
gazebo-mcp call mode --json '{"mode": "transport"}'
```

---

## CI Behavior

- `TransportBackend` defaults to mock-stubs in CI (no Gazebo install).
- Set `GAZEBO_MCP_TRANSPORT_MODE=mock` to force stubs in CI.
- All stubs return `{"ok": false, "impl_required": true}` so tests never silently
  pass with invalid data.
- HTTP bridge (`LiveBackend`) remains the default `live` mode backend.

---

## Future Work

- [ ] Full `GzTransportClient` implementation using `gztransport` Python bindings
- [ ] Pose subscription loop for real-time model tracking
- [ ] ROS 2 bridge compatibility layer
- [ ] Entity factory service wrapper for spawn
- [ ] Integration test with live `gz-sim` instance

---

*Last updated: 2026-07-21*