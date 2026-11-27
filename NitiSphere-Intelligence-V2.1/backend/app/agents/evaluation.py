"""Evaluation Agent: stage Evaluation."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='evaluation',
    name='Evaluation Agent',
    purpose='Examine whether the intervention achieves its objectives.',
    tier='heavy',
    query_terms='evaluation outcome impact methodology data unintended',
    extra_guidance='Use Magenta Book evaluation principles as general methodological guidance only (basis=methodological_guidance).',
    responsibilities=[
        'Develop evaluation questions',
        'Suggest appropriate evaluation approaches',
        'Consider process and outcome evaluation',
        'Consider impact evaluation where feasible and justified',
        'Examine intended and unintended outcomes',
        'Identify data and methodology requirements',
        'Highlight evaluation limitations'],
    sections=[
        SectionDef('framework', 'Evaluation framework', 'Overall evaluation framework and approach.', None),
        SectionDef('questions', 'Evaluation questions', 'Process, outcome and (where justified) impact questions.', ['Question', 'Type', 'Linked objective']),
        SectionDef('methodology', 'Proposed methodology', 'Proposed methods, with feasibility and justification.', None),
        SectionDef('data_requirements', 'Data requirements', 'Data needed, availability and gaps.', None),
        SectionDef('outcome_impact', 'Outcome and impact assessment approach', 'How intended and unintended outcomes will be assessed; limitations.', None)],
)
