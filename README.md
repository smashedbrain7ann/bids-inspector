# bids-inspector

Inspects image headers and selected metadata using model-directed local tools.

Initial research prototype for Pennsieve analytic workflows. Scope: 3D T1w, T2w and FLAIR NIfTI, with optional paired JSON. This is not a universal converter or a deidentification service. Unsupported imaging, missing evidence, source changes and invalid outputs stop processing. Model instructions cannot execute shell commands.

## Register this app

- GitHub owner: `smashedbrain7ann`; repository: `bids-inspector`.
- Branch: `main`; Docker build context: repository root; Dockerfile: `Dockerfile`.
- Container entrypoint is already set. Pennsieve supplies `INPUT_DIR` and `OUTPUT_DIR` as disjoint directories; output must be empty.
- Use an AI-enabled node for inspector, mapper, manager and recovery. These call the published `pennsieve-ai-utils==0.2.1` SDK via managed `reasoning` role. The platform supplies `LLM_GOVERNOR_FUNCTION_NAME` and execution identity. No personal OpenAI API key is used.
- Planner, executor and validator use deterministic tools; they do not need model access.
- `app.yml` is included and validated against Pennsieve app-deploy-service’s v1 JSON Schema. AI stages declare `runtime.llm: true`; all apps use standard container compute with optimization disabled. Hosted registration and execution still need verification in your workspace.
- Container build and live Pennsieve execution must still be verified on your workspace. Local Python handoff tests are separate evidence.

## Workflow

`data source → inspector → mapper → planner → executor → validator → output dataset`

For the optional final manager: set `BIDS_FINALIZE_OUTPUT=0` on **validator**, connect validator → manager → output dataset. Manager reruns official validation and independently reviews mappings. Ratings are qualitative evidence assurance, not calibrated probabilities. Unexecuted agents are marked not assessed.

Recovery is optional: set `BIDS_CONTINUE_ON_INVALID=1` on validator only for a dedicated recovery test, then connect recovery → planner → executor → validator. This is a bounded, explicitly wired second pass; automatic branching and loops are not assumed. Recovery rejects successful validation input. Do not send the intermediate validator output straight to the final dataset sink.

## Files and local run

`agent.py` contains this agent's role logic. `bids_shared/` is a versioned copy of shared tools so this repository runs independently; no sibling repository is needed. `main.py` implements the platform entrypoint.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
INPUT_DIR=/absolute/input OUTPUT_DIR=/absolute/empty-output .venv/bin/python main.py
.venv/bin/python -m unittest discover -s tests -v
```

Without Pennsieve managed credentials, AI stages stop with a configuration error. Tests may explicitly set both `BIDS_ENABLE_TEST_MODE=1` and `BIDS_TEST_DECISIONS_FILE=/absolute/fixture.json`. Never set these in a live run. Reports label simulated decisions.

All outputs are inside the named `OUTPUT_DIR/bundle/` port. Connect this **bundle** port to the next app’s **files** input, placed at the root of its INPUT_DIR. Intermediate output contains `source/`, `bids-state.json` and, after execution, `candidate/`. Final successful output contains `dataset/`, `bids-state.json`, and manager confidence report when enabled. The **dataset/** directory is the BIDS root; reports remain outside it. Failures exit nonzero and write a blocked state where possible. Invalid candidates are diagnostic artifacts, not successful BIDS exports.

Handoffs currently copy files: use small public datasets initially. Only linear inputs are supported; symlink-based merge inputs are rejected. Input metadata and paths are treated as untrusted data but can be sent to the managed model. Use public/deidentified test data and confirm institutional data rules before private data.

## Manifest references

Configuration follows [Pennsieve’s LLM example](https://github.com/Pennsieve/test-llm-probe/blob/main/app.yml), [port example](https://github.com/Pennsieve/test-ports-processor/blob/main/app.yml), and [deployment schema](https://github.com/Pennsieve/app-deploy-service/blob/2568d5da03bb55efa4576104e308ddb8f638ab64/lambda/service/manifestschema/app-manifest.v1.json). JSON syntax in app.yml is valid YAML. Resource values are initial test defaults, not measured production requirements.

## Project guides

- [Pennsieve setup](docs/PENNSIEVE-SETUP.md)
- [Meeting briefing and questions](docs/MEETING-BRIEF.md)
- [Actual validation evidence and limits](docs/VALIDATION.md)
