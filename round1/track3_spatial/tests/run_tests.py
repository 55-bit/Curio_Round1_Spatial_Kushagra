import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRACK = HERE.parent
sys.path.insert(0, str(TRACK / "starter"))

from world_model import WorldModel


def observation(t, location, pose=None, detections=None, exits=None, last_action=None, last_outcome=None):
    return {
        "t": t,
        "location_id": location,
        "pose": pose or {"x": 0.0, "y": 0.0, "heading": "N"},
        "detections": detections or [],
        "exits": exits or [],
        "last_action": last_action,
        "last_outcome": last_outcome,
    }


def detection(det_id, label, x=0.0, y=0.0, confidence=0.90, attributes=None, partially_visible=False, relations=None):
    import math
    distance = math.hypot(x, y)
    bearing = math.degrees(math.atan2(y, x))
    return {
        "det_id": det_id,
        "label": label,
        "confidence": confidence,
        "bearing_deg": bearing,
        "distance_m": distance,
        "partially_visible": partially_visible,
        "attributes": attributes or {},
        "relations": relations or [],
    }

'''
Logic:
Move a single red cup across 4 rooms (R0 -> R1 -> R2 -> R4) and verify it keeps one persistent ID ("cup_1") while recording every missing and moved step in history.
'''

def test_multi_room_relocation():
    wm = WorldModel()
    rooms = [
        ("R0", (0.0, 0.0)),
        ("R1", (0.0, 4.0)),
        ("R2", (4.0, 4.0)),
        ("R4", (4.0, 8.0)),
    ]
    step = 0
    for index, (room, pose) in enumerate(rooms):
        if index > 0:
            wm.update_world_model(observation(
                step,
                rooms[index - 1][0],
                {"x": rooms[index - 1][1][0], "y": rooms[index - 1][1][1], "heading": "N"},
                [],
            ))
            step += 1
        dets = [detection("d0", "cup", 0.2, 0.2, 0.95, {"color": "red"})]
        wm.update_world_model(observation(
            step,
            room,
            {"x": pose[0], "y": pose[1], "heading": "N"},
            dets,
        ))
        step += 1

    cup = wm.objects["cup_1"]
    missing_events = [event for event in cup["history"] if event["event"] == "missing"]
    moved_events = [event for event in cup["history"] if event["event"] == "moved"]
    passed = (
        len(wm.objects) == 1
        and cup["id"] == "cup_1"
        and cup["location"] == "R4"
        and len(missing_events) >= 3
        and len(moved_events) == 3
    )
    return passed, {
        "object_count": len(wm.objects),
        "cup_location": cup["location"],
        "missing_count": len(missing_events),
        "moved_count": len(moved_events),
    }

'''
Logic:
Place a red cup and a blue cup < 0.5m apart in the same room and verify color disambiguation keeps them as two distinct objects (cup_1 and cup_2).
'''

def test_colored_cups_close_together():
    wm = WorldModel()
    dets = [
        detection("d0", "cup", 0.1, 0.1, 0.95, {"color": "red"}),
        detection("d1", "cup", 0.5, 0.1, 0.95, {"color": "blue"}),
    ]
    wm.update_world_model(observation(0, "R1", {"x": 0.0, "y": 4.0, "heading": "N"}, dets))
    ids = sorted(wm.objects)
    passed = ids == ["cup_1", "cup_2"] and len(wm.objects) == 2
    return passed, {"object_ids": ids}

'''
Logic:
Observe an object in R1, revisit R1 without it (marking it "contradicted"/missing), then spot it in R2 and verify it recovers its original ID and "known" status instead of creating a duplicate.
'''

def test_missing_refound():
    wm = WorldModel()
    det = detection("d0", "cup", 0.1, 0.1, 0.95, {"color": "red"})
    wm.update_world_model(observation(0, "R1", {"x": 0.0, "y": 4.0, "heading": "N"}, [det]))
    wm.update_world_model(observation(1, "R1", {"x": 0.0, "y": 4.0, "heading": "N"}, []))
    wm.update_world_model(observation(2, "R2", {"x": 4.0, "y": 4.0, "heading": "E"}, [det]))
    cup = wm.objects["cup_1"]
    passed = (
        cup["id"] == "cup_1"
        and len(wm.objects) == 1
        and cup["status"] == "known"
        and cup["location"] == "R2"
        and any(event["event"] == "missing" for event in cup["history"])
        and any(event["event"] == "moved" for event in cup["history"])
    )
    return passed, {
        "object_count": len(wm.objects),
        "cup_status": cup["status"],
        "cup_location": cup["location"],
        "history": cup["history"],
    }

'''
Logic:
Re-observe the same stationary cup across 5 steps with realistic ±0.25m pose wobble (< 1.0m threshold) and verify it stays a single object rather than spawning duplicates.
'''

def test_odometry_noise():
    wm = WorldModel()
    wobble = [0.15, -0.20, 0.25, -0.15, 0.10]
    for index, offset in enumerate(wobble):
        det = detection("d0", "cup", offset, 0.0, 0.90, {"color": "red"})
        wm.update_world_model(observation(index, "R1", {"x": 0.0, "y": 4.0, "heading": "N"}, [det]))
    passed = len(wm.objects) == 1 and "cup_1" in wm.objects
    return passed, {"object_count": len(wm.objects), "object_ids": sorted(wm.objects)}

'''
Logic:
Test failed moves due to "door_locked" vs. "no_doorway" after initializing R0 at t=0, verifying locked doors become "blocked" while solid walls become "no_doorway" and are excluded from unverified_connections.
'''

def test_locked_vs_no_doorway():
    wm = WorldModel()
    wm.update_world_model(observation(
        0,
        "R0",
        {"x": 0.0, "y": 0.0, "heading": "N"},
        [],
        ["N", "E"],
        None,
        None,
    ))
    wm.update_world_model(observation(
        1,
        "R0",
        {"x": 0.0, "y": 0.0, "heading": "N"},
        [],
        ["N"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "N"},
        {"status": "failed", "reason": "door_locked"},
    ))
    wm.update_world_model(observation(
        2,
        "R0",
        {"x": 0.0, "y": 0.0, "heading": "N"},
        [],
        ["E"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "E"},
        {"status": "failed", "reason": "no_doorway"},
    ))
    north = wm.rooms["R0"]["exits"]["N"]
    east = wm.rooms["R0"]["exits"]["E"]
    unverified = wm.unverified_connections()
    passed = (
        north["status"] == "blocked"
        and east["status"] == "no_doorway"
        and not any(item["direction"] == "E" for item in unverified)
    )
    return passed, {
        "north_status": north["status"],
        "east_status": east["status"],
        "unverified": unverified,
    }

'''
Logic:
Flip a doorway repeatedly (unknown -> open -> blocked -> open -> blocked) and verify contradicted history entries and that reachable_rooms / shortest_known_route update dynamically when locked.
'''

def test_door_flips_and_routing():
    wm = WorldModel()
    wm.update_world_model(observation(
        0, "R0", {"x": 0.0, "y": 0.0, "heading": "N"}, [], ["E"],
    ))
    wm.update_world_model(observation(
        1, "R1", {"x": 4.0, "y": 0.0, "heading": "E"}, [], ["W"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "E"},
        {"status": "success"},
    ))

    wm.update_world_model(observation(
        2, "R1", {"x": 4.0, "y": 0.0, "heading": "W"}, [], ["W"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "W"},
        {"status": "failed", "reason": "door_locked"},
    ))
    wm.update_world_model(observation(
        3, "R0", {"x": 0.0, "y": 0.0, "heading": "W"}, [], ["E"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "W"},
        {"status": "success"},
    ))
    wm.update_world_model(observation(
        4, "R1", {"x": 4.0, "y": 0.0, "heading": "E"}, [], ["W"],
        {"action": "MOVE_TO_ADJACENT_LOCATION", "direction": "E"},
        {"status": "failed", "reason": "door_locked"},
    ))

    history = wm.rooms["R0"]["exits"]["E"]["history"]
    contradicted = [event for event in history if event["contradicted"]]
    reachable = wm.reachable_rooms("R0")
    route = wm.shortest_known_route("R0", "R1")
    passed = (
        wm.rooms["R0"]["exits"]["E"]["status"] == "blocked"
        and len(history) >= 4
        and len(contradicted) >= 2
        and "R1" not in reachable
        and route is None
    )
    return passed, {
        "history": history,
        "contradicted_count": len(contradicted),
        "reachable": reachable,
        "route": route,
    }
    
'''
Logic:
Verify a low-confidence noise detection (0.30, partially_visible=False) is filtered out while an occluded real object (0.40, partially_visible=True) is kept and prioritized for inspection.
'''

def test_false_positives_and_partial_visibility():
    wm = WorldModel()
    wm.update_world_model(observation(
        0,
        "R3",
        {"x": -4.0, "y": 4.0, "heading": "N"},
        [detection("d0", "noise", 0.2, 0.2, 0.30, {}, False)],
    ))
    wm.update_world_model(observation(
        1,
        "R3",
        {"x": -4.0, "y": 4.0, "heading": "N"},
        [detection("d0", "kettle", 0.2, 0.2, 0.40, {}, True)],
    ))
    promising = wm.promising_unexplored()
    kept = "kettle_1" in wm.objects
    object_count = len(wm.objects)
    passed = kept and object_count == 1 and any(item["type"] == "inspect_object" for item in promising)
    return passed, {
        "object_ids": sorted(wm.objects),
        "promising": promising,
    }

'''
Logic:
Compare object count accuracy on a 5-step noisy sequence (odometry wobble + false positives) with our < 1.0m matching and confidence filter enabled vs. raw frame-by-frame detections.
'''

def test_ablation():
    normal = WorldModel()
    expected = 1
    raw_frame_count = 0
    wobble = [0.15, -0.20, 0.25, -0.15, 0.10]
    for index, offset in enumerate(wobble):
        dets = [
            detection("d0", "cup", offset, 0.0, 0.90, {"color": "red"}),
            detection("d1", "noise", 0.2, 0.2, 0.30, {}, False),
        ]
        normal.update_world_model(observation(index, "R1", {"x": 0.0, "y": 4.0, "heading": "N"}, dets))
        raw_frame_count += len(dets)

    normal_count = len(normal.objects)
    normal_accuracy = max(0.0, 1.0 - abs(normal_count - expected) / expected)
    raw_count = raw_frame_count
    raw_accuracy = max(0.0, 1.0 - abs(raw_count - expected) / expected)
    passed = normal_accuracy > raw_accuracy and normal_count == expected
    return passed, {
        "normal_object_count": normal_count,
        "normal_accuracy": normal_accuracy,
        "raw_object_count": raw_count,
        "raw_accuracy": raw_accuracy,
    }


TESTS = [
    ("Multi-room object relocation chain", test_multi_room_relocation),
    ("Two colored cups close together", test_colored_cups_close_together),
    ("Missing contradicted then re-found", test_missing_refound),
    ("Odometry noise under 1m", test_odometry_noise),
    ("Locked door vs no doorway", test_locked_vs_no_doorway),
    ("Repeated door flips and routing", test_door_flips_and_routing),
    ("False positives vs partial visibility", test_false_positives_and_partial_visibility),
    ("Ablation noisy odometry and false positives", test_ablation),
]


def main():
    object_identity_total = 0
    object_identity_pass = 0
    door_state_total = 0
    door_state_pass = 0
    contradiction_total = 0
    contradiction_pass = 0
    passed_count = 0
    ablation = None

    for name, test in TESTS:
        try:
            passed, details = test()
        except Exception as error:
            passed = False
            details = {"error": str(error)}
        print(f"{name}: {'PASS' if passed else 'FAIL'}")
        print(details)

        if passed:
            passed_count += 1
        if name in (
            "Multi-room object relocation chain",
            "Two colored cups close together",
            "Missing contradicted then re-found",
            "Odometry noise under 1m",
        ):
            object_identity_total += 1
            if passed:
                object_identity_pass += 1
        if name in ("Locked door vs no doorway", "Repeated door flips and routing"):
            door_state_total += 1
            if passed:
                door_state_pass += 1
        if name in (
            "Multi-room object relocation chain",
            "Missing contradicted then re-found",
            "Repeated door flips and routing",
        ):
            contradiction_total += 1
            if passed:
                contradiction_pass += 1
        if name == "Ablation noisy odometry and false positives":
            ablation = details

    object_accuracy = object_identity_pass / object_identity_total if object_identity_total else 0.0
    door_accuracy = door_state_pass / door_state_total if door_state_total else 0.0
    contradiction_rate = contradiction_pass / contradiction_total if contradiction_total else 0.0

    print("Summary")
    print(f"Tests: {passed_count}/{len(TESTS)}")
    print(f"Object identity accuracy: {object_identity_pass}/{object_identity_total} ({object_identity_accuracy(object_accuracy)})")
    print(f"Door state accuracy: {door_state_pass}/{door_state_total} ({door_identity_accuracy(door_accuracy)})")
    print(f"Contradiction detection rate: {contradiction_pass}/{contradiction_total} ({contradiction_identity_accuracy(contradiction_rate)})")
    if ablation:
        print(
            "Ablation comparison: "
            f"normal={ablation['normal_accuracy']:.1%} "
            f"(objects={ablation['normal_object_count']}), "
            f"raw={ablation['raw_accuracy']:.1%} "
            f"(objects={ablation['raw_object_count']})"
        )


def object_identity_accuracy(value):
    return f"{value:.1%}"


def door_identity_accuracy(value):
    return f"{value:.1%}"


def contradiction_identity_accuracy(value):
    return f"{value:.1%}"


if __name__ == "__main__":
    main()
