# FieldForesight
> **Current forecast:** Select a crop, district and season in **Dashboard** or **Yield Insights → Seasonal Yield**; both use the same selected planning estimate. It uses the private, validated seasonal artifact, never the retired Prophet/Ridge pickle models or their forecast cache. Legacy predictions are archived and not silently substituted for the validated estimate; scenario planning is explicitly hypothetical, not a validated climate-response model; historical charts use only area-weighted observations from the current private CSV, not the legacy CSVs or demo seed rows. The legacy model descriptions and training steps below are retained for project history only. Do not publish the raw training CSV.

### AI-Powered Agricultural Yield Prediction and Decision Support System

FieldForesight is an academic agricultural decision-support platform that combines crop-yield forecasting, historical agricultural data, and an AI-assisted agricultural chatbot in a web application. It uses a React frontend and a FastAPI backend, with Prophet and Ridge Regression for time-series forecasting and a LangGraph/Groq-powered assistant supported by retrieval-augmented generation (RAG).

> **Important:** This is an academic prototype. Forecasts and chatbot responses should be independently checked before being used for real farming decisions.

## Features

- **Crop yield forecasting:** Validated seasonal estimates, including the latest-observed baseline selected by held-out MAE and the trained seasonal model shown separately. Prophet/Ridge legacy descriptions are retained for project history.
- **Crop and region coverage:** Seasonal models per crop + district + season from `app/data/training_data_filtered.csv` (471 trained groups; 23 sparse groups intentionally have no model).
- **Historical yield records:** Historical agricultural data is loaded and exposed through backend APIs.
- **Prediction history:** Previously generated prediction records can be viewed in the application.
- **Agricultural chatbot:** A LangGraph agent uses a Groq-hosted language model (GPT-OSS 120B configured as the primary model) to answer user questions.
- **RAG-based knowledge retrieval:** ChromaDB stores indexed agricultural knowledge chunks represented using a character n-gram HashingVectorizer.
- **Web dashboard:** Save a crop plan with the selected crop, district, season, and variety so its sowing date appears in Today's Actions. The warning count opens the corresponding warning details.
- **Scenario comparison:** Explore hypothetical weather changes and explicitly user-supplied yield assumptions around the selected seasonal estimate. These are planning scenarios, not validated causal weather impacts.
- **Farmer-friendly chat:** The assistant uses colloquial Bangla and Banglish search hints and asks for clarification when a crop question is ambiguous.
- **Crop guidance:** When no specific rule matches, the dashboard can show general, sourced crop guidance separately from field warnings and weather-triggered actions.
- **Listen in Bangla or English:** The advisory reads aloud in the selected interface language when matching advice and a browser voice are available. A local voice is preferred; a browser online voice is used only after the user explicitly chooses it.
- **Seven-day weather:** Forecast dates and update times use Asia/Dhaka. Partial or stale results are labelled. The 7Timer! CIVIL backup shows available sampled temperature, humidity, wind bands and precipitation outlook; missing rain probability or totals are not treated as zero.
- **REST API:** FastAPI endpoints with interactive API documentation.

## Fresh Clone: Bootstrap Seasonal Models

Model `.pkl` files are gitignored (never commit them or secrets). On a fresh
clone with PostgreSQL running (`docker compose up -d db`):

```bash
python -m app.scripts.bootstrap_seasonal_models
```

This loads `app/data/training_data_filtered.csv` into PostgreSQL, trains one
Prophet model per crop + district + season (471 groups), writes
`model_metadata` rows (dataset `v3`) and verifies every `.pkl` exists.
Check readiness anytime via `GET /api/models/status`.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, FastAPI, SQLAlchemy |
| Forecasting | Prophet, NumPy-based Ridge Regression |
| Agent orchestration | LangGraph, LangChain |
| LLM provider | Groq API (GPT-OSS 120B; optional fallback models) |
| Retrieval | ChromaDB, scikit-learn HashingVectorizer |
| Database | SQLite by default; PostgreSQL can be configured through `DATABASE_URL` |
| Optional graph integration | Neo4j |

## Architecture Overview

1. The React frontend sends HTTP requests to the FastAPI backend.
2. The backend routes requests to prediction, history, and chatbot services.
3. Prophet or Ridge Regression models generate crop-yield forecasts from historical time-series data.
4. The LangGraph agent coordinates chatbot reasoning and its available tools.
5. The RAG service retrieves relevant indexed text chunks from ChromaDB and supplies them as context to the agent.
6. The backend returns results to the frontend.

More technical details are available in [ARCHITECTURE.md](ARCHITECTURE.md) and [RAG_ARCHITECTURE.md](RAG_ARCHITECTURE.md).

## Repository Structure

```text
FieldForesight/
├── app/                 # FastAPI application, routes, models, services and scripts
│   ├── data/            # Datasets and selected local model artifacts
│   ├── models/          # SQLAlchemy models and schemas
│   ├── routes/          # API route handlers
│   ├── scripts/         # Data loading and RAG indexing scripts
│   └── services/        # Prediction, LangGraph, RAG and supporting services
├── frontend/            # React + TypeScript + Vite application
├── alembic/             # Database migrations
├── docs/knowledge/      # Markdown agricultural knowledge documents
├── requirements.txt     # Python dependencies
├── train_model.py       # Crop-region forecasting model training
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

## Prerequisites

- Python 3.11 recommended (the repository Dockerfile uses Python 3.11).
- Node.js and npm compatible with the Vite version specified in `frontend/package.json`.
- A Groq API key for LLM-powered chatbot functionality.
- Optional: Docker and Docker Compose for the container configuration.

## Local Setup (Windows PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/ayesha-rahman37/FieldForesight.git
cd FieldForesight
```

### 2. Create and activate a Python virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use `.venv\Scripts\python.exe` directly. No security policy changes are required for this alternative.

### 3. Install backend dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Open `.env` and add your own credentials. At minimum, set a valid `GROQ_API_KEY` and `GROQ_MODEL=openai/gpt-oss-120b` for the chatbot. Never commit `.env` or real API credentials to GitHub.

The example file documents Groq, database, frontend-origin, optional Sentinel Hub, Neo4j, and MCP configuration. Only configure optional integrations that you actually use.

#### Optional Google Sign-In

Keep password sign-in available. To enable Google authentication, configure the
same Google Web client ID as `VITE_GOOGLE_CLIENT_ID` when building the frontend
and as `GOOGLE_CLIENT_ID` in the backend environment. Add only the intended
frontend origins to the Google Web application's authorized JavaScript origins.
For a staging check, use a separate test account and verify that the flow
returns to the dashboard. See the [Google Identity Services setup guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid).

FieldForesight uses Google's verified ID token for authentication, not access to
Gmail, Drive or contacts. It retains the Google account identifier used for
sign-in and the email address needed by the account system, not the raw token,
profile photo or Google password. A matching email no longer automatically links
an existing password account. To link one, sign in with the FieldForesight
password, open **Edit profile**, and confirm the current password and the
matching verified Google email. New Google-created accounts use a random local
username and require a verified Gmail or Google Workspace address.

### 5. Start the backend

From the repository root:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API base URL: http://127.0.0.1:8000
- Interactive API documentation: http://127.0.0.1:8000/docs

At startup, the application initializes database tables and attempts to load seed data and connect to the configured graph service. A successful API startup does not mean every optional integration is available; review any startup warnings.

### 6. Install frontend dependencies

Open a second terminal:

```powershell
cd frontend
npm ci
```

### 7. Start the frontend

```powershell
npm run dev
```

Open http://localhost:5173 in your browser.

### 8. Build the frontend for production

From the `frontend` directory:

```powershell
npm run build
```

The generated `frontend/dist/` directory is a build artifact and is intentionally excluded from Git.

## Training and Rebuilding Local Artifacts

### Prophet and Ridge Regression forecasting models

The training script groups historical records by crop and region and saves a separate forecasting model for each supported combination under `app/data/models/`.

After the backend has initialized and the historical data is available in the configured database, run this command from the repository root:

```powershell
python train_model.py
```

On Windows, if Application Control blocks the Prophet executable, the updated training workflow can use Ridge Regression instead. The regression path was reported to train 26 crop-region models successfully. Its residual bands are heuristic, not calibrated prediction intervals.

The local training snapshot used during development was reported as 260 historical records across 26 crop-region combinations for 2015–2024. This is a dataset description, not an accuracy guarantee. Validate models using held-out temporal data before relying on forecasts.

Model binary files (`.pkl`/`.joblib`) are excluded from normal Git tracking by `.gitignore`; retrain models locally when required. The current repository contains only selected model artifacts, not a guarantee that every crop-region model binary is included.

### RAG knowledge index

The agricultural Markdown knowledge files are stored in `docs/knowledge/`. The local ChromaDB collection directory is excluded from Git. To rebuild it from the checked-in Markdown files, run from the repository root:

```powershell
python -m app.scripts.build_rag_index
```

The development index was reported as 7 documents and 28 chunks. The generated index is local runtime data and is not automatically included in a fresh clone.

## Limitations

- Forecast reliability is constrained by the amount, coverage, and quality of historical data. Out-of-sample performance needs further validation.
- Chatbot responses may be incorrect or incomplete. Fertilizer rates, pesticide guidance, and disease-treatment suggestions must be checked against current official agricultural recommendations.
- Retrieved context does not guarantee source-level citations or complete document provenance in every chatbot response.
- Neo4j is optional and requires a separately running, correctly configured graph database. Graph functions are unavailable when Neo4j cannot be reached.
- A successful local development run does not constitute a production deployment or security review.

## What's new in this checkout

| Page | What it does |
| --- | --- |
| **Yield Insights** | Shows district and season estimates where the training data supports them; links to the official crop calendar. Jute has a calendar link, not a seasonal model estimate. |
| **Market & Profit** | Calculates revenue, net profit and break-even price from your own dated quote and costs. Government references stay separate from your quote. |
| **My Farm Plan** | Saves your estimates to your signed-in account. Other accounts cannot read them. |
| **Agri Updates** | Checks dated BAMIS national and special bulletins and links to district advice. DAE news is available as a source link when its HTTPS feed cannot be verified. |

**Price coverage.** Automated checks use the Food Ministry's Dhaka report for coarse milled rice and loose wheat flour, with wholesale and retail shown separately. They are not raw paddy or wheat farm-gate prices. Other crops use dated, reviewed references and a link to the official DAM portal. The site does not present an old observation as today's rate. See [source and refresh details](docs/official-public-updates.md).

**Seasonal validation.** On the matched 2023–2025 holdout (1,234 rows), MAE was 0.5477 t/ha for the latest-observation baseline, 0.5523 for seasonal boosted trees and 0.5719 for the retrained Ridge model. The strongest tested baseline is the default; the trained estimate is shown separately. These results are not a blanket accuracy guarantee.

**Knowledge index and MCP.** Server image builds create a fresh Chroma index from the checked-in agriculture corpus. Configure a private MCP_API_KEY in the server environment and send it in the x-api-key or Bearer header; URL keys are not accepted. Never commit a real key.

**Accounts and language.** Sign in with your existing username or email on any device using the same deployed site. Each device gets its own session. The avatar menu opens optional private profile fields; identity fields are not editable here. Password reset is outside this release. The site language preference also controls agriculture updates and their dates.

### Verify the local changes

From the repository root, using your existing virtual environment:

```powershell
python -m app.scripts.verify_public_updates
python -m app.scripts.verify_mcp_auth
python -m app.scripts.verify_account_profile
python -m app.scripts.smoke_farm_features
python -m app.scripts.refresh_market_prices --check
npm.cmd --prefix frontend run build
```

To avoid touching Windows execution policy, you can run Python commands through the existing virtual environment's executable (`.\venv\Scripts\python.exe`) without running a PowerShell activation script. For implementation notes, see [seasonal, market, and farm plans](docs/seasonal-market-farm.md). For checks before publishing, see the [release checklist](docs/fieldforesight-release-checklist.md).

## Documentation

- [System Architecture](ARCHITECTURE.md)
- [RAG Architecture](RAG_ARCHITECTURE.md)
- [Prompt notes](PROMPTS.md)

## Security Notes

- Keep `.env`, API keys, database passwords, and private credentials out of version control.
- Use unique, strong credentials for local and deployed services.
- Do not expose development database ports or default credentials to the public internet.
- The current source includes fallback development credentials for the MCP and Neo4j integrations, and the current Compose file includes example database credentials. Configure strong secrets through environment variables before exposing any service beyond localhost; remove hardcoded fallbacks before production deployment.
- Rotate any credential that has ever been committed to a public repository.

## Disclaimer

FieldForesight is an academic prototype intended for learning, demonstration, and decision-support research. It is not a substitute for official agricultural extension services, laboratory diagnosis, or qualified agronomic advice.

## License

No license is currently specified. Unless a license is added to this repository, reuse and redistribution are not automatically granted.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/predict` | Returns crop yield prediction with confidence range |
| GET | `/api/predictions/history` | Returns previous prediction records |
| GET | `/api/crops` | Returns available crops |
| GET | `/api/regions` | Returns available regions |

Additional modules are available for authentication, explainability, scenario planning, personalization, NDVI, community features, data ownership, and weather forecasting.

## Weather Forecast API

### Example Request

```bash
GET /api/weather/forecast?region=Rangpur&days=7
```

### Example Response

```json
{
  "region": "Rangpur",
  "available": true,
  "daily": [
    {
      "date": "2026-12-10",
      "temperature_max": 28.5,
      "temperature_min": 18.0,
      "temperature_mean": 23.2,
      "precipitation_mm": 0.0,
      "precipitation_probability": 10,
      "humidity_mean": 65.0,
      "wind_speed_max": 12.5
    }
  ],
  "fetched_at": "2026-12-10T10:30:00",
  "source": "open-meteo",
  "is_stale": false
}
```

### Response Fields

| Field | Description |
|---|---|
| `region` | Canonical district name |
| `available` | Whether forecast data is available |
| `daily[]` | Array of daily forecast objects (up to requested days) |
| `daily[].date` | Date in YYYY-MM-DD format |
| `daily[].temperature_max` | Maximum temperature (°C) |
| `daily[].temperature_min` | Minimum temperature (°C) |
| `daily[].temperature_mean` | Mean temperature (°C) |
| `daily[].precipitation_mm` | Precipitation sum (mm) |
| `daily[].precipitation_probability` | Max precipitation probability (%) |
| `daily[].humidity_mean` | Mean relative humidity (%) |
| `daily[].wind_speed_max` | Maximum wind speed (km/h) |
| `fetched_at` | ISO timestamp when data was fetched |
| `source` | Data source ("open-meteo") |
| `is_stale` | True if returned cached data older than TTL but within 6 hours |

## Open-Meteo Licensing Note

This project uses the [Open-Meteo](https://open-meteo.com/) weather forecast API.

**Important:** The free tier of Open-Meteo is for **non-commercial use only**. For commercial applications, you must obtain a commercial license from Open-Meteo.

- Free tier: https://open-meteo.com/ (non-commercial use, attribution required)
- Commercial plans: https://open-meteo.com/pricing

If deploying commercially, set the `OPEN_METEO_API_KEY` environment variable with your commercial API key to use the commercial endpoint (`customer.open-meteo.com`). The free endpoint (`api.open-meteo.com`) will be used by default.

This project does not make licensing decisions for you. Ensure your usage complies with Open-Meteo's terms.

## Prediction API

### Example Request

```json
{
  "crop": "Rice",
  "region": "Rangpur",
  "variety": "HYV",
  "cropping_type": "single"
}
```

### Example Response

```json
{
  "predicted_yield": 4.89,
  "lower_bound": 4.67,
  "upper_bound": 5.10,
  "message": "Yield prediction generated for Rice in Rangpur using HYV variety and single cropping."
}
```

## Prediction Logic

The prediction system supports Prophet and Windows-native Ridge Regression for seasonal time-series forecasting.

The prediction pipeline is:

```text
Historical Yield Data
        ↓
Recent-Anomaly Weighting
        ↓
Seasonal Prophet / Ridge Regression
        ↓
Base Yield Prediction
        ↓
Variety Adjustment
        ↓
Cropping-Type Adjustment
        ↓
Final Prediction
        ↓
Prediction History
```

### Variety Support

| Variety | Coefficient |
|---|---:|
| HYV | 1.00 |
| Local | 0.82 |

### Cropping-Type Support

| Cropping Type | Coefficient |
|---|---:|
| Single | 1.00 |
| Intercrop | 0.88 |
| Rotation | 0.95 |

## Prediction History

Each successful prediction is stored in the database.

Stored information includes:

- Crop
- Region
- Variety
- Cropping type
- Predicted yield
- Lower prediction bound
- Upper prediction bound
- Prediction timestamp

The stored records can be retrieved using:

```text
GET /api/predictions/history
```
## Latest local QA

- Dashboard: seasonal v3 Regression or Prophet, with a separately labeled Seasonal Yield estimate when the trained model is unavailable. Regression bounds are heuristic, not calibrated confidence intervals.
- Local Windows regression verification: 471 trained crop/district/season groups. Sparse groups can still report unavailable; no estimate is invented.
- Application guide: frontend `/docs` (public). Interactive API Swagger is local-development only.
- Weather horizons, DAE news, calendar, and weather-based daily actions were checked locally. DAE displays original publication dates.
- Local QA run: 327 tests passed, no failures or skips. Redis and unavailable AI provider cases use deterministic test fixtures; this is not production service verification.
- Keep `.env`, test databases, generated model files, and local chat caches out of commits. A live deployment must provision its own trusted model files and matching metadata.
- On Windows use process-local `FIELD_MODEL=regression` for model training. Run bootstrap only against disposable data and an isolated model directory; it is not a production migration.

## Public documentation and publishing

- Open /docs for the public pitch, architecture and data-flow diagrams, source links, limitations, and live catalog/weather status. Live checks use public aggregate endpoints and never display user records.
- Use /docs/admin with an existing application administrator account to edit and reorder sections, save a private draft or publish it. Access can be turned off or limited to an optional start/end time. The browser displays local time; the backend stores timezone-aware values and enforces the window.
- The docs initially stay public unless an admin changes access. Public contributor details must be approved for publication; account contact details are never imported.
- The docs publishing table is additive. It does not use the legacy database reset or replace historical records.

## Finalist verification for judges

[Reproducible QA scripts and recorded results](specs/001-finalist-evidence/README.md):
check cited agronomy retrieval, reconcile the public aggregate training report in
DuckDB and versioned Delta snapshots, and verify the read-only training coverage
MCP tool. These are local verification tools, not part of the live service.
The raw training dataset and credentials are not included.
