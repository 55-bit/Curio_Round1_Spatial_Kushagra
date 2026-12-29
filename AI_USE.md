# AI use

AI use is required in Round 1. Build your track with an AI coding agent. We judge how well you
directed and checked it, not whether it wrote the code. Your raw logs, agent instructions and
setup go in `agent/` (see `agent/SETUP_TEMPLATE.md`). This page is the short summary.

| agent and model | what you used it for | which files / parts |
|---|---|---|
| GitHub Copilot (Agent mode, Copilot Fusion - mai-code-2-flash) | Translating my step-by-step plain-English/C-style logic into Python syntax, generating the Pillow map renderer, and building the unit test script | `round1/track3_spatial/starter/world_model.py`, `round1/track3_spatial/starter/run_demos.py`, `round1/track3_spatial/tests/run_tests.py` |
| Google Gemini | Understanding Python data structures, verifying my spatial/graph logic and edge cases function-by-function, and reviewing test outputs | Logic verification & documentation structure (`world_model.py`, `tests/run_tests.py`, `agent/SETUP.md`, `AI_USE.md`) |

**How you split the work before handing it to the agent:**
Because I know mathematics and basic C logic rather than Python syntax, I separated the architecture into two major phases before prompting: (1) Rooms & Doorways (graph nodes, bidirectional doorway edges, state history, and BFS/early-exit BFS routing) and (2) Objects & Contradictions (polar-to-world coordinate conversion, spatial identity matching, relation mapping, and missing/relocated object tracking). Instead of letting the AI solve the problem at once, I designed the logic for each function one by one and had the AI write only that function's Python implementation while leaving a `# Logic:` placeholder at the top for my own comments.

**One thing the agent got wrong, and how you caught it:**
1. *Missing `EXPLORE` glimpses & `no_doorway` handling:* In the first room/door pass, the AI ignored `last_outcome["glimpses"]` and treated `no_doorway` wall collisions identically to `door_locked` (`blocked`). I caught both after inspecting `docs/interface_contract.md` and directed updates to store glimpses per exit and mark solid walls as `"no_doorway"`.
2. *Silent empty output in Demo 7 (`promising_unexplored`):* When checking `outputs/demo_7_promising_unexplored.json`, I noticed it returned `[]` with no explanation once all rooms were explored; I directed a Priority 4 fallback (`type: "none"`) with an explicit reason.
3. *Map rendering overlaps & unrealistic test inputs:* In `render_map`, I caught the legend covering `R5` and co-located objects (`kettle_1` on `counter_1`) overlapping, and in `tests/run_tests.py` I caught 3 false test failures caused by the AI writing `1.4m` single-step wobble (`> 1.0m` threshold) and testing a move at `t=0` before `previous_location` existed.

**One part you wrote or rewrote fully yourself, and why:**
I designed the complete step-by-step algorithmic logic for every method in `WorldModel` and every test case in `tests/run_tests.py`, and wrote all inline `# Logic:` block comments at the top of each function myself so the reasoning remains transparent, auditable, and strictly mine.

**If you used a mock instead of a real model (Decision track), say which behaviour you tested without one:**
N/A (Submitted Track 3: Spatial).
