"""Evaluate the saved Decision Tree model on the synthetic test split."""

import pandas as pd
import joblib
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

from ml.train_model import DATA_PATH, FEATURE_COLUMNS, MODEL_PATH


def evaluate():
    df = pd.read_csv(DATA_PATH)
    X = df[FEATURE_COLUMNS]
    y = df["may_respond"]

    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    pipeline = joblib.load(MODEL_PATH)
    y_pred = pipeline.predict(X_test)

    print("Accuracy:", round(accuracy_score(y_test, y_pred), 4))
    print("Confusion Matrix (labels=['No', 'Yes']):")
    print(confusion_matrix(y_test, y_pred, labels=["No", "Yes"]))
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, zero_division=0))


if __name__ == "__main__":
    evaluate()
