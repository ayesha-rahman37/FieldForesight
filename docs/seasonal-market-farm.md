# Seasonal Yield, Market & Profit, My Farm Plan

In the existing Windows venv, open **Terminal** in the project directory, then run:

    .\venv\Scripts\python.exe -m app.scripts.train_seasonal_yield "$HOME\Downloads\training_data_filtered.csv"
    .\venv\Scripts\python.exe -m app.scripts.smoke_farm_features

**Seasonal Yield** is available in Dashboard and Yield Insights, with a consistent crop, district and season selection. The historical chart shows observed yields, not future actuals. The selected planning estimate is compared with the trained seasonal model and labeled with its method. Scenario planning is hypothetical and does not claim a validated yield response to weather changes. The older forecast route remains available only for compatibility where supported. The team CSV is not bundled: it generates a local artifact (app/data/seasonal_yield.local.json). Generate or provide that file privately when deploying the feature. Do not post the underlying dataset without confirming its source and redistribution rights.

The comparison uses 2013–2022 training and 2023–2025 held-out observations. It refits the existing Windows Ridge engine on the same dataset with district/crop/season grouping and estimates future rainfall from training data only. It does not claim to benchmark the exact deployed pickle. The new models use only past yield, crop, district, season and year. Training selects on 2021–2022 first; the final available estimate is refit on the full dataset. In this run, latest observed yield had the lowest held-out MAE and is displayed as the default, with the boosted-tree estimate shown alongside.

**Market & Profit** uses a dated, manually entered selling quote. Enter a quote for the actual product being sold (e.g. farmgate paddy, not retail milled rice), the area and expected yield, and the total production and selling costs. Income = harvest in kg × BDT/kg. Net profit = income − total costs. Break-even price = costs ÷ harvest in kg, unless harvest is zero. Official date-stamped market references are for cross-checking, not a guaranteed current farmgate price. The app attempts available official updates, flags aged observations, and uses only the user-entered selling quote in calculations. Profit, loss and break-even are identified explicitly.

**My Farm Plan** saves the estimate inputs under the signed-in account. A loss indicates the required break-even price or cost adjustment for planning, not a guarantee that a higher selling price or lower cost can be achieved. The backend does not accept a user ID from the browser and uses the authenticated account for all reads. The database startup creates the new table; a corresponding Alembic migration is included. No new Python or npm dependencies are required.


### Official market references
Reviewed DAM and Ministry of Food observations are in docs/verified-market-prices.csv. Add reviewed rows there, then run .\venv\Scripts\python.exe -m app.scripts.refresh_market_prices from the repository root. The command validates the CSV and regenerates the data used by the frontend. Use --check to verify that the generated file is current. Commit both the CSV and generated file for a future frontend build. To refresh, add a new dated observation after checking the official report, exact market, product and grade, retail/wholesale type, and BDT per kg. Keep only like-for-like values in a trend series. A quote over seven days old is flagged. No continuous official feed or farmgate price is assumed; the calculator always uses the user-entered buyer quote.
