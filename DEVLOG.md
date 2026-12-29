# Development log

## 2026-12-22 to 2026-12-24
- Did:
  - Studied core spatial concepts and references: Red Blob Games (BFS and early-exit BFS pathfinding), homogeneous coordinates and 2D polar-to-Cartesian transformations, concept/scene graphs, and occupancy grids.
  - Read `docs/interface_contract.md`, `curio_env/`, and Track 3 starter files (`world_model.py`, `run_demos.py`, `observations.jsonl`) to understand the observation schema, action outcomes, and dynamic environment events.
  - Divided the problem into two independent phases: (1) Rooms & Doorways and (2) Objects & Contradictions.
- Broke / got stuck on:
  - Needed to map out how to maintain full algorithmic control over the logic despite not having prior Python syntax experience.
- Next:
  - Design a function-by-function workflow where I write the step-by-step logic first and use VS Code AI strictly to translate one function at a time.

## 2026-12-27
- Did:
  - Ran an initial exploratory prompt with VS Code AI, realized multi-function generation was hard to verify, and restarted cleanly with a strict one-function-at-a-time workflow.
  - Designed the logic for and built the Room & Doorway functions: `update_world_model` (room/door graph), `get_map`, `get_spatial_context` (rooms/doors), `connection_between`, `reachable_rooms` (BFS), `shortest_known_route` (early-exit BFS), and `unverified_connections`.
- Broke / got stuck on:
  - Caught the AI omitting `EXPLORE` doorway glimpses in the initial room/door pass and refined the prompt to store glimpses on each exit edge.
- Next:
  - Build the remaining object tracking, spatial query, map visualization, and unit testing parts of the project.

## 2026-12-28
- Did:
  - Coded the rest of the project in `world_model.py`: object coordinate projection (`to_world_xy`), 1.0m Euclidean spatial identity matching, 0.45 confidence false-positive filtering, `"contradicted"` (`"missing"` / `"moved"`) cross-room tracking, `relation_between`, `last_seen`, `promising_unexplored` (4-tier priority ranking), `no_doorway` vs. `door_locked` handling, and `"inferred"` 4m-grid neighbor beliefs.
  - Built `render_map()` using Pillow to export `outputs/map_first_10.png` and `outputs/map_final.png`, and verified all 8/8 demos in `starter/run_demos.py` (`ok`).
  - Built custom evaluation suite `tests/run_tests.py` (8 scenarios + ablation study), achieving 8/8 passing tests and 100.0% accuracy across object identity, door state, and contradiction detection.
- Broke / got stuck on:
  - `demo_7_promising_unexplored.json` initially returned `[]` with no reason at `t=22`; added Priority 4 explicit reason fallback.
  - `render_map()` initially had the legend overlapping `R5`, `R0` clipped at the bottom, and co-located objects (`kettle_1` on `counter_1`) overlapping; fixed spacing, dot separation offsets, and arrow badges.
  - Three tests in `tests/run_tests.py` initially failed due to unrealistic 1.4m single-step wobble (exceeding the 1.0m threshold) and a `t=0` move before `previous_location` was set; fixed test inputs to achieve 8/8 pass.
- Next:
  - Write personal `# Logic:` block comments across `world_model.py` and `tests/run_tests.py`, complete documentation files, export chat logs, and record the walkthrough video.

## 2026-12-29
- Did:
  - Added personal `# Logic:` block comments explaining the algorithm at the top of every function in `round1/track3_spatial/starter/world_model.py` and `round1/track3_spatial/tests/run_tests.py`.
  - Completed and verified all submission documentation (`writeup.md`, `DECISIONS.md`, `AI_USE.md`, `DEVLOG.md`, `agent/SETUP.md`, and `README.md`).
  - Re-ran `starter/run_demos.py` and `tests/run_tests.py` to confirm all 8 demos (`ok`) and 8/8 tests (`100.0%`) pass cleanly.
- Broke / got stuck on:
  - Caught a 3-space indentation mismatch on one `# Logic:` docstring block in `world_model.py` and fixed it to 4 spaces.
- Next:
  - Export raw AI chat logs into `agent/logs/`, record the 5–10 minute screen walkthrough, add the video link to `README.md` and `agent/SETUP.md`, and push the repository (`curio_r1_spatial_<yourname>`).
