# Track 3 (Spatial) Writeup

## 1. System Design
`WorldModel` maintains a persistent, two-level spatial scene graph from sequential `observation` dictionaries without ever reading hidden layout files:

- **Room & Doorway Graph (`self.rooms`):** Rooms are stored as nodes keyed by `location_id` with `(x, y)` coordinates. Doorways (`exits`) are bidirectional edges tracking physical `status` (`"unknown"`, `"open"`, `"blocked"`, `"no_doorway"`), uncertainty `belief_status` (`"known"`, `"inferred"`, `"unknown"`), `neighbor` / `inferred_neighbor`, `EXPLORE` `glimpses`, and full transition `history`. When a doorway flips `"open" <-> "blocked"`, `contradicted: True` is recorded in its history.
- **Object Identity, Coordinates & Relations (`self.objects`):** Relative camera detections `(bearing_deg, distance_m)` are projected into world `(x, y)` coordinates using `to_world_xy(pose, bearing_deg, distance_m)`. Low-confidence noise false positives (`partially_visible == False` and `confidence < 0.45`) are filtered out. Detections are matched to existing objects in the same room via `label`, compatible `color`, and `< 1.0m` Euclidean distance (absorbing `0.2m–0.5m` odometry wobble), and temporary detection relations (`"on"`, `"next_to"`) are mapped to permanent object IDs.
- **Dynamic Contradictions & Relocation:** When the robot revisits a room and a previously `"known"` object is absent, it is marked `"contradicted"` (`"missing"` in `history`) and its stale relations are cleared. When a matching `label` + `color` object appears in another room, it re-links to the missing object ID, restores `"known"`, and logs a `"moved"` event with `from_location`, `to_location`, and step `t`.
- **Spatial Queries & Curiosity:** Implements full BFS (`reachable_rooms`), early-exit BFS (`shortest_known_route`) strictly over `"open"` edges, bidirectional relation lookups (`relation_between`), attribute-filtered recency lookups (`last_seen`), 4-tier ranked exploration (`promising_unexplored`), and Pillow map rendering (`render_map`).

## 2. Results
### Main Replay (`observations.jsonl`, steps `t=0` to `t=22`)
All **8/8 demos** in `starter/run_demos.py` pass (`ok`):
- **Topological Map & Door Contradiction (`demo_1`, `demo_3`, `demo_5`):** Correctly reconstructs all 6 rooms (`R0`–`R5`), saves `EXPLORE` glimpses, and catches the `R5 <-> R4` doorway locking (`"open" -> "blocked"`, `contradicted: True`) at **`t=17`**.
- **Dynamic Routing (`demo_6`):** After `R5 <-> R4` locks, `shortest_known_route("R0", "R4")` automatically reroutes via `['R0', 'R1', 'R2', 'R4']`.
- **Object Relocation & Relations (`demo_2`, `demo_5`, `demo_6`):** Tracks `cup_1` (red cup) in `R4` (`"on"` `dining_table_1`, `"next_to"` `saucer_1` at `t=6–7`), flags it `"missing"` when `R4` is revisited at **`t=15`** (clearing its stale relation to `saucer_1`), and tracks its relocation to `R3` at **`t=19`** (`"on"` `counter_1`, `"next_to"` `kettle_1`).
- **Map Visualizations:** Generates `outputs/map_first_10.png` and `outputs/map_final.png` showing room grid topology, doorway states, true `(x, y)` object locations, and the `cup_1` movement vector from `R4` to `R3`.

### Custom Test Suite (`tests/run_tests.py`)
- **Overall Test Pass Rate:** **8/8 (100.0%)**
- **Object Identity Accuracy:** **4/4 (100.0%)** (multi-room relocation chain, close red/blue cup separation, missing-then-refound recovery, and `< 1.0m` odometry wobble)
- **Door State Accuracy:** **2/2 (100.0%)** (`door_locked` vs. `no_doorway`, repeated `open <-> blocked` flips + dynamic rerouting)
- **Contradiction Detection Rate:** **3/3 (100.0%)**

## 3. Ablation Study
In `test_ablation` (`tests/run_tests.py`), we ran a 5-step noisy sequence containing a stationary red cup with `±0.25m` odometry wobble alongside a `0.30`-confidence noise false positive per frame (ground truth = `1` object):
- **Full `WorldModel` (`< 1.0m` spatial matching + `< 0.45` false-positive filter enabled):** Tracked **1 object** → **100.0% object count accuracy**.
- **Ablated Baseline (spatial matching & confidence filter disabled; raw frame detections counted independently):** Produced **10 duplicate/phantom objects** → **0.0% object count accuracy**.

## 4. Three Failures / Limitations
1. **Label Jitter (`cup` <-> `mug`):** Under `FakeVision(noise="noisy")`, a `"cup"` has a 15% chance of temporarily flickering to `"mug"`. Because object matching enforces strict `obj["label"] == det["label"]`, a label flicker spawns a separate `mug_1` object instead of merging with `cup_1`.
2. **Tightly Clustered Identical Objects (`< 1.0m` apart):** If two objects share the exact same `label` and `color` and sit less than `1.0m` apart in the same room, the `1.0m` odometry-noise bubble merges them into a single object.
3. **Unobserved Target Rooms During Relocation:** When an object is removed from Room A (`"contradicted"` / `"missing"`), `WorldModel` knows it left Room A upon revisit, but cannot infer its new room until the robot physically visits Room B (unless glimpsed via `EXPLORE`).

## 5. What Next
- **Semantic Label Equivalence & Multi-Hypothesis Matching:** Add synonym/confusion groups (e.g., `{"cup", "mug"}`) and Hungarian / nearest-neighbor assignment across detections in a frame so label jitter and close same-color pairs are resolved cleanly.
- **Probabilistic Pose Filtering:** Replace the fixed `1.0m` matching radius with a Kalman-style running average of object `(x, y)` coordinates weighted by detection confidence to shrink position variance over repeated sightings.
- **Glimpse-to-Object Linking:** Cross-reference `EXPLORE` doorway glimpses (e.g., `glimpses: {"W": ["counter", "fridge"]}`) with `"inferred"` neighboring rooms so unvisited rooms already carry preliminary object hypotheses.
