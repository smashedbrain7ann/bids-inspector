"""Standalone inspector agent for a Pennsieve app."""
from bids_shared.prompts import COMMON, INSPECT_SCHEMA, MAPPING_SCHEMA
from bids_shared.core import Planner, Executor, Validator

class InspectionAgent:
    def run(self, model, tools, emit, max_steps=8):
        summary = ''
        for step in range(max_steps):
            decision = model.decide('inspection_agent', COMMON + '''
Inspect the dataset through the inspect_files tool. Choose up to 32 inventory paths per call.
The tool reads image headers and selected paired acquisition metadata locally, not image voxels.
Inspect every nifti before finishing. You may also inspect relevant JSON metadata.
Do not re-inspect files already examined. Finish with a short account of dataset organization
and remaining uncertainty. file_ids must be empty when finishing.
''', {'inventory': tools.inventory(), 'examined': sorted(tools.examined),
      'facts': tools.facts, 'tool_errors': tools.errors}, INSPECT_SCHEMA)
            emit('inspection_agent', {'step': step + 1, 'decision': decision})
            if decision['action'] == 'finish':
                remaining = [f['path'] for f in tools.inventory()
                             if f['kind'] == 'nifti' and f['path'] not in tools.examined]
                if decision['file_ids'] or remaining:
                    raise ValueError('Inspection agent finished before inspecting every image')
                summary = decision['summary']
                break
            ids = decision['file_ids']
            if not ids or len(ids) > 32 or len(set(ids)) != len(ids):
                raise ValueError('Inspection requests must contain 1-32 unique paths')
            if any(i in tools.examined for i in ids):
                raise ValueError('Repeated inspection requested; stopping loop')
            for file_id in ids:
                facts = tools.inspect(file_id)
                emit('inspection_tool', {'file': file_id, 'fact_ids': list(facts)})
        else:
            raise ValueError('Inspection step budget exhausted')
        return summary
