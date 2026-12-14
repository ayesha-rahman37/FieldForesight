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
