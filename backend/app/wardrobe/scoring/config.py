"""Scoring configuration: factor weights and the size of the personal adjustments."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.config import settings

FACTORS = ("color", "visual", "style", "pattern", "occasion")

# Raw CLIP coordination probabilities are low for classic neutral pairs (cream+black
# scored ~0.26 raw, neon clashes ~0.03). sqrt() lifts the low end so the factor ranks
# clashes clearly below harmonious pairs without punishing neutrals to zero.
VISUAL_FLOOR = 0.25


def calibrate_visual(raw: float) -> float:
    return VISUAL_FLOOR + (1 - VISUAL_FLOOR) * max(0.0, min(1.0, raw)) ** 0.5


@dataclass
class ScoringConfig:
    weights: dict[str, float] = field(default_factory=lambda: dict(settings.wardrobe_score_weights))
    preference_points: float = field(default_factory=lambda: settings.wardrobe_preference_points)
    repetition_points: float = field(default_factory=lambda: settings.wardrobe_repetition_points)
    context_points: float = 6.0

    def __post_init__(self) -> None:
        unknown = set(self.weights) - set(FACTORS)
        if unknown:
            raise ValueError(f"Unknown scoring factors: {sorted(unknown)}")
        if any(w < 0 for w in self.weights.values()) or sum(self.weights.values()) <= 0:
            raise ValueError("Scoring weights must be non-negative and not all zero.")

    def normalised(self, available: set[str] | None = None) -> dict[str, float]:
        """Weights rescaled to sum to 1, optionally limited to the factors that could be computed."""
        use = {k: v for k, v in self.weights.items() if available is None or k in available}
        total = sum(use.values())
        return {k: v / total for k, v in use.items()} if total > 0 else {}

    def describe(self) -> dict:
        return {
            "weights": self.normalised(),
            "preference_points": self.preference_points,
            "repetition_points": self.repetition_points,
            "context_points": self.context_points,
            "visual_calibration": f"{VISUAL_FLOOR} + {1 - VISUAL_FLOOR} * sqrt(p)",
        }


def default_config() -> ScoringConfig:
    return ScoringConfig()
