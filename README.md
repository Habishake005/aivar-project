# Action Guardrail

Action Guardrail is a production-grade governance layer for AI agents. It addresses the gap described in the problem statement: text-focused guardrails can approve clean LLM output even when the resulting agent action would perform a dangerous operation, so this project will evaluate actions immediately before tools execute.

## Six-module build plan

- [x] Module 1: Foundation and data layer
- [ ] Module 2: Policy engine
- [ ] Module 3: Agent action integration
- [ ] Module 4: Business API and tool execution
- [ ] Module 5: Simulation harness
- [ ] Module 6: Production deployment

## Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.api.main:app --reload
```

The health endpoint is available at http://localhost:8000/health.

## Docker

```bash
docker build -t action-guardrail .
docker run -p 8000:8000 action-guardrail
```
