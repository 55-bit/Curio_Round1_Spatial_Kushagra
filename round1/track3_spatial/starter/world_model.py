"""Track 3 starter. Coordinate maths and replay are done. The world model is yours.

Keep update_world_model / get_spatial_context / get_map for Round 2.
Store each object with separate identity, location, state and relations, e.g.
    {"id": "cup_A", "label": "cup", "location": "R4", "xy": [4.1, 8.8],
     "state": {"partially_visible": False, "attributes": {"color": "red"}},
     "relations": [("next_to", "saucer_B")], "last_seen_step": 7,
     "status": "known", "history": [...]}
"""
import math
import copy
from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HEADING_DEG = {"N": 90.0, "E": 0.0, "S": -90.0, "W": 180.0}


def to_world_xy(pose, bearing_deg, distance_m):
    """Detection (relative to the agent) -> world x, y in metres. North = +y, bearing positive = left."""
    a = math.radians(HEADING_DEG[pose["heading"]] + bearing_deg)
    return pose["x"] + distance_m * math.cos(a), pose["y"] + distance_m * math.sin(a)


class WorldModel:
    def __init__(self):
        self.snapshots = {}  # step -> copy of get_map(), handy for before/after demos
        self.rooms = {}
        self.objects = {}
        self.previous_location = None
        self.t = 0

    # ---------------------------------------------------------- Round 2 API
    ''' 
    Logic:
    Breaking the problem into 2 parts:
    1. Rooms and Doors : We take the rooms as nodes (check each room-ID each time we visit and add new unique ID if it is not in our list) and doors/exits as edges and initialize each as "unknown". On MOVE_TO_ADJACENT_LOCATION, mark both sides of the doorway "open" on success, or "blocked" (door_locked) / "no_doorway" (solid wall) on failure, depending on interpretation. History of each exits previous state is to be remembered along with time at which it was observed in it's previous state and time at which it is now in it's new state.
    2. Objects : Convert the robot's pose, bearing_deg, and distance_m into world (x, y) coordinates using to_world_xy(pose, bearing_deg, distance_m). Check label, color and <1m distance, if all are same then it is the same object, update x,y, confidence, history and "visible". Filter out low-confidence noise (< 0.45 when not partially_visible). If a known object disappears when revisiting its room, mark it "contradicted" and clear stale relations i.e. relations with things that are no longer there; if a matching object appears in another room, link it as "moved" and update active "on"/"next_to" relations. Remember histroy of object throughout this process.
    '''
    def update_world_model(self, observation):
        location_id = observation["location_id"]
        pose = observation.get("pose", {})
        t = observation.get("t", observation.get("step", 0))
        self.t = t

        if location_id not in self.rooms:
            xy = [pose.get("x", 0.0), pose.get("y", 0.0)]
            self.rooms[location_id] = {
                "xy": xy,
                "pose": xy,
                "exits": {},
            }

        room = self.rooms[location_id]

        exits = []
        for exit_info in observation.get("exits", []):
            if isinstance(exit_info, dict):
                direction = exit_info.get("direction")
            else:
                direction = exit_info
            if direction is not None:
                exits.append(direction)

        opposite = {"N": "S", "S": "N", "E": "W", "W": "E"}

        for direction in exits:
            if direction not in room["exits"]:
                room["exits"][direction] = {
                    "status": "unknown",
                    "neighbor": None,
                    "inferred_neighbor": None,
                    "belief_status": "unknown",
                    "glimpses": [],
                    "history": [],
                }

        def set_status(room_id, direction, new_status, reason=None):
            if room_id not in self.rooms:
                return
            room_exits = self.rooms[room_id]["exits"]
            if direction not in room_exits:
                room_exits[direction] = {
                    "status": "unknown",
                    "neighbor": None,
                    "inferred_neighbor": None,
                    "belief_status": "unknown",
                    "glimpses": [],
                    "history": [],
                }

            edge = room_exits[direction]
            old_status = edge["status"]
            if old_status == new_status:
                return

            edge["status"] = new_status
            if new_status in ("open", "blocked", "no_doorway"):
                edge["belief_status"] = "known"
            history_entry = {
                "old": old_status,
                "new": new_status,
                "t": t,
                "contradicted": (old_status == "open" and new_status == "blocked") or (old_status == "blocked" and new_status == "open"),
            }
            if reason is not None:
                history_entry["reason"] = reason
            edge["history"].append(history_entry)

        last_action = observation.get("last_action")
        last_outcome = observation.get("last_outcome")

        if isinstance(last_action, dict) and last_action.get("action") == "MOVE_TO_ADJACENT_LOCATION":
            direction = last_action.get("direction")
            status = last_outcome.get("status") if isinstance(last_outcome, dict) else None

            if direction in opposite and status == "success" and self.previous_location is not None:
                previous_room = self.previous_location
                set_status(previous_room, direction, "open")
                set_status(location_id, opposite.get(direction), "open")

                if direction in self.rooms[previous_room]["exits"]:
                    self.rooms[previous_room]["exits"][direction]["neighbor"] = location_id
                reverse_direction = opposite.get(direction)
                if reverse_direction in self.rooms[location_id]["exits"]:
                    self.rooms[location_id]["exits"][reverse_direction]["neighbor"] = previous_room

            elif direction in opposite and status == "failed" and self.previous_location is not None:
                reason = last_outcome.get("reason") if isinstance(last_outcome, dict) else None
                failed_status = "no_doorway" if reason == "no_doorway" else "blocked"
                set_status(self.previous_location, direction, failed_status, reason=reason)

                previous_exits = self.rooms[self.previous_location]["exits"]
                previous_edge = previous_exits.get(direction)
                neighbor = previous_edge.get("neighbor") if previous_edge else None
                if neighbor is not None:
                    set_status(neighbor, opposite.get(direction), failed_status, reason=reason)

        if isinstance(last_action, dict) and last_action.get("action") == "EXPLORE":
            if isinstance(last_outcome, dict) and "glimpses" in last_outcome:
                for direction, items in last_outcome["glimpses"].items():
                    if direction in room["exits"]:
                        room["exits"][direction]["glimpses"] = list(items)

        det_to_object = {}
        matched_object_ids = set()

        def color_matches(obj, det):
            obj_color = obj["state"]["attributes"].get("color")
            det_color = det.get("attributes", {}).get("color")
            if obj_color is not None and det_color is not None:
                return obj_color == det_color
            return True

        def update_matched_object(obj, det, xy):
            obj["xy"] = xy
            obj["confidence"] = det.get("confidence")
            obj["state"] = {
                "partially_visible": det.get("partially_visible", False),
                "attributes": dict(det.get("attributes", {})),
            }
            obj["last_seen_step"] = t
            obj["status"] = "known"

        for det in observation.get("detections", []):
            if det.get("partially_visible", False) is False and det.get("confidence", 1.0) < 0.45:
                continue
            label = det["label"]
            xy = list(to_world_xy(pose, det["bearing_deg"], det["distance_m"]))
            matched = None

            for obj_id, obj in self.objects.items():
                if obj["location"] != location_id or obj["label"] != label:
                    continue
                if not color_matches(obj, det):
                    continue
                distance = math.hypot(obj["xy"][0] - xy[0], obj["xy"][1] - xy[1])
                if distance < 1.0:
                    matched = obj
                    matched_id = obj_id
                    break

            if matched is None:
                for obj_id, obj in self.objects.items():
                    if obj["status"] != "contradicted" or obj["location"] == location_id:
                        continue
                    if obj["label"] != label or not color_matches(obj, det):
                        continue

                    old_location = obj["location"]
                    matched = obj
                    matched_id = obj_id
                    obj["location"] = location_id
                    obj["status"] = "known"
                    obj["history"].append({
                        "event": "moved",
                        "from_location": old_location,
                        "to_location": location_id,
                        "t": t,
                    })
                    break

            if matched is None:
                same_label_count = sum(1 for obj in self.objects.values() if obj["label"] == label)
                matched_id = f"{label}_{same_label_count + 1}"
                matched = {
                    "id": matched_id,
                    "label": label,
                    "location": location_id,
                    "xy": xy,
                    "confidence": det.get("confidence"),
                    "state": {
                        "partially_visible": det.get("partially_visible", False),
                        "attributes": dict(det.get("attributes", {})),
                    },
                    "relations": [],
                    "last_seen_step": t,
                    "status": "known",
                    "history": [{
                        "event": "seen",
                        "location": location_id,
                        "xy": xy,
                        "t": t,
                    }],
                }
                self.objects[matched_id] = matched
            else:
                update_matched_object(matched, det, xy)

            matched["relations"] = []
            matched_object_ids.add(matched_id)
            det_to_object[det["det_id"]] = matched_id

        for det in observation.get("detections", []):
            permanent_id = det_to_object.get(det["det_id"])
            if permanent_id is None:
                continue
            relations = []
            for relation in det.get("relations", []):
                relation_type = relation.get("type")
                target_id = det_to_object.get(relation.get("target"))
                if relation_type is not None and target_id is not None:
                    relations.append((relation_type, target_id))
            self.objects[permanent_id]["relations"] = relations

        for obj_id, obj in self.objects.items():
            if obj["location"] == location_id and obj["status"] == "known" and obj_id not in matched_object_ids:
                obj["status"] = "contradicted"
                obj["relations"] = []
                obj["history"].append({
                    "event": "missing",
                    "location": location_id,
                    "last_seen_step": obj["last_seen_step"],
                    "t": t,
                })

        opposite = {"N": "S", "S": "N", "E": "W", "W": "E"}
        offsets = {"N": (0.0, 4.0), "E": (4.0, 0.0), "S": (0.0, -4.0), "W": (-4.0, 0.0)}
        room_ids = list(self.rooms)
        for room_id in room_ids:
            room_xy = self.rooms[room_id]["xy"]
            for direction, offset in offsets.items():
                reverse_direction = opposite[direction]
                target_id = None
                for candidate_id in room_ids:
                    if candidate_id == room_id:
                        continue
                    candidate_xy = self.rooms[candidate_id]["xy"]
                    dx = candidate_xy[0] - room_xy[0]
                    dy = candidate_xy[1] - room_xy[1]
                    if abs(dx - offset[0]) <= 1.0 and abs(dy - offset[1]) <= 1.0:
                        target_id = candidate_id
                        break
                if target_id is None:
                    continue

                edge = self.rooms[room_id]["exits"].get(direction)
                reverse_edge = self.rooms[target_id]["exits"].get(reverse_direction)
                if edge is not None and reverse_edge is not None and edge["neighbor"] is None and reverse_edge["neighbor"] is None:
                    edge["inferred_neighbor"] = target_id
                    reverse_edge["inferred_neighbor"] = room_id
                    edge["belief_status"] = "inferred"
                    reverse_edge["belief_status"] = "inferred"

        for room in self.rooms.values():
            for edge in room["exits"].values():
                if edge["status"] in ("open", "blocked", "no_doorway"):
                    edge["belief_status"] = "known"
                elif edge["status"] == "unknown" and (edge["glimpses"] or edge["inferred_neighbor"] is not None):
                    edge["belief_status"] = "inferred"
                else:
                    edge["belief_status"] = "unknown"

        self.previous_location = location_id

    '''
    Logic:
    Look up the requested room node and separate its exits into known neighbours (open/blocked with history) and unknown exits (with glimpses). Collect data od all objects in the room and there relation with respect to one another, given the objects are "known".
    '''
    def get_spatial_context(self, location):
        if location not in self.rooms:
            return {
                "location": location,
                "neighbours": [],
                "unknown_exits": [],
                "objects": [],
                "relations": [],
            }

        neighbours = []
        unknown_exits = []
        for direction, edge in self.rooms[location]["exits"].items():
            if edge["neighbor"] is not None and edge["status"] in ("open", "blocked"):
                neighbours.append({
                    "direction": direction,
                    "room": edge["neighbor"],
                    "status": edge["status"],
                    "history": edge["history"],
                })
            elif edge["status"] == "unknown":
                unknown_exits.append({
                    "direction": direction,
                    "status": "unknown",
                    "glimpses": edge["glimpses"],
                })

        objects = []
        relations = []
        for obj in self.objects.values():
            if obj["location"] == location and obj["status"] in ("known", "contradicted"):
                objects.append(copy.deepcopy(obj))
                if obj["status"] == "known":
                    for rel_type, target_id in obj["relations"]:
                        target = self.objects.get(target_id)
                        if target is not None and target["status"] == "known":
                            relations.append({
                                "subject": obj["id"],
                                "relation": rel_type,
                                "target": target_id,
                                "location": location,
                                "step": obj["last_seen_step"],
                                "status": "known",
                            })

        return {
            "location": location,
            "neighbours": neighbours,
            "unknown_exits": unknown_exits,
            "objects": objects,
            "relations": relations,
        }
    '''
    Logic:
    We need to return a dictionary, a list of all rooms, their doors/exits and their histories and also objects coordinates, status, histories and distances with respect to the room.
    '''
    def get_map(self):
        return copy.deepcopy({
            "rooms": self.rooms,
            "objects": self.objects,
        })

    '''
    Logic:
    Snap visited rooms onto a 4m grid (inverting y so North is up) and draw doorways using distinct styles: solid green (open), solid red + X (blocked), dashed grey (inferred), and dotted grey (unknown). Plot each object at its true (x, y) offset inside its room (nudging co-located dots so none overlap) and draw labeled purple arrows for object relocations up to target_step.
    '''

    def render_map(self, out_path, upto_step=None):
        target_step = self.t if upto_step is None else upto_step
        width, height = 1250, 1050
        room_size = 180
        room_half = room_size // 2
        image = Image.new("RGB", (width, height), "#F4F6F8")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=14)
            small_font = ImageFont.load_default(size=12)
        except TypeError:
            font = ImageFont.load_default()
            small_font = font

        if not self.rooms:
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            image.save(out_path)
            return

        grid_rooms = {
            room_id: (
                round(room["xy"][0] / 4.0) * 4.0,
                round(room["xy"][1] / 4.0) * 4.0,
            )
            for room_id, room in self.rooms.items()
        }
        xs = [xy[0] for xy in grid_rooms.values()]
        ys = [xy[1] for xy in grid_rooms.values()]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(4.0, max_x - min_x)
        span_y = max(4.0, max_y - min_y)
        grid_spacing = 260

        room_centers = {}
        for room_id, room in self.rooms.items():
            grid_x, grid_y = grid_rooms[room_id]
            center_x = width // 2 + (grid_x - (min_x + max_x) / 2) / 4.0 * grid_spacing
            top = 180
            bottom = height - 130
            if span_y:
                center_y = top + room_half + (max_y - grid_y) / span_y * (bottom - top - room_size)
            else:
                center_y = (top + bottom) // 2
            room_centers[room_id] = (int(center_x), int(center_y))

        legend_items = [
            ("open", "#22A047", "solid"),
            ("blocked", "#D93025", "blocked"),
            ("inferred", "#7F8C8D", "dashed"),
            ("unknown", "#BDC3C7", "dotted"),
            ("moved", "#6C5CE7", "arrow"),
        ]
        draw.rectangle((0, 0, width, 120), fill="#FFFFFF")
        draw.line((0, 119, width, 119), fill="#D5D9DE", width=1)
        draw.text((24, 18), "Legend", fill="#222222", font=font)
        item_width = width // len(legend_items)
        for index, (label, color, style) in enumerate(legend_items):
            x = 24 + index * item_width
            y = 72
            if style == "dashed":
                for dx in range(0, 50, 12):
                    draw.line((x + dx, y, x + min(dx + 7, 50), y), fill=color, width=4)
            elif style == "dotted":
                for dx in range(5, 51, 10):
                    draw.ellipse((x + dx - 2, y - 2, x + dx + 2, y + 2), fill=color)
            elif style == "blocked":
                draw.line((x, y, x + 50, y), fill=color, width=5)
                mx = x + 25
                draw.line((mx - 6, y - 6, mx + 6, y + 6), fill=color, width=3)
                draw.line((mx - 6, y + 6, mx + 6, y - 6), fill=color, width=3)
            elif style == "arrow":
                draw.line((x, y, x + 38, y), fill=color, width=5)
                draw.polygon([(x + 50, y), (x + 38, y - 7), (x + 38, y + 7)], fill=color)
            else:
                draw.line((x, y, x + 50, y), fill=color, width=5)
            draw.text((x, y + 12), label, fill="#222222", font=small_font)

        for room_id, room in self.rooms.items():
            cx, cy = room_centers[room_id]
            for direction, edge in room["exits"].items():
                neighbor = edge["neighbor"]
                status = edge["status"]
                start = None
                end = None
                if neighbor is not None and neighbor in room_centers:
                    nx, ny = room_centers[neighbor]
                    dx, dy = nx - cx, ny - cy
                    length = math.hypot(dx, dy)
                    if length:
                        ux, uy = dx / length, dy / length
                        tx = room_half / abs(ux) if abs(ux) else room_half
                        ty = room_half / abs(uy) if abs(uy) else room_half
                        distance = min(tx, ty)
                        start = (int(cx + ux * distance), int(cy + uy * distance))
                        end = (int(nx - ux * distance), int(ny - uy * distance))

                if status == "open" and start is not None and end is not None:
                    draw.line([start, end], fill="#22A047", width=5)
                elif status == "blocked" and start is not None and end is not None:
                    draw.line([start, end], fill="#D93025", width=5)
                    mx = (start[0] + end[0]) // 2
                    my = (start[1] + end[1]) // 2
                    draw.line((mx - 7, my - 7, mx + 7, my + 7), fill="#D93025", width=4)
                    draw.line((mx - 7, my + 7, mx + 7, my - 7), fill="#D93025", width=4)
                elif status == "unknown" and edge.get("belief_status") == "inferred":
                    vectors = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
                    vx, vy = vectors.get(direction, (0, 0))
                    x1 = int(cx + vx * room_half)
                    y1 = int(cy + vy * room_half)
                    x2 = int(cx + vx * (room_half + 35))
                    y2 = int(cy + vy * (room_half + 35))
                    dx, dy = x2 - x1, y2 - y1
                    for i in range(5):
                        if i % 2 == 0:
                            a = i / 5
                            b = min(1.0, (i + 0.5) / 5)
                            draw.line(
                                ((int(x1 + dx * a), int(y1 + dy * a)),
                                 (int(x1 + dx * b), int(y1 + dy * b))),
                                fill="#7F8C8D",
                                width=4,
                            )
                elif status == "unknown":
                    vectors = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
                    vx, vy = vectors.get(direction, (0, 0))
                    x = cx + vx * room_half
                    y = cy + vy * room_half
                    for i in range(1, 5):
                        px = int(x + vx * i * 9)
                        py = int(y + vy * i * 9)
                        draw.ellipse((px - 2, py - 2, px + 2, py + 2), fill="#BDC3C7")

        for room_id, (cx, cy) in room_centers.items():
            left = cx - room_half
            top = cy - room_half
            right = cx + room_half
            bottom = cy + room_half
            draw.rounded_rectangle(
                (left, top, right, bottom),
                radius=12,
                fill="#FFFFFF",
                outline="#222222",
                width=3,
            )
            title_bottom = top + 42
            draw.rectangle((left + 2, top + 2, right - 2, title_bottom), fill="#2C3E50")
            draw.line((left, top, left, bottom), fill="#222222", width=3)
            draw.line((right, top, right, bottom), fill="#222222", width=3)
            draw.line((left, top, right, top), fill="#222222", width=3)
            draw.line((left, bottom, right, bottom), fill="#222222", width=3)
            title_box = draw.textbbox((0, 0), room_id, font=font)
            title_width = title_box[2] - title_box[0]
            draw.text(
                (cx - title_width // 2, top + 12),
                room_id,
                fill="#FFFFFF",
                font=font,
                stroke_width=1,
                stroke_fill="#FFFFFF",
            )

            gx, gy = grid_rooms[room_id]
            interior_left = left + 14
            interior_right = right - 14
            interior_top = title_bottom + 14
            interior_bottom = bottom - 14
            label_positions = []
            dot_positions = []
            for obj in self.objects.values():
                if obj["location"] != room_id:
                    continue
                moved_before_target = False
                for event in obj["history"]:
                    if event.get("event") == "moved" and event.get("t", 10 ** 9) <= target_step:
                        moved_before_target = event.get("to_location") != room_id
                if moved_before_target:
                    continue
                dx = max(-1.7, min(1.7, obj["xy"][0] - gx))
                dy = max(-1.7, min(1.7, obj["xy"][1] - gy))
                px = int(interior_left + ((dx + 1.7) / 3.4) * (interior_right - interior_left))
                py = int(interior_bottom - ((dy + 1.7) / 3.4) * (interior_bottom - interior_top))
                for dot_px, dot_py in dot_positions:
                    if abs(px - dot_px) < 12 and abs(py - dot_py) < 12:
                        px += 10
                        py -= 6
                px = max(interior_left + 5, min(interior_right - 5, px))
                py = max(interior_top + 5, min(interior_bottom - 5, py))
                dot_positions.append((px, py))
                color = obj["state"]["attributes"].get("color")
                text = obj["id"]
                if color:
                    text += f" ({color})"
                if obj["status"] == "contradicted":
                    text += " (missing)"
                dot_color = "#777777" if obj["status"] == "contradicted" else "#4A90E2"
                if color:
                    named_colors = {
                        "red": "#D93025",
                        "green": "#22A047",
                        "blue": "#4A90E2",
                        "yellow": "#F4C542",
                        "white": "#AAB2BD",
                        "black": "#222222",
                    }
                    dot_color = named_colors.get(str(color).lower(), "#4A90E2")
                draw.ellipse((px - 5, py - 5, px + 5, py + 5), fill=dot_color, outline="#222222")

                lx = px + 8
                ly = py - 5
                for other_px, other_py in label_positions:
                    if abs(ly - other_py) < 16:
                        ly += 14
                ly = max(interior_top, min(bottom - 12, ly))
                text_width = draw.textbbox((0, 0), text, font=small_font)[2]
                lx = max(interior_left, min(right - text_width - 12, lx))
                draw.text(
                    (lx, ly),
                    text,
                    fill="#777777" if obj["status"] == "contradicted" else "#222222",
                    font=small_font,
                )
                label_positions.append((lx, ly))

        for obj in self.objects.values():
            for event in obj["history"]:
                if event.get("event") != "moved" or event.get("t", 10 ** 9) > target_step:
                    continue
                from_id = event.get("from_location")
                to_id = event.get("to_location")
                if from_id not in room_centers or to_id not in room_centers:
                    continue
                sx, sy = room_centers[from_id]
                tx, ty = room_centers[to_id]
                dx, dy = tx - sx, ty - sy
                length = math.hypot(dx, dy)
                if not length:
                    continue
                ux, uy = dx / length, dy / length
                from_tx = room_half / abs(ux) if abs(ux) else room_half
                from_ty = room_half / abs(uy) if abs(uy) else room_half
                from_distance = min(from_tx, from_ty)
                to_tx = room_half / abs(ux) if abs(ux) else room_half
                to_ty = room_half / abs(uy) if abs(uy) else room_half
                to_distance = min(to_tx, to_ty)
                start = (int(sx + ux * from_distance), int(sy + uy * from_distance))
                head = (int(tx - ux * to_distance), int(ty - uy * to_distance))
                draw.line([start, head], fill="#6C5CE7", width=5)
                px, py = -uy, ux
                base = (head[0] - ux * 18, head[1] - uy * 18)
                left_point = (base[0] + px * 10, base[1] + py * 10)
                right_point = (base[0] - px * 10, base[1] - py * 10)
                draw.polygon([head, left_point, right_point], fill="#6C5CE7")
                midpoint = ((start[0] + head[0]) // 2, (start[1] + head[1]) // 2)
                label = f"{obj['id']} moved"
                text_x = midpoint[0] + 6
                text_y = midpoint[1] - 16
                text_box = draw.textbbox((text_x, text_y), label, font=small_font)
                draw.rounded_rectangle(
                    (text_box[0] - 4, text_box[1] - 3, text_box[2] + 4, text_box[3] + 3),
                    radius=5,
                    fill="#FFFFFF",
                    outline="#D5D9DE",
                    width=1,
                )
                draw.text((text_x, text_y), label, fill="#6C5CE7", font=small_font)

        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        image.save(out_path)

    # ---------------------------------------------------------- reasoning queries

    '''
    Logic:
    We will interpret objects and relations using nodes and edges, analogous to our rooms and door. Objects will be either "next to" or "on" one another, which may change based on where the object is moved later on. Relations are bidirectional/exist in pairs A->B and B->A.
    '''

    def relation_between(self, obj_a, obj_b):
        objects_a = [
            obj for obj in self.objects.values()
            if obj["status"] == "known" and (obj["id"] == obj_a or obj["label"] == obj_a)
        ]
        objects_b = [
            obj for obj in self.objects.values()
            if obj["status"] == "known" and (obj["id"] == obj_b or obj["label"] == obj_b)
        ]

        matches = []
        seen = set()

        for a in objects_a:
            for b in objects_b:
                for rel_type, target_id in a["relations"]:
                    if target_id == b["id"]:
                        match = {
                            "subject": a["id"],
                            "relation": rel_type,
                            "target": b["id"],
                            "location": a["location"],
                            "step": a["last_seen_step"],
                            "status": "known",
                        }
                        key = (
                            match["subject"],
                            match["relation"],
                            match["target"],
                            match["location"],
                            match["step"],
                            match["status"],
                        )
                        if key not in seen:
                            seen.add(key)
                            matches.append(match)

                for rel_type, target_id in b["relations"]:
                    if target_id == a["id"]:
                        match = {
                            "subject": b["id"],
                            "relation": rel_type,
                            "target": a["id"],
                            "location": b["location"],
                            "step": b["last_seen_step"],
                            "status": "known",
                        }
                        key = (
                            match["subject"],
                            match["relation"],
                            match["target"],
                            match["location"],
                            match["step"],
                            match["status"],
                        )
                        if key not in seen:
                            seen.add(key)
                            matches.append(match)

        return matches

    '''
    Logic:
    we just check if they are neighbours, i.e. edge connecting nodes of both rooms, and if the edge connecting them has status open, blocked or unknown, always remember the history.
    '''
    def connection_between(self, room_a, room_b):
        if room_a not in self.rooms or room_b not in self.rooms:
            return None

        for direction, edge in self.rooms[room_a]["exits"].items():
            if edge["neighbor"] == room_b:
                return {
                    "room_a": room_a,
                    "room_b": room_b,
                    "direction": direction,
                    "status": edge["status"],
                    "history": edge["history"],
                }
        return None

    '''
    Logic: 
    Run BFS from starting node to the entire map and check if target rooms is reachable from there or not, return all possible paths to reach. Also do no cross blocked, locked and unknown exits/edges.
    '''
    def reachable_rooms(self, start):
        if start not in self.rooms:
            return []

        visited = {start}
        queue = deque([start])

        while queue:
            room_id = queue.popleft()
            for edge in self.rooms[room_id]["exits"].values():
                neighbor = edge["neighbor"]
                if edge["status"] == "open" and neighbor is not None and neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        return sorted(visited)

    '''
    Logic: 
    Start an early-exit BFS from the starting room and return the shortest path(s).  Also do no cross blocked, locked and unknown exits/edges.
    '''
    def shortest_known_route(self, room_a, room_b):
        if room_a not in self.rooms or room_b not in self.rooms:
            return None

        if room_a == room_b:
            return [room_a]

        queue = deque([room_a])
        came_from = {room_a: None}

        while queue:
            room_id = queue.popleft()
            for edge in self.rooms[room_id]["exits"].values():
                neighbor = edge["neighbor"]
                if edge["status"] != "open" or neighbor is None or neighbor in came_from:
                    continue

                came_from[neighbor] = room_id
                if neighbor == room_b:
                    route = [room_b]
                    current = room_b
                    while came_from[current] is not None:
                        current = came_from[current]
                        route.append(current)
                    route.reverse()
                    return route

                queue.append(neighbor)

        return None

    '''
    Logic:
    We go through every room and every exit and return list of all the "unknown" status exits.
    '''
    def unverified_connections(self):
        unverified = []
        for room_id, room in self.rooms.items():
            for direction, edge in room["exits"].items():
                if edge["status"] == "unknown":
                    unverified.append({
                        "room": room_id,
                        "direction": direction,
                        "status": "unknown",
                        "glimpses": edge["glimpses"],
                    })
        return unverified

    '''
    Logic:
    Filter tracked objects by matching label and nested state attributes (e.g., color="red"), select the most recent sighting and return its location, xy, confidence, status, and history.
    '''

    def last_seen(self, label, **attributes):
        matches = []
        for obj in self.objects.values():
            if obj["label"] != label:
                continue
            if all(obj["state"]["attributes"].get(key) == val for key, val in attributes.items()):
                matches.append(obj)

        if not matches:
            return None

        obj = max(matches, key=lambda item: item["last_seen_step"])
        return {
            "id": obj["id"],
            "label": obj["label"],
            "attributes": obj["state"]["attributes"],
            "location": obj["location"],
            "xy": obj["xy"],
            "last_seen_step": obj["last_seen_step"],
            "confidence": obj["confidence"],
            "status": obj["status"],
            "history": obj["history"],
        }

    '''
    Logic:
    Rank next exploration targets by priority: 
    (1) unknown exits with non-empty glimpses.
    (2) unknown exits with no glimpses yet. 
    (3) known partially_visible objects needing inspection.
    (4) an explicit "none" entry with a reason when all doors are explored and no items need inspection.

    Provide reason for all choices made.
    '''

    def promising_unexplored(self):
        priority_one = []
        priority_two = []

        for room_id, room in self.rooms.items():
            for direction, edge in room["exits"].items():
                if edge["status"] != "unknown":
                    continue
                glimpses = list(edge["glimpses"])
                if glimpses:
                    priority_one.append({
                        "priority": 1,
                        "type": "unexplored_exit",
                        "room": room_id,
                        "direction": direction,
                        "glimpses": glimpses,
                        "reason": f"Unexplored {direction} exit from {room_id} with glimpsed items: {', '.join(glimpses)}",
                    })
                else:
                    priority_two.append({
                        "priority": 2,
                        "type": "unexplored_exit",
                        "room": room_id,
                        "direction": direction,
                        "glimpses": [],
                        "reason": f"Unexplored {direction} exit from {room_id} with no glimpse data yet",
                    })

        results = priority_one + priority_two
        if not results:
            for obj in self.objects.values():
                if obj["status"] == "known" and obj["state"].get("partially_visible") is True:
                    results.append({
                        "priority": 3,
                        "type": "inspect_object",
                        "room": obj["location"],
                        "object_id": obj["id"],
                        "label": obj["label"],
                        "reason": f"All doorways explored; {obj['id']} ({obj['label']}) in {obj['location']} is partially visible and needs inspection",
                    })

        if not results:
            return [{
                "priority": 4,
                "type": "none",
                "reason": "All doorways have been explored and no partially visible objects remain to inspect",
            }]

        return sorted(results, key=lambda item: item["priority"])
