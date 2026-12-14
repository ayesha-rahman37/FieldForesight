# FieldForesight finalist QA evidence

Repository baseline: 4d59d2a46a8547cd6eb4e95893b05bb6362b8324. GitHub Spec Kit at bc409e192640678d744d52857b557ae1a798b63c was used to scaffold the spec, plan and tasks for this independent audit.

From the project root, run `python specs/001-finalist-evidence/audit.py training-coverage.duckdb` in a clean local environment with the dependencies listed below. The warehouse contains only aggregate training-group outcomes from the repository's archived report. It does not contain the private training dataset and is not a production store.

The independent MCP Python SDK client made one successful read-only call to each ecosystem server: Git `git_log` verified the audit SHA, Filesystem `list_directory` confirmed the seven agronomy Markdown files, and Time `convert_time` checked the UTC-to-Asia/Dhaka midnight rollover used in the weather/farm-plan review. These are QA tools, not runtime integrations.

The optional `offline_model.py MODEL.gguf` probe uses llama-cpp-python and a selected GGUF file on CPU. This is one source-conditioned extraction test and is not validation of the hosted chatbot, general model accuracy, or the optional Ollama deployment. No live application file was changed.

## Versioned training coverage / MCP

With deltalake, pyarrow and MCP SDK 2.3.0 in a separate QA environment, run:
```
python specs/001-finalist-evidence/coverage_lake.py ./ff-new-coverage
python specs/001-finalist-evidence/check_coverage_mcp.py ./ff-new-coverage
```
The first step reconstructs Delta versions 0 (published outcomes) and 1 (same outcomes plus source commit and SHA-256). The second step starts a read-only, local-only stdio MCP server and verifies all groups, wheat, version lineage and invalid-version rejection. No live application code or private data was changed.

## Reproduce the core QA
From the repository root, create a clean Python 3.11+ virtual environment in a
separate scratch location, activate it, and run:

```sh
python -m pip install -r specs/001-finalist-evidence/requirements.txt
python specs/001-finalist-evidence/audit.py ./training-coverage.duckdb
python specs/001-finalist-evidence/coverage_lake.py ./ff-new-coverage
python specs/001-finalist-evidence/check_coverage_mcp.py ./ff-new-coverage
```

Choose fresh output paths for each run; do not commit the generated DuckDB or
Delta files. A new checkout will record its own Git commit in the Delta metadata.
The recorded original receipts are linked below. These are local tests with no
production credentials or access to private farm or training data.

- [RAG and DuckDB results](warehouse-and-rag-results.txt)
- [Delta snapshot results](delta-results.json)
- [MCP contract results](coverage-mcp-results.txt)
- [Optional offline Qwen smoke result](qwen-result.json)

## Additional offline fallback comparison

This three-case check compares two candidate models on the same public
FieldForesight rice guide: extract the irrigation acronym, expand it, and abstain
when the requested market price is absent. It uses CPU-only inference with the
same prompt, seed, temperature and answer-normalization rule for each model. It
uses no accounts, API keys, farm records, or hosted inference.

Use Python 3.11+ and the official CPU build of [llama.cpp b13269](https://github.com/ggml-org/llama.cpp/releases/tag/b13269) (the `llama-server` binary).
Download the following Q4_K_M GGUF files from their linked repositories (keep
them outside the checkout), then run from the project root:

- [IBM Granite 4.0 H 350M](https://huggingface.co/ibm-granite/granite-4.0-h-350m-GGUF), saved as `granite.gguf`.
- [Llama 3.2 1B Instruct](https://huggingface.co/bartowski/Llama-3.2-1B-Instruct-GGUF), saved as `llama.gguf`.

```sh
python specs/001-finalist-evidence/offline_model_comparison.py --server /path/to/llama-server /path/to/granite.gguf /path/to/llama.gguf
```

[Recorded results](offline-model-comparison-results.json) include file hashes,
raw answers, exact-match status and CPU timing. These are deliberately narrow
QA cases, not general accuracy, production latency or evidence of a live
fallback. Neither candidate is shipped or deployed.
