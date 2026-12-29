# Round 1 Submission — Track 3: Spatial (`WorldModel`)

- **Screen Recording (Walkthrough & Demos):** https://drive.google.com/drive/folders/1vb2gHpP2BOSP-xcnesfEZQMcd9LU_6o0?usp=sharing
- **Technical Writeup & Results:** `writeup.md`
- **Map Visualizations:** `round1/track3_spatial/outputs/map_first_10.png` and `round1/track3_spatial/outputs/map_final.png`

## Run Commands
From a fresh clone of the repository:

```bash
python3 -m pip install -r requirements.txt
cd round1/track3_spatial
python3 starter/run_demos.py
python3 tests/run_tests.py
```

- `python3 starter/run_demos.py` replays `observations.jsonl` (`t=0` to `t=22`), writes all 8 `outputs/demo_*.json` files (`ok`), and saves `outputs/map_first_10.png` and `outputs/map_final.png`.
- `python3 tests/run_tests.py` runs 8 custom scenarios + ablation study (`8/8` passing, `100.0%` object/door/contradiction accuracy).

## Round 1 submission checklist
- [x] Code, inputs and `outputs/demo_*.json` (plus `map_first_10.png` and `map_final.png`)
- [x] `tests/`: your own scenarios and the script that computes your numbers (`round1/track3_spatial/tests/run_tests.py`)
- [x] `README.md` with run commands and a link to your screen recording
- [x] `writeup.md`: design, results, ablation, three failures, what next (`writeup.md`)
- [x] `DEVLOG.md` and `DECISIONS.md`
- [x] `agent/SETUP.md`, `agent/logs/`, and the agent's instruction and config files
- [x] `AI_USE.md`

---

# Curio recruitment kit

Everything you need for Round 1. Needs Python 3.10+ and Pillow only. The tasks PDF has the full brief.

```bash
python -m pip install -r requirements.txt   # Pillow; add networkx yourself if you want it
python smoke_test.py                         # checks the kit runs on your machine
python run_agent.py --agent example_agents/keyboard_agent.py   # play the practice house yourself
python run_agent.py --agent example_agents/random_agent.py     # a random baseline
```

## What is here

| path | for |
|---|---|
| `docs/interface_contract.md` | The formats every component shares. **Read this first.** |
| `round1/track1_memory/` | `prior_experiences.json`, two current-run logs, `test_situations.json`, `starter/` |
| `round1/track2_decision/` | `scenarios.json` (7 required + 4 stretch), `prior_experiences.json`, `starter/` |
| `round1/track3_spatial/` | `observations.jsonl` (23 observations from a hidden house) + images, `starter/` |
| `round1/common/` | Standard demo output format used by every `starter/run_demos.py` |
| `curio_env/` | The simulated house world and fake vision. Optional in Round 1, handy for extra tests. |
| `layouts/practice.json` | A practice house for the simulator. |
| `run_agent.py` | Runs any agent and writes `runs/<name>/log.jsonl`, images and evidence. |
| `AI_USE_TEMPLATE.md`, `DEVLOG_TEMPLATE.md`, `DECISIONS_TEMPLATE.md`, `agent/` | Templates for the Round 1 submission. |

**Don't read `layouts/*.json` from your agent.** That is the hidden map. Your agent may only use what
`env.reset()`, `env.step()` and `FakeVision.detect()` return.

## Round 1 starters
```bash
cd round1/track3_spatial && python3 starter/run_demos.py    # writes outputs/demo_*.json
```
Every demo starts as `not_implemented`. Make them all `ok`.

## Track 3 data, quick look
```python
import json
obs = [json.loads(l) for l in open("round1/track3_spatial/observations.jsonl")]
print(obs[0]["location_id"], obs[0]["pose"], [d["label"] for d in obs[0]["detections"]])
```
Things change during the sequence. Notice them.
