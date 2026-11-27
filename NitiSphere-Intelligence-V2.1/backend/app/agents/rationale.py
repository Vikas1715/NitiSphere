"""Rationale Agent: stage Rationale."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='rationale',
    name='Rationale Agent',
    purpose='Establish why an intervention may be needed.',
    tier='heavy',
    query_terms='problem causes scale stakeholders existing interventions gaps',
    extra_guidance='',
    responsibilities=[
        'Understand the policy/regulatory issue',
        'Identify nature and scale of the problem',
        'Examine underlying causes and contributing factors',
        'Identify affected stakeholders and groups',
        'Analyse supporting evidence',
        'Identify existing interventions and gaps where information is available',
        'Explain the rationale for possible intervention',
        'Flag insufficient or contradictory evidence'],
    sections=[
        SectionDef('problem_statement', 'Problem statement', 'A concise, evidence-based statement of the problem.', None),
        SectionDef('problem_analysis', 'Problem analysis', 'Nature and scale of the problem; existing interventions and gaps.', None),
        SectionDef('causes', 'Causes and contributing factors', 'Underlying causes and contributing factors.', None),
        SectionDef('stakeholders', 'Affected stakeholders', 'Affected stakeholders and groups; do not invent named organisations unless in the evidence.', ['Stakeholder / group', 'How affected', 'Source basis']),
        SectionDef('supporting_evidence', 'Evidence supporting intervention', 'Evidence for and against the need for intervention; flag contradictions.', None),
        SectionDef('information_gaps', 'Identified information gaps', 'Missing or weak evidence needed to complete the rationale.', None)],
)
