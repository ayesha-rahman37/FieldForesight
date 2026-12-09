# FieldForesight final-round release checklist

**Release order:** local verification and visible VS Code demo → owner reviews staged files and approves push to the existing ayesha branch → GitHub PR for team review → separate owner approval before merge and deployment → approval before saving final updates in CloudCamp. Do not create a duplicate submission. Keep the existing production release intact until these gates pass.

**Organizer:** Code Catalysts, Idea to Unicorn / AgriSphere AI (YieldMax). The email says 7–14 December 2026. The signed-in existing entry shows Finalist · Edit Open and 15 December, 11:59 PM BST. Plan for 14 December unless CloudCamp confirms the extension. The earlier preliminary deadline is not the finalist update window.

## Evidence and priority

- [x] Website catalog: rice, wheat, maize, potato, jute, mustard and lentil. Reviewed market data covers all seven: 21 observations across 19 distinct series. Historical national harvest-time and older market observations are not current local quotes. The buyer quote remains a separate field. Refresh from the reviewed CSV; do not mix grain with flour, paddy with milled rice, seed with oil, or market levels.
- [x] Seasonal estimate: six crops represented in this training dataset, not jute. Include the official BAMIS calendar link as seasonal reference, not as an ML forecast. Hold-out 2023–25: latest observed yield MAE 0.5477 t/ha, boosted trees 0.5523, retrained legacy Ridge 0.5719. Show the simple baseline honestly. Confirm provenance and permission before distributing any team data or derivative artifacts publicly.
- [x] Market calculator and private Farm Plan: test positive and negative scenarios, persistence after refresh and no cross-account access. Use only disposable demo logins and sample plans; no personal data or secrets.
- [x] Local RAG retrieved source chunks. Chroma uses locally generated character-hashing embeddings; do not claim a managed semantic-embedding service. The clean Docker image currently needs an explicit corpus copy/index build or approved persistent index. Verify citations and the no-match response in the actual deployed chat path before claiming live grounding.
- [x] Local MCP registered predict_crop_yield, get_district_ndvi and get_bangla_advisory; an unauthenticated request returned HTTP 401. Before release, verify one real MCP client invocation, require a configured production credential in headers, and keep secrets out of logs, docs and query strings.
- [ ] Compare identical workloads on the primary normal and streaming chat routes. Capture provider prompt/completion tokens, call count, latency/first token and response quality; separate cache-hit and estimates. Current replay fixture files are missing; do not claim a measured production savings percentage. Record normal, sourced, unsupported, provider failure and retry cases.
- [ ] Finish website release checks: desktop/mobile, Bangla/English, login redirects and deep links, forecast/what-if path, data source freshness and unavailable states, chat/stream, API docs, privacy/isolation and accessible judge links. Remove or qualify unverified adoption, accuracy, live-alert and performance claims, including login/landing/technical pages.
- [ ] Keep requirements.txt current. Preserve pywin32==312; sys_platform == "win32" (line 125 when recorded), verify the Py/Node build used for deployment, and do not change Windows Security.

## Judging and proof

Five judging categories, 20 points each: innovation/AI-native design, technical architecture, business value, scalability/impact, responsible AI/data sovereignty and presentation. Dashboard completeness metrics are separate from judge scoring. Observed dashboard: 199/215 core (+13 bonus), with Story 30/30, Proof 24/25, AI-Native Build 101/110, Data Lifecycle 19/25, Ready 25/25. Prioritize evidence for Data Lifecycle and AI-Native Build. Refresh scores after review.

- Update the existing GitHub/live demo links and replace the old demo video with a public/unlisted video after release; dashboard max 181 seconds. Provide a disposable non-admin judge login if needed, not personal credentials.
- Pitch flow: problem → solution → working farmer scenario → why AI/models/tools → demonstrated impact and limits. Show district/crop/season, sourced market reference, real cost inputs, saved plan and one grounded Bangla answer. Do not equate a forecast or example profit with observed farm impact.
- Add source/date/license/permissions, architecture, Prompt Library with representative inputs/outputs, AI-tool attribution, evaluation, named member roles, sustainability/scaling and access/safeguards.

## Existing hosting

Vercel serves the frontend; Render serves FastAPI; Neon is the PostgreSQL service found in project setup history. Before release, verify the active Render connection points to the intended database without revealing its URL. Confirm Vercel API base URL, Render frontend origin/CORS, migrations and backups, fresh-clone requirements, restart persistence, secret handling, and a rollback target. Do not publish until explicitly approved.
