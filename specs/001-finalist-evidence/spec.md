# Feature Specification: Reproducible finalist evidence

## User Scenarios & Testing
A judge should be able to verify that agronomy passages returned by FieldForesight belong to the requested crop and carry citation metadata. A reviewer should be able to independently reconcile the archived training report without needing the private training dataset.

## Requirements
- FR-001: Build the current repository's RAG corpus in a fresh isolated ChromaDB index.
- FR-002: Try supported questions for rice, wheat and potato in English and Bangla. Each retrieval must return the requested crop, title and source without prepended index headers in the returned passage.
- FR-003: Build a local DuckDB evidence warehouse for the public v3 group outcomes and reconcile per-crop totals with the published report.
- FR-004: Do not connect to the production database, change production, or use accounts or private data.

## Success criteria
- SC-001: All three crop queries pass.
- SC-002: Trained and skipped groups sum to total; no duplicate crop/district/season keys.
