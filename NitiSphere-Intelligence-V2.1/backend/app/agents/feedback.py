"""Feedback Agent: stage Feedback."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='feedback',
    name='Feedback Agent',
    purpose='Convert findings into learning and improvements.',
    tier='light',
    query_terms='lessons learned implementation challenges improvement review',
    extra_guidance='',
    responsibilities=[
        'Consolidate findings from monitoring and evaluation',
        'Identify lessons learned',
        'Highlight implementation challenges',
        'Identify areas requiring improvement',
        'Suggest possible modifications',
        'Provide inputs for future policy/regulatory review'],
    sections=[
        SectionDef('summary', 'Feedback summary', 'Consolidated feedback loop; state clearly where monitoring/evaluation results do not yet exist.', None),
        SectionDef('lessons', 'Lessons learned', 'Lessons (or anticipated learning questions if no implementation data exists).', None),
        SectionDef('improvements', 'Improvement recommendations', 'Areas requiring improvement and possible modifications.', None),
        SectionDef('follow_up', 'Suggested follow-up actions', 'Follow-up actions and inputs for future review.', ['Action', 'Responsible role (indicative)', 'Timing (indicative)'])],
)
