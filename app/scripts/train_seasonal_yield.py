"""Train and benchmark the additive planting-time seasonal forecast."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.services.model_evaluation import RegressionForecast

KEYS = ["crop", "season", "district"]
TARGET = "yield_t_ha"
LATEST_TRAIN = 2022
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "data" / "seasonal_yield.local.json"
CANDIDATES = ("Seasonal ridge", "Seasonal boosted trees", "Latest observed yield")


def predictions(train, future, approach):
    grouped = train.sort_values("year").groupby(KEYS, sort=False)
    local = grouped[TARGET].agg(last="last", typical="median")
    seasonal = train.groupby(KEYS[:2])[TARGET].median()
    fallback = float(train[TARGET].median())

    def enrich(frame, history):
        stats = history.sort_values("year").groupby(KEYS)[TARGET].agg(last="last", typical="median")
        medians = history.groupby(KEYS[:2])[TARGET].median()
        result = frame.join(stats, on=KEYS).join(medians.rename("national"), on=KEYS[:2])
        result["national"] = result["national"].fillna(fallback)
        for field in ("last", "typical"):
            result[field] = result[field].fillna(result["national"])
        return result

    if approach == "Latest observed yield":
        return enrich(future, train)["last"].to_numpy()
    if approach == "Legacy ridge (retrained)":
        result = []
        for row in future.itertuples(index=False):
            key = (row.crop, row.season, row.district)
            if key not in local.index:
                result.append(float(seasonal.get(key[:2], fallback)))
                continue
            data = grouped.get_group(key).copy()
            if len(data) < 2:
                result.append(float(data[TARGET].iloc[-1]))
                continue
            rain = float(data["total_rainfall_mm"].dropna().tail(5).mean())
            data["ds"] = pd.to_datetime(data["year"].astype(str), format="%Y")
            data["y"] = data[TARGET]
            # Reuse the existing Windows-compatible engine. Rainfall available
            # at prediction time is an estimate from preceding seasons only.
            if np.isfinite(rain):
                data["rainfall"] = data["total_rainfall_mm"].fillna(rain)
            recent = data[data["year"] >= data["year"].max() - 2]
            model = RegressionForecast().fit(pd.concat([data, recent, recent]))
            query = pd.DataFrame({"ds": [pd.Timestamp(year=row.year, month=1, day=1)]})
            if np.isfinite(rain):
                query["rainfall"] = rain
            result.append(float(model.predict(query)["yhat"].iloc[0]))
        return np.array(result)

    # Build lagged features from preceding years only, even for training rows.
    start = int(train["year"].min())
    features = pd.concat([
        enrich(train[train["year"].eq(year)], train[train["year"].lt(year)])
        for year in sorted(train["year"].unique()) if year >= start + 2
    ])
    future_features = enrich(future, train)
    numeric = ["year", "last", "typical", "national"]
    static = train.loc[:, KEYS].drop_duplicates()
    # The target influences the model only through labels and prior-year lags.
    features = features.merge(static, on=KEYS, how="inner")
    transform = ColumnTransformer([
        ("category", OneHotEncoder(handle_unknown="ignore", sparse_output=False), KEYS),
        ("number", StandardScaler(), numeric),
    ])
    estimator = Ridge(alpha=8.0) if approach == "Seasonal ridge" else HistGradientBoostingRegressor(
        max_iter=160, max_leaf_nodes=15, l2_regularization=3, random_state=37,
    )
    model = make_pipeline(transform, estimator).fit(features, features[TARGET])
    return np.maximum(0.1, model.predict(future_features))


def metrics(y, yhat):
    error = np.asarray(y, dtype=float) - yhat
    return {"mae": round(float(np.abs(error).mean()), 4),
            "rmse": round(float(np.sqrt((error ** 2).mean())), 4)}


def load_csv(path):
    raw = pd.read_csv(path)
    raw = raw[KEYS + ["year", TARGET, "area_ha", "total_rainfall_mm"]].copy()
    for field in KEYS:
        raw[field] = raw[field].astype("string").str.strip().str.title()
    if raw[KEYS + ["year", TARGET]].isna().any().any() or (raw[KEYS] == "").any().any():
        raise ValueError("Missing district, crop, season, year, or yield")
    if raw.duplicated(KEYS + ["year"]).any():
        raise ValueError("Duplicate district/crop/season/year rows")
    if not np.isfinite(raw[TARGET]).all() or (raw[TARGET] < 0).any():
        raise ValueError("Yield must be finite and non-negative")
    if not raw["year"].between(1900, 2100).all() or (raw["year"] % 1 != 0).any():
        raise ValueError("Invalid observation year")
    raw["year"] = raw["year"].astype(int)
    return raw


def observed_history(raw):
    if not np.isfinite(raw["area_ha"]).all() or (raw["area_ha"] <= 0).any():
        raise ValueError("Observed history requires finite, positive cultivated area")
    grouped = raw.assign(production=raw[TARGET] * raw["area_ha"]).groupby(["crop", "district", "year"])
    totals = grouped.agg(area=("area_ha", "sum"), production=("production", "sum"), seasons=("season", "nunique"))
    totals[TARGET] = (totals["production"] / totals["area"]).round(3)
    return totals.reset_index()[["crop", "district", "year", TARGET, "seasons"]].to_dict("records")


def train_report(path):
    raw = load_csv(path)
    train = raw[raw["year"].le(LATEST_TRAIN)]
    test = raw[raw["year"].gt(LATEST_TRAIN)]
    inner_train = train[train["year"].le(2020)]
    inner_test = train[train["year"].gt(2020)]
    if len(inner_train["year"].unique()) < 4 or inner_test.empty or test.empty:
        raise ValueError("Need at least four years through 2020, plus 2021–22 and 2023+ observations")
    expected = train.groupby(KEYS).size()
    # Measure all models against the same rows with district-season history.
    test = test.join(expected.rename("_known"), on=KEYS).dropna(subset=["_known"])
    inner_test = inner_test.join(inner_train.groupby(KEYS).size().rename("_known"), on=KEYS).dropna(subset=["_known"])
    if inner_test.empty or test.empty:
        raise ValueError("No common held-out observations")
    validation = {
        name: metrics(inner_test[TARGET], predictions(inner_train, inner_test, name))
        for name in CANDIDATES
    }
    chosen = min(CANDIDATES, key=lambda name: validation[name]["mae"])
    estimates = {name: predictions(train, test, name) for name in (*CANDIDATES, "Legacy ridge (retrained)")}
    report = {
        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "train_years": [int(train["year"].min()), int(train["year"].max())],
        "test_years": [int(test["year"].min()), int(test["year"].max())],
        "train_rows": len(train),
        "test_rows": len(test),
        "unmatched_test_rows": int(raw["year"].gt(LATEST_TRAIN).sum()) - len(test),
        "selected_model": chosen,
        "test_metrics": {name: metrics(test[TARGET], yhat) for name, yhat in estimates.items()},
        "forecast_year": int(raw["year"].max()) + 1,
    }
    trained = min(CANDIDATES[:2], key=lambda name: validation[name]["mae"])
    report["trained_model"] = trained
    future = raw[KEYS].drop_duplicates().sort_values(KEYS).reset_index(drop=True)
    future["year"] = report["forecast_year"]
    future["yield_t_ha"] = np.round(predictions(raw, future, chosen), 3)
    future["trained_yield_t_ha"] = future["yield_t_ha"] if trained == chosen else np.round(predictions(raw, future, trained), 3)
    return {**report, "forecasts": future.to_dict("records"), "observed_history": observed_history(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.out.resolve() == args.dataset.resolve():
        parser.error("Output must differ from the input dataset")
    report = train_report(args.dataset)
    temp = args.out.with_suffix(".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temp.replace(args.out)
    print(json.dumps({k: v for k, v in report.items() if k not in {"forecasts", "observed_history", "source_sha256"}}, indent=2))


if __name__ == "__main__":
    main()
