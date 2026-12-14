# Implementation Plan: Reproducible finalist evidence
**Spec**: spec.md | **Branch baseline**: 4d59d2a

## Summary
Create one offline QA entry point in the feature folder. Use the shipped RAG index builder and query entry point for real retrieval, then use DuckDB for independent SQL reconciliation of the archived aggregate report.

## Technical Context
Python, ChromaDB, scikit-learn and DuckDB. Temporary index, separate local DuckDB artifact. No credentials, no model calls, no changes to the live app.

## Review gate
Require all acceptance checks to pass before reporting any testing claim. Report results as offline QA, not new production infrastructure.
