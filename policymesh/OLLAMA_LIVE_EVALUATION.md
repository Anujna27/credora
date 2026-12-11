# Ollama Live Evaluation

Status: **blocked before generation**

- CLI version: `0.40.21`
- Configured model: `granite-code:8b`
- Configured endpoint: `http://localhost:11434`
- Daemon connectivity: failed
- Model inventory: unavailable because the daemon did not respond
- Direct generation requests: `0`
- Successful generations: `0`
- Provider failures: `1` environment-level blocker

Observed errors:

```text
ollama list: connection refused to 127.0.0.1:11434
ollama serve: bind failed; socket address already in use
Test-NetConnection: TcpTestSucceeded=False
```

No question was sent to Ollama. No generated answer, citation, abstention, latency, or correctness metric is recorded here. Provider failure is not counted as an answer abstention.

Regression validation still passed:

```text
53 passed
```

To complete the live evaluation, resolve the local port/process issue, confirm `ollama list` shows `granite-code:8b`, then run the representative banking-question evaluation and record generated outputs separately from provider failures.
