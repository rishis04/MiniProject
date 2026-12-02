
"""Train a Decision Tree using synthetic donor-response examples.

Academic demonstration only. This model does not use real donor histories
and must not determine medical eligibility, compatibility, or availability.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier, export_text


ML_DIR = Path(__file__).resolve().parent
DATA_PATH = ML_DIR / "data" / "synthetic_response_data.csv"
MODEL_DIR = ML_DIR / "saved_model"
MODEL_PATH = MODEL_DIR / "response_model.joblib"
METRICS_PATH = MODEL_DIR / "metrics.json"


# Features used by the Decision Tree
NUMERIC_FEATURES = [
    "previous_accepted_count",
    "previous_declined_count",
]

CATEGORICAL_FEATURES = [
    "request_urgency",
    "distance_band",
    "stated_availability",
    "request_time_band",
]

FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def generate_synthetic_dataset(
    seed: int = 42,
    rows: int = 2000,
) -> pd.DataFrame:
    """Generate hypothetical donor histories and request outcomes."""

    rng = np.random.default_rng(seed)
    data = []

    urgencies = ["Normal", "Urgent"]
    distances = ["Near", "Medium", "Far"]
    availabilities = ["Available", "Unavailable"]
    time_bands = ["Morning", "Afternoon", "Evening"]

    for _ in range(rows):

        # Simulated donor history
        accepted_count = int(rng.integers(0, 16))
        declined_count = int(rng.integers(0, 16))

        total_responses = accepted_count + declined_count

        # Smoothed historical acceptance rate.
        # The +1 and +2 prevent division by zero and extreme values
        # when the donor has very little response history.
        historical_acceptance_rate = (
            (accepted_count + 1) / (total_responses + 2)
        )

        # Simulated current request details
        urgency = rng.choice(urgencies)
        distance = rng.choice(distances)
        availability = rng.choice(availabilities)
        time_band = rng.choice(time_bands)

        # Synthetic scoring assumptions for academic demonstration
        score = 0.0

        score += (historical_acceptance_rate - 0.5) * 2.5

        score += (
            1.0 if availability == "Available" else -2.0
        )

        score += (
            0.8 if distance == "Near"
            else 0.2 if distance == "Medium"
            else -0.8
        )

        score += 0.5 if urgency == "Urgent" else 0.0
        score += 0.15 if time_band == "Evening" else 0.0

        # Convert score into a probability between 0 and 1
        synthetic_probability = 1 / (1 + np.exp(-score))

        # Generate a hypothetical outcome
        outcome = (
            "Yes"
            if rng.random() < synthetic_probability
            else "No"
        )

        data.append({
            "previous_accepted_count": accepted_count,
            "previous_declined_count": declined_count,
            "request_urgency": urgency,
            "distance_band": distance,
            "stated_availability": availability,
            "request_time_band": time_band,
            "may_respond": outcome,
        })

    return pd.DataFrame(data)


def train_and_save():
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    # Generate and save synthetic dataset
    df = generate_synthetic_dataset()
    df.to_csv(DATA_PATH, index=False)

    X = df[FEATURE_COLUMNS]
    y = df["may_respond"]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.25,
        random_state=42,
        stratify=y,
    )

    # Process numeric and categorical features separately
    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric", "passthrough", NUMERIC_FEATURES),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                CATEGORICAL_FEATURES,
            ),
        ]
    )

    pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "classifier",
                DecisionTreeClassifier(
                    max_depth=5,
                    min_samples_leaf=15,
                    random_state=42,
                ),
            ),
        ]
    )

    # Train the model
    pipeline.fit(X_train, y_train)

    # Evaluate predictions
    y_pred = pipeline.predict(X_test)

    accuracy = accuracy_score(y_test, y_pred)
    precision = precision_score(
        y_test, y_pred, pos_label="Yes", zero_division=0
    )
    recall = recall_score(
        y_test, y_pred, pos_label="Yes", zero_division=0
    )

    matrix = confusion_matrix(
        y_test, y_pred, labels=["No", "Yes"]
    ).tolist()

    report = classification_report(
        y_test, y_pred, zero_division=0
    )

    # Get feature names for displaying Decision Tree rules
    feature_names = (
        pipeline.named_steps["preprocessor"]
        .get_feature_names_out()
    )

    tree_rules = export_text(
        pipeline.named_steps["classifier"],
        feature_names=list(feature_names),
    )

    # Save trained model
    joblib.dump(pipeline, MODEL_PATH)

    # Save evaluation metrics
    metrics = {
        "dataset_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "accuracy": round(float(accuracy), 4),
        "precision_yes": round(float(precision), 4),
        "recall_yes": round(float(recall), 4),
        "confusion_matrix": {
            "labels": ["No", "Yes"],
            "matrix": matrix,
        },
        "classification_report": report,
        "tree_rules": tree_rules,
        "model_note": (
            "Trained on synthetic academic demonstration data only."
        ),
    }

    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print(f"Dataset saved: {DATA_PATH}")
    print(f"Dataset rows: {len(df)}")
    print(f"Model saved: {MODEL_PATH}")
    print(f"Metrics saved: {METRICS_PATH}")
    print(f"Test Accuracy: {accuracy:.2%}")
    print(f"Acceptance precision: {precision:.2%}")
    print(f"Acceptance recall: {recall:.2%}")


if __name__ == "__main__":
    train_and_save()
