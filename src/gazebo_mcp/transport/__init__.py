"""
Gazebo gz-transport integration stubs and documentation.

This package provides:
- ``GzTransportClient`` — gz-transport native client wrapper (stub impl)
- ``TransportBackend``  — backend using gz-transport (stubs + partial integration)
- Topic registry and helpers in ``topics``
- Stub implementations in ``stubs``

Use ``GAZEBO_MCP_MODE=transport`` to activate this backend.

See :doc:`../docs/GZ_TRANSPORT` for the full design document.
"""

from __future__ import annotations

from gazebo_mcp.transport.client import GzTransportClient, TransportBackend

__all__ = [
    "GzTransportClient",
    "TransportBackend",
]