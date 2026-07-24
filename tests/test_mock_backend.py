from gazebo_mcp.backend import get_backend
from gazebo_mcp.backend.mock import MockBackend
from gazebo_mcp.config import set_mode


def test_seed_and_models():
    b = MockBackend()
    s = b.seed_demo()
    assert s["ok"] is True
    assert s["profile"] == "default"
    models = b.list_models()
    assert any(m["name"] == "box_1" for m in models)
    assert b.doctor()["ok"] is True


def test_world_list_marks_active_fixture():
    b = MockBackend()
    worlds = b.list_worlds()

    assert worlds["ok"] is True
    assert worlds["current_world"] == "shapes_demo"
    assert {world["name"] for world in worlds["worlds"]} == {
        "shapes_demo",
        "fleet_demo",
    }
    assert next(world for world in worlds["worlds"] if world["active"])["name"] == "shapes_demo"

    b.seed_demo(profile="fleet")
    fleet = b.list_worlds()
    assert fleet["current_world"] == "fleet_demo"
    assert next(world for world in fleet["worlds"] if world["active"])["profile"] == "fleet"


def test_fleet_seed_profile():
    b = MockBackend()
    s = b.seed_demo(profile="fleet")
    assert s["ok"] is True
    assert s["profile"] == "fleet"
    models = b.list_models()
    names = {m["name"] for m in models}
    assert {"ground_plane", "robot_0", "robot_1", "robot_2"}.issubset(names)
    poses = [next(m for m in models if m["name"] == f"robot_{i}")["pose"] for i in range(3)]
    assert len({(p["x"], p["y"], p["yaw"]) for p in poses}) == 3
    assert all(next(m for m in models if m["name"] == f"robot_{i}")["type"] == "robot" for i in range(3))
    assert b.world_info()["world"] == "fleet_demo"


def test_spawn_pose_step():
    b = MockBackend()
    b.seed_demo()
    sp = b.spawn("robot_1", "urdf", 0.0, 0.0, 0.1)
    assert sp["ok"] is True
    pose = b.set_pose("robot_1", 1.0, 2.0, 0.1, 0.5)
    assert pose["pose"]["x"] == 1.0
    st = b.step(5)
    assert st["steps"] == 5
    assert b.delete("robot_1")["ok"] is True


def test_set_pose_tracks_twist_metadata():
    b = MockBackend()
    b.seed_demo()
    result = b.set_pose(
        "box_1",
        1.0,
        2.0,
        0.5,
        0.25,
        linear_velocity={"x": 0.2, "y": 0.0, "z": 0.0},
        angular_velocity={"x": 0.0, "y": 0.0, "z": 0.1},
    )

    assert result["ok"] is True
    assert result["twist"]["linear"]["x"] == 0.2
    pose = b.get_pose("box_1")
    assert pose["twist"]["angular"]["z"] == 0.1
    box = next(m for m in b.list_models() if m["name"] == "box_1")
    assert box["twist"]["linear"]["x"] == 0.2


def test_get_backend_mock():
    set_mode("mock")
    assert get_backend().name == "mock"

def test_state_consistency_after_spawn_delete():
    """Test that state is consistent across tools after spawn/delete."""
    b = MockBackend()
    
    # Initial state
    assert b.doctor()["ok"] is True
    assert b.doctor()["model_count"] == 3
    assert b.world_info()["model_count"] == 3
    assert b.snapshot()["model_count"] == 3
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    # Both worlds should show appropriate model counts
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    # When in shapes_demo world, shapes_demo shows current count, fleet shows default
    assert w_shapes["model_count"] == 3
    assert w_fleet["model_count"] == 4
    
    # Spawn a model
    spawn_result = b.spawn("test_model", "box", 1.0, 2.0, 0.5)
    assert spawn_result["ok"] is True
    assert b.doctor()["model_count"] == 4
    assert b.world_info()["model_count"] == 4
    assert b.snapshot()["model_count"] == 4
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    assert w_shapes["model_count"] == 4  # updated
    assert w_fleet["model_count"] == 4   # unchanged (fleet default)
    
    # Delete the model
    delete_result = b.delete("test_model")
    assert delete_result["ok"] is True
    assert b.doctor()["model_count"] == 3
    assert b.world_info()["model_count"] == 3
    assert b.snapshot()["model_count"] == 3
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    assert w_shapes["model_count"] == 3  # back to 3
    assert w_fleet["model_count"] == 4   # fleet default unchanged

def test_spawn_delete_in_fleet_world():
    """Test spawn/delete consistency in fleet world."""
    b = MockBackend()
    b.seed_demo(profile="fleet")  # Start with fleet world
    
    # Initial fleet state: 4 models
    assert b.doctor()["model_count"] == 4
    assert b.world_info()["model_count"] == 4
    assert b.snapshot()["model_count"] == 4
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    assert w_shapes["model_count"] == 3   # shapes default
    assert w_fleet["model_count"] == 4    # current count
    
    # Spawn in fleet world
    spawn_result = b.spawn("fleet_test", "sphere", 0.0, 0.0, 0.5)
    assert spawn_result["ok"] is True
    assert b.doctor()["model_count"] == 5
    assert b.world_info()["model_count"] == 5
    assert b.snapshot()["model_count"] == 5
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    assert w_shapes["model_count"] == 3   # shapes default unchanged
    assert w_fleet["model_count"] == 5    # updated
    
    # Delete in fleet world
    delete_result = b.delete("fleet_test")
    assert delete_result["ok"] is True
    assert b.doctor()["model_count"] == 4
    assert b.world_info()["model_count"] == 4
    assert b.snapshot()["model_count"] == 4
    worlds = b.list_worlds()
    assert worlds["ok"] is True
    w_shapes = next(w for w in worlds["worlds"] if w["name"] == "shapes_demo")
    w_fleet = next(w for w in worlds["worlds"] if w["name"] == "fleet_demo")
    assert w_shapes["model_count"] == 3   # shapes default
    assert w_fleet["model_count"] == 4    # back to fleet count
