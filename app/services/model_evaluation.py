import numpy as np
import pandas as pd
from importlib import import_module


class RegressionForecast:
    """Annual ridge regression with a Prophet-compatible prediction interface."""

    def fit(self, data):
        self.history = (
            pd.DatetimeIndex(pd.to_datetime(data["ds"]))
            .unique()
            .sort_values()
        )

        self.extra_regressors = (
            {"rainfall": {}} if "rainfall" in data else {}
        )

        x = self._raw(data)

        self.center = x.mean(axis=0)
        self.scale = x.std(axis=0)
        self.scale[self.scale < 1e-12] = 1.0

        z = (x - self.center) / self.scale
        y = data["y"].to_numpy(dtype=float)

        self.intercept = float(y.mean())

        self.coef = np.linalg.solve(
            z.T @ z + np.eye(z.shape[1]),
            z.T @ (y - self.intercept)
        )

        self.error = float(
            np.sqrt(
                np.mean(
                    (y - self.intercept - z @ self.coef) ** 2
                )
            )
        )

        return self

    def _raw(self, data):
        cols = [
            pd.to_datetime(data["ds"])
            .dt.year.to_numpy(dtype=float)
        ]

        if "rainfall" in self.extra_regressors:
            cols.append(
                data["rainfall"].to_numpy(dtype=float)
            )

        return np.column_stack(cols)

    def make_future_dataframe(self, periods=1, freq="YS"):
        future = pd.date_range(
            start=self.history[-1],
            periods=periods + 1,
            freq=freq
        )

        future = future[future > self.history[-1]]

        if len(future) < periods:
            future = pd.date_range(
                start=self.history[-1] + pd.offsets.YearBegin(),
                periods=periods,
                freq=freq
            )

        return pd.DataFrame({
            "ds": self.history.append(future[:periods])
        })

    def predict(self, data):
        y = np.maximum(
            0.1,
            self.intercept
            + ((self._raw(data) - self.center) / self.scale)
            @ self.coef
        )

        # Heuristic residual bands, not calibrated prediction intervals.
        width = 1.96 * self.error

        return pd.DataFrame({
            "ds": data["ds"].to_numpy(),
            "yhat": y,
            "yhat_lower": np.maximum(0.1, y - width),
            "yhat_upper": y + width
        })


def fit_forecast(data, use_prophet=True):
    use_rainfall = (
        "rainfall" in data
        and data["rainfall"].notna().all()
    )

    cols = ["ds", "y"] + (
        ["rainfall"] if use_rainfall else []
    )

    if use_prophet:
        # Dynamic import for optional Prophet support.
        Prophet = import_module("prophet").Prophet

        model = Prophet(yearly_seasonality=False)

        if use_rainfall:
            model.add_regressor("rainfall")

        return model.fit(data[cols])

    return RegressionForecast().fit(data[cols])


def calculate_mae(actual, predicted) -> float:
    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)

    return float(
        np.mean(np.abs(actual_values - predicted_values))
    )


def calculate_rmse(actual, predicted) -> float:
    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)

    return float(
        np.sqrt(
            np.mean((actual_values - predicted_values) ** 2)
        )
    )


def calculate_mape(actual, predicted) -> float:
    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)

    mask = actual_values != 0

    if not np.any(mask):
        return 0.0

    return float(
        np.mean(
            np.abs(
                (actual_values[mask] - predicted_values[mask])
                / actual_values[mask]
            )
        ) * 100
    )


def evaluate_prophet_model(
    data: pd.DataFrame,
    weighting_function,
    use_prophet=True,
):
    if len(data) < 4:
        return {
            "mae": None,
            "rmse": None,
            "mape": None,
            "evaluation_records": 0,
        }

    split_index = max(2, int(len(data) * 0.8))

    if split_index >= len(data):
        split_index = len(data) - 1

    train_data = data.iloc[:split_index].copy()
    test_data = data.iloc[split_index:].copy()

    weighted_train = weighting_function(train_data)

    model = fit_forecast(weighted_train, use_prophet)

    cols = ["ds"] + (
        ["rainfall"]
        if "rainfall" in model.extra_regressors
        else []
    )

    future = test_data[cols].copy()

    forecast = model.predict(future)

    actual = test_data["y"].values
    predicted = forecast["yhat"].values

    return {
        "mae": round(calculate_mae(actual, predicted), 4),
        "rmse": round(calculate_rmse(actual, predicted), 4),
        "mape": round(calculate_mape(actual, predicted), 4),
        "evaluation_records": len(test_data),
    }