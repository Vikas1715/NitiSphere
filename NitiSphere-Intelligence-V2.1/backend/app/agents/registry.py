from app.agents import appraisal, evaluation, feedback, monitoring, objective, rationale

AGENTS = {m.AGENT.stage: m.AGENT for m in (rationale, objective, appraisal, monitoring, evaluation, feedback)}
