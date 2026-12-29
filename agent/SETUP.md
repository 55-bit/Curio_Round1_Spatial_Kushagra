# Agent setup

## Tools
- Agent and model: GitHub Copilot (Agent mode, Copilot Fusion - mai-code-2-flash) and Google Gemini (for logic design & verification)
- Editor and extensions: Visual Studio Code (with GitHub Copilot Chat and Python extensions)
- Python version: Python 3.14.4 (WSL Ubuntu)

## Recreate the environment
Exact commands, from a fresh clone:

```bash
python3 -m pip install -r requirements.txt
cd round1/track3_spatial
python3 starter/run_demos.py
python3 tests/run_tests.py
```

## Agent instructions and config
List every system instruction, rules file and config file the agent used, with its path.
Keep each file where the agent reads it.

| file | what it tells the agent |
|---|---|
| `docs/interface_contract.md` | Defines required `WorldModel` methods (`update_world_model`, `get_spatial_context`, `get_map`), coordinate conventions, action/outcome schemas, and uncertainty labels (`known`, `unknown`, `inferred`, `contradicted`). |
| `round1/track3_spatial/starter/world_model.py` | Starter template, `to_world_xy` helper, object schema format, and inline `# Logic:` comment blocks specifying exact step-by-step logic per function. |
| `round1/track3_spatial/starter/run_demos.py` | Defines the 8 required demonstration queries and output JSON formats. |

## Logs
Export the raw, unedited chat logs or execution traces from every session into `agent/logs/`.
Keep failed attempts. Replace API keys, tokens and personal details with `[REDACTED]`.

- `agent/logs/2026-12-27_28_copilot_spatial.json`
- `agent/logs/2026-12-27_29_gemini_logic.md`

## Screen recording
https://drive.google.com/drive/folders/1vb2gHpP2BOSP-xcnesfEZQMcd9LU_6o0?usp=sharing