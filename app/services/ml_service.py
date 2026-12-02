
import json
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent.parent

MODEL_PATH = BASE_DIR / "ml" / "saved_model" / "response_model.joblib"
METRICS_PATH = BASE_DIR / "ml" / "saved_model" / "metrics.json"


@lru_cache(maxsize=1)
def load_model():
    """Load the saved scikit-learn Decision Tree pipeline."""

    if not MODEL_PATH.exists():
        from ml.train_model import train_and_save

        train_and_save()

    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def load_metrics() -> dict:
    """Load saved model evaluation metrics."""

    if not METRICS_PATH.exists():
        load_model()

    return json.loads(
        METRICS_PATH.read_text(encoding="utf-8")
    )


def predict_illustrative_response(
    request_urgency: str,
    distance_band: str,
    stated_availability: str,
    previous_accepted_count: int,
    previous_declined_count: int,
    request_time_band: str,
) -> dict:
    """
    Return illustrative acceptance and decline probabilities.

    These are model estimates from synthetic training data,
    not guaranteed real-world donor response probabilities.
    """

    pipeline = load_model()

    # Prepare input using exactly the feature names
    # used during model training.
    sample = pd.DataFrame(
        [
            {
                "previous_accepted_count": int(previous_accepted_count),
                "previous_declined_count": int(previous_declined_count),
                "request_urgency": request_urgency,
                "distance_band": distance_band,
                "stated_availability": stated_availability,
                "request_time_band": request_time_band,
            }
        ]
    )

    # Get probabilities for both classes.
    probabilities = pipeline.predict_proba(sample)[0]

    # Identify the correct probability index for each class.
    classes = list(pipeline.classes_)

    acceptance_probability = float(
        probabilities[classes.index("Yes")]
    )

    decline_probability = float(
        probabilities[classes.index("No")]
    )

    # Convert probabilities to percentages.
    acceptance_percentage = round(
        acceptance_probability * 100, 2
    )

    decline_percentage = round(
        decline_probability * 100, 2
    )

    return {
        "acceptance_probability": acceptance_probability,
        "decline_probability": decline_probability,
        "acceptance_percentage": acceptance_percentage,
        "decline_percentage": decline_percentage,
        "prediction": (
            "Yes"
            if acceptance_probability >= decline_probability
            else "No"
        ),
    }
