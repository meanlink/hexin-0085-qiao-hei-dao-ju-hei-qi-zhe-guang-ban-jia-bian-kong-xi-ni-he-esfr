"""Linear 90th-percentile fit over equally spaced simulated clamp bands."""
from sklearn.linear_model import QuantileRegressor

from core.errors import DomainError
from domain.bands import BANDS, band, features


def histogram(notes):
    counts = [0] * len(BANDS)
    for row in notes:
        counts[band(row["dial_pct"])] += 1
    return counts


def forecast_bands(notes):
    """Fit one panel's measurements and return a q90 estimate for every band."""
    matrix = [features(row["dial_pct"], row["progress"]) for row in notes]
    model = QuantileRegressor(quantile=0.90, alpha=0.0002, solver="highs")
    model.fit(matrix, [float(row["gap_mm"]) for row in notes])
    counts = histogram(notes)
    forecasts = []
    for i, (low, high) in enumerate(BANDS):
        top = max(0.0, float(max(model.predict([features((low + high) // 2, p) for p in (0.15, 0.5, 0.85)]))))
        forecasts.append({"lower": low, "upper": high, "count": counts[i], "q90_mm": round(top, 5)})
    return forecasts


def estimate(notes, setting):
    if min(histogram(notes)) < 2:
        raise DomainError(409, "Each equal-width clamp band needs two observed gaps")
    forecasts = forecast_bands(notes)
    return forecasts[band(setting)]["q90_mm"], forecasts
