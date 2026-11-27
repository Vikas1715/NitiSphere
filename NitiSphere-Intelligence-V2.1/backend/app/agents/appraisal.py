"""Appraisal Agent: stage Appraisal."""
from app.agents.base import SectionDef, StageAgent

AGENT = StageAgent(
    stage='appraisal',
    name='Appraisal Agent',
    purpose='Examine and compare possible intervention options.',
    tier='heavy',
    query_terms='options cost benefit impact risk regulatory alternative',
    extra_guidance='Use Green Book appraisal principles as general methodological guidance only (basis=methodological_guidance). Always include the status quo option.',
    responsibilities=[
        'Identify potential regulatory options',
        'Identify non-regulatory alternatives',
        'Consider the status quo / no-intervention option',
        'Compare options',
        'Assess potential costs and benefits',
        'Examine economic, social, environmental and stakeholder impacts as relevant',
        'Identify risks, trade-offs and assumptions',
        'Explain limitations of the evidence'],
    sections=[
        SectionDef('options', 'Options assessment', 'List options including status quo, regulatory and non-regulatory alternatives.', ['Option', 'Type', 'Description', 'Evidence basis']),
        SectionDef('comparison', 'Comparative analysis', 'Compare options against the objectives.', ['Option', 'Effectiveness', 'Feasibility', 'Key caveats']),
        SectionDef('costs_benefits', 'Cost and benefit considerations', 'Qualitative and (only where evidenced) quantitative costs and benefits.', None),
        SectionDef('impacts', 'Impact assessment', 'Economic, social, environmental and stakeholder impacts as relevant.', None),
        SectionDef('risks', 'Risks and trade-offs', 'Risks, trade-offs and assumptions.', None),
        SectionDef('preferred_option', 'Preferred-option considerations', 'Considerations pointing towards an option, with justification and caveats. Do not claim it is definitively best.', None)],
)
