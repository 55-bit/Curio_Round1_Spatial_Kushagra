# Decisions

## Splitting the world model into two phases (Rooms/Doors vs. Objects)
- Chose: Building and verifying the topological room-and-doorway graph (`update_world_model`, `get_map`, `get_spatial_context`, and BFS routing) completely before adding object coordinate math, identity matching, and relocation tracking.
- Why: Validating room connectivity and doorway state changes independently ensured navigation was bug-free before introducing noisy polar-to-world object math.
- Considered and rejected: Generating the entire `WorldModel` in a single prompt, because multi-part bugs across rooms and objects would be harder to isolate and verify.

## Two-level scene graph representation
- Chose: Storing rooms (`self.rooms`) as graph nodes with bidirectional doorway edges (`status`, `belief_status`, `neighbor`, `inferred_neighbor`, `glimpses`, `history`), and storing objects (`self.objects`) as persistent nodes linked to their room and to other objects via active `"on"` and `"next_to"` relation edges.
- Why: Satisfies `docs/interface_contract.md` and lets Round 2 Memory and Decision agents query either room-level routes or object-level context without recomputing geometry.
- Considered and rejected: Storing raw per-step detection lists without persistent object IDs, because `det_id` resets every frame and cannot track moved or missing objects.

## Separating `door_locked` (`"blocked"`) from `no_doorway`
- Chose: Checking `last_outcome["reason"]` on failed moves so `"no_doorway"` sets `status = "no_doorway"` while `"door_locked"` sets `status = "blocked"` (and flagging `"contradicted": True` whenever a door flips `"open" <-> "blocked"`).
- Why: A solid wall (`no_doorway`) should never appear in `unverified_connections()` or `promising_unexplored()`, whereas a locked door (`blocked`) is a real doorway that can unlock later (such as `R5 <-> R4` locking at `t=17`).
- Considered and rejected: Marking all failed movement attempts as `"blocked"`, which conflated solid walls with locked doors.

## Geometric & glimpse-based `"inferred"` door beliefs
- Chose: Assigning `belief_status = "inferred"` to `"unknown"` exits that have non-empty `EXPLORE` glimpses or sit `4.0m ± 1.0m` apart along `N/E/S/W` facing an unlinked exit in another visited room (`inferred_neighbor`).
- Why: Deduces that unwalked opposite exits (like `R1 -> N` and `R5 -> S`) are two sides of the same physical doorway without falsely marking them `"open"`.
- Considered and rejected: Leaving all unwalked exits as `"unknown"`, which ignored available `EXPLORE` glimpse evidence and grid geometry.

## Strict `"open"`-only BFS and early-exit BFS routing
- Chose: Full BFS for `reachable_rooms(start)` and early-exit BFS with `came_from` pointers for `shortest_known_route(room_a, room_b)`, traversing only edges with `status == "open"`.
- Why: Guarantees Round 2 agents never attempt to route through `"blocked"`, `"no_doorway"`, or `"unknown"` exits, automatically rerouting `R0 -> R4` via `['R0', 'R1', 'R2', 'R4']` after `R5 <-> R4` locks.
- Considered and rejected: Traversing `"unknown"` or `"inferred"` edges in shortest-path queries, which risks sending the agent into locked or unverified doors.

## `1.0m` Euclidean matching threshold and `< 0.45` false-positive filter
- Chose: Converting camera `(bearing_deg, distance_m)` + robot `pose` to world `(x, y)` via `to_world_xy`, matching same-room detections by `label`, compatible `color`, and `< 1.0m` distance, and filtering out detections with `partially_visible == False` and `confidence < 0.45`.
- Why: Absorbs `0.2m–0.5m` odometry wobble on stationary objects while keeping distinct objects separated, and prevents 1-step noise false positives from polluting `self.objects` (while keeping occluded real items with `partially_visible == True`).
- Considered and rejected: Exact `(x, y)` matching (`0.0m` tolerance) and keeping all raw detections, which drops noisy object-count accuracy from `100.0%` to `0.0%` in our ablation test.

## Cross-room relocation tracking via `"contradicted"` (`"missing"`) state
- Chose: Marking a `"known"` object `"contradicted"` (`"missing"` in `history`) and clearing its stale `relations` if it is absent when its room is revisited, then re-linking it (`"moved"` in `history`) if a matching `label` + `color` object appears in another room.
- Why: Accurately tracks dynamic object relocations (such as `cup_1` disappearing from `R4` at `t=15` and reappearing in `R3` at `t=19`) without losing prior history or leaving stale `"next_to"` relations active.
- Considered and rejected: Creating a brand-new object ID on relocation, which breaks continuous object identity across steps.

## 4-tier curiosity priority ranking with explicit empty-state reason
- Chose: Ranking `promising_unexplored()` into (1) `"unknown"` exits with `glimpses`, (2) `"unknown"` exits without glimpses, (3) `partially_visible` objects needing `INSPECT`, and (4) an explicit `type: "none"` item with a `reason` string when exploration is complete.
- Why: Ensures downstream agents always receive a clear explanation even when no unexplored exits remain at the end of an episode.
- Considered and rejected: Returning an empty list `[]` with no explanation when all doors are explored.
