"""Objective Agent: stage Objective."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='objective',
    name='Objective Agent',
    purpose='Define what the intervention should achieve.',
    tier='light',
    query_terms='objective outcome indicator target baseline',
    extra_guidance='',
    responsibilities=[
        'Develop clear and specific objectives',
        'Link objectives to the identified problem',
        'Identify expected outcomes',
        'Suggest measurable indicators',
        'Suggest potential targets only where sufficient evidence exists',
        'Identify assumptions and limitations'],
    sections=[
        SectionDef('objectives', 'Objectives', 'Clear, specific objectives each linked to the problem.', None),
        SectionDef('expected_outcomes', 'Expected outcomes', 'Expected outcomes of meeting the objectives.', None),
        SectionDef('outcome_indicators', 'Outcome indicators', 'Measurable outcome indicators.', ['Indicator', 'Linked objective', 'Baseline (if evidenced)', 'Notes']),
        SectionDef('targets', 'Potential targets and measurement approach', 'Targets only where evidence supports them; otherwise state they cannot yet be set.', None)],
)
