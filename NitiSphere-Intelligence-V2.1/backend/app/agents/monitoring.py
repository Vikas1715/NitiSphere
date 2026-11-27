"""Monitoring Agent: stage Monitoring."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='monitoring',
    name='Monitoring Agent',
    purpose='Track implementation and progress.',
    tier='light',
    query_terms='monitoring indicator data source collection frequency reporting',
    extra_guidance='',
    responsibilities=[
        'Identify monitoring indicators',
        'Suggest relevant data sources',
        'Define possible collection methods',
        'Suggest monitoring frequency',
        'Identify reporting requirements',
        'Connect indicators with the objectives'],
    sections=[
        SectionDef('framework', 'Monitoring framework', 'Overall approach to tracking implementation and progress.', None),
        SectionDef('indicators', 'Indicators', 'Indicators connected to objectives.', ['Indicator', 'Linked objective', 'Type (input/output/outcome)']),
        SectionDef('data_sources', 'Data sources', 'Possible data sources; only name sources that exist in the evidence or are generic.', None),
        SectionDef('collection_methods', 'Collection methods', 'Possible collection methods.', None),
        SectionDef('reporting', 'Suggested reporting frequency', 'Frequency and reporting requirements (indicative).', ['Indicator / report', 'Suggested frequency', 'Audience (role)'])],
)
