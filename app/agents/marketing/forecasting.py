from collections.abc import Callable
from statistics import fmean

from .schemas import ForecastRequest, ForecastResponse

Predict = Callable[[list[float], int], list[float]]


def linear(series: list[float], periods: int) -> list[float]:
    centre = (len(series) - 1) / 2
    average = fmean(series)
    slope = sum((i - centre) * (value - average) for i, value in enumerate(series))
    slope /= sum((i - centre) ** 2 for i in range(len(series)))
    return [average + slope * (len(series) + i - centre) for i in range(periods)]


def smooth(series: list[float], periods: int) -> list[float]:
    level = series[0]
    for value in series[1:]:
        level = 0.35 * value + 0.65 * level
    return [level] * periods


def forecast(request: ForecastRequest) -> ForecastResponse:
    values = request.series
    common = dict(metric=request.metric, historical_observations=len(values))
    if len(values) < 6:
        return ForecastResponse(
            **common,
            provenance="insufficient_data",
            explanation="Supply at least six equally spaced historical observations.",
        )
    candidates: dict[str, Predict] = {
        "moving_average": lambda s, n: [fmean(s[-3:])] * n,
        "weighted_moving_average": lambda s, n: (
            [sum(weight * value for weight, value in enumerate(s[-3:], 1)) / 6] * n
        ),
        "exponential_smoothing": smooth,
        "linear_regression": linear,
    }
    season = request.seasonal_period
    start = max(3, len(values) - 24)
    if season and start < 2 * season and len(values) >= 2 * season + 3:
        start = 2 * season
    if season and start >= 2 * season:
        candidates["seasonal_naive"] = lambda s, n: [s[-season + i % season] for i in range(n)]
    signed = request.metric == "contribution_paise"

    def constrain(value: float) -> float:
        return value if signed else max(0, value)

    horizon = min(request.periods, max(1, (len(values) - start) // 2))
    residuals = {}
    for name, model in candidates.items():
        residuals[name] = [
            abs(actual - constrain(predicted))
            for end in range(start, len(values) - horizon + 1)
            for actual, predicted in zip(
                values[end : end + horizon], model(values[:end], horizon), strict=True
            )
        ]
    winner = min(candidates, key=lambda name: fmean(residuals[name]))
    errors = sorted(residuals[winner])
    band = errors[int(0.8 * (len(errors) - 1))]
    predicted = [constrain(value) for value in candidates[winner](values, request.periods)]
    return ForecastResponse(
        **common,
        provenance="statistical_forecast",
        method=winner,
        validation_mae=fmean(errors),
        expected=predicted,
        conservative=[constrain(value - band) for value in predicted],
        optimistic=[constrain(value + band) for value in predicted],
        explanation=(
            "Selected by rolling historical validation. Scenario width uses historical errors "
            f"up to {horizon} periods ahead. It is a heuristic range without guaranteed coverage."
        ),
    )
