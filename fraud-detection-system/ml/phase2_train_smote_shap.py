"""
Phase 2: Machine Learning Model Pipeline (Public Credit Card Fraud Dataset + SMOTE + XGBoost/RF + SHAP)

Steps covered:
  1. Download/load the public Kaggle/ULB Credit Card Fraud dataset (284,807 transactions, ~0.172% fraud).
  2. Stratified train/test split (preserving real-world imbalance in the test set to avoid leakage).
  3. Scale Amount/Time with RobustScaler fitted strictly on training data.
  4. Apply SMOTE (Synthetic Minority Over-sampling Technique) to balance the training set.
  5. Train XGBoost and Random Forest classifiers on the SMOTE-balanced training set and compare metrics.
  6. Export the best model + scaler bundle via joblib.
  7. Compute SHAP global feature importance & local transaction-level explanations, saving plots & JSON.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
CSV_PATH = DATA_DIR / "creditcard.csv"

DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / ".mpl_cache").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(DATA_DIR / ".mpl_cache"))

import joblib
import matplotlib
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.datasets import fetch_openml
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import RobustScaler
from xgboost import XGBClassifier
import shap

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load_public_fraud_dataset() -> pd.DataFrame:
    """Load local creditcard.csv if cached, otherwise download ULB/Kaggle creditcard dataset via OpenML."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CSV_PATH.exists():
        print(f"[Data] Loading cached dataset from {CSV_PATH}")
        df = pd.read_csv(CSV_PATH)
        return df

    print("[Data] Downloading public Credit Card Fraud dataset (OpenML id=1597 / ULB Kaggle)...")
    cache_dir = DATA_DIR / "openml_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    dataset = fetch_openml(data_id=1597, as_frame=True, parser="auto", data_home=str(cache_dir))
    df = dataset.frame.copy()

    # Ensure standard column naming (Class as int 0/1)
    target_col = "Class" if "Class" in df.columns else dataset.target_names[0]
    if target_col != "Class":
        df = df.rename(columns={target_col: "Class"})
    df["Class"] = df["Class"].astype(str).str.strip("'\"").astype(int)

    for col in df.columns:
        if col != "Class":
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna().reset_index(drop=True)

    df.to_csv(CSV_PATH, index=False)
    print(f"[Data] Cached {len(df):,} rows to {CSV_PATH}")
    return df


def evaluate_model(name: str, model, X_test: np.ndarray, y_test: np.ndarray) -> dict:
    t0 = time.perf_counter()
    y_prob = model.predict_proba(X_test)[:, 1]
    batch_ms = (time.perf_counter() - t0) * 1000.0
    y_pred = (y_prob >= 0.5).astype(int)

    cm = confusion_matrix(y_test, y_pred)
    metrics = {
        "model": name,
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_test, y_prob)), 4),
        "confusion_matrix": cm.tolist(),
        "test_batch_ms": round(batch_ms, 2),
    }
    print(f"\n=== {name} Evaluation on Held-Out Imbalanced Test Set ===")
    print(classification_report(y_test, y_pred, target_names=["Legitimate (0)", "Fraud (1)"], digits=4))
    print(f"ROC-AUC: {metrics['roc_auc']} | PR-AUC: {metrics['pr_auc']} | Confusion Matrix: {metrics['confusion_matrix']}")
    return metrics


def generate_shap_explanations(
    model,
    X_test_df: pd.DataFrame,
    y_test: np.ndarray,
    feature_names: list[str],
    output_dir: Path,
) -> dict:
    """Compute global and per-transaction SHAP explanations using TreeExplainer."""
    print("\n[SHAP] Computing TreeExplainer values...")
    explainer = shap.TreeExplainer(model)

    # Sample up to 600 rows (prioritizing all true fraud cases in test set + legitimate sample)
    fraud_idx = np.where(y_test == 1)[0]
    legit_idx = np.where(y_test == 0)[0]
    rng = np.random.default_rng(42)
    sample_legit = rng.choice(legit_idx, size=min(400, len(legit_idx)), replace=False)
    sample_idx = np.concatenate([fraud_idx, sample_legit])
    X_sample = X_test_df.iloc[sample_idx]

    shap_values = explainer.shap_values(X_sample)
    # Handle binary output shapes across XGBoost / RandomForest / SHAP versions
    if isinstance(shap_values, list):
        sv = np.asarray(shap_values[1])
        base_val = float(np.asarray(explainer.expected_value[1]).ravel()[0])
    elif getattr(shap_values, "ndim", 2) == 3:
        sv = shap_values[:, :, 1]
        base_val = float(np.asarray(explainer.expected_value).ravel()[-1])
    else:
        sv = np.asarray(shap_values)
        base_val = float(np.asarray(explainer.expected_value).ravel()[0])

    # Global mean(|SHAP|) importance
    mean_abs_shap = np.abs(sv).mean(axis=0)
    global_importance = sorted(
        [
            {"feature": feat, "mean_abs_shap": round(float(val), 5)}
            for feat, val in zip(feature_names, mean_abs_shap)
        ],
        key=lambda x: x["mean_abs_shap"],
        reverse=True,
    )

    # Global SHAP bar summary plot
    plt.figure(figsize=(9, 6))
    shap.summary_plot(sv, X_sample, feature_names=feature_names, plot_type="bar", max_display=15, show=False)
    plt.title("Global SHAP Feature Importance (Credit Card Fraud)")
    plt.tight_layout()
    summary_plot_path = output_dir / "phase2_shap_summary.png"
    plt.savefig(summary_plot_path, dpi=150)
    plt.close()

    # Local explanation for the highest-confidence detected fraud case
    probs_sample = model.predict_proba(X_sample.to_numpy())[:, 1]
    fraud_local_pos = int(np.argmax(probs_sample[: len(fraud_idx)])) if len(fraud_idx) > 0 else int(np.argmax(probs_sample))
    tx_shap = sv[fraud_local_pos]
    tx_row = X_sample.iloc[fraud_local_pos]

    top_local_drivers = sorted(
        [
            {
                "feature": feat,
                "scaled_value": round(float(tx_row[feat]), 4),
                "shap_impact": round(float(val), 4),
                "direction": "increases_fraud_risk" if val > 0 else "decreases_fraud_risk",
            }
            for feat, val in zip(feature_names, tx_shap)
        ],
        key=lambda x: abs(x["shap_impact"]),
        reverse=True,
    )[:8]

    # Waterfall plot for that flagged transaction
    exp = shap.Explanation(
        values=tx_shap,
        base_values=base_val,
        data=tx_row.to_numpy(),
        feature_names=feature_names,
    )
    plt.figure(figsize=(9, 6))
    shap.plots.waterfall(exp, max_display=12, show=False)
    plt.tight_layout()
    waterfall_path = output_dir / "phase2_shap_waterfall_fraud.png"
    plt.savefig(waterfall_path, dpi=150)
    plt.close()

    print("[SHAP] Top 8 Global Features by mean(|SHAP|):")
    for item in global_importance[:8]:
        print(f"  - {item['feature']}: {item['mean_abs_shap']}")

    print(f"\n[SHAP] Local Explanation for Fraud Case (Predicted Prob={probs_sample[fraud_local_pos]:.4f}):")
    for d in top_local_drivers[:5]:
        print(f"  - {d['feature']}={d['scaled_value']} -> SHAP={d['shap_impact']:+.4f} ({d['direction']})")

    return {
        "global_top_features": global_importance[:12],
        "sample_fraud_probability": round(float(probs_sample[fraud_local_pos]), 4),
        "sample_local_drivers": top_local_drivers,
        "summary_plot": str(summary_plot_path),
        "waterfall_plot": str(waterfall_path),
    }


def run_phase2_pipeline() -> dict:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    df = load_public_fraud_dataset()

    total_rows = len(df)
    fraud_count = int(df["Class"].sum())
    legit_count = total_rows - fraud_count
    print(
        f"[Data] Shape: {df.shape} | Legitimate: {legit_count:,} ({legit_count/total_rows*100:.3f}%) | "
        f"Fraud: {fraud_count:,} ({fraud_count/total_rows*100:.3f}%)"
    )

    feature_names = [c for c in df.columns if c != "Class"]
    X = df[feature_names].copy()
    y = df["Class"].to_numpy(dtype=np.int32)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )

    # Scale Amount (and Time if present) using RobustScaler fitted ONLY on X_train
    scale_cols = [c for c in ("Amount", "Time") if c in X_train.columns]
    scaler = RobustScaler()
    if scale_cols:
        X_train = X_train.copy()
        X_test = X_test.copy()
        X_train[scale_cols] = scaler.fit_transform(X_train[scale_cols])
        X_test[scale_cols] = scaler.transform(X_test[scale_cols])

    print(
        f"\n[SMOTE] Before balancing (train): Legitimate={(y_train == 0).sum():,}, Fraud={(y_train == 1).sum():,}"
    )
    smote = SMOTE(sampling_strategy=1.0, random_state=42)
    X_train_bal, y_train_bal = smote.fit_resample(X_train.to_numpy(dtype=np.float32), y_train)
    print(
        f"[SMOTE] After balancing (train):  Legitimate={(y_train_bal == 0).sum():,}, Fraud={(y_train_bal == 1).sum():,}"
    )

    # Train XGBoost on SMOTE-balanced training set
    xgb_model = XGBClassifier(
        n_estimators=180,
        max_depth=6,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        tree_method="hist",
        eval_metric="logloss",
        n_jobs=-1,
        random_state=42,
    )
    xgb_model.fit(X_train_bal, y_train_bal)
    xgb_metrics = evaluate_model("XGBoost (SMOTE)", xgb_model, X_test.to_numpy(dtype=np.float32), y_test)

    # Train Random Forest on SMOTE-balanced training set for comparison
    rf_model = RandomForestClassifier(
        n_estimators=100,
        max_depth=14,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=42,
    )
    rf_model.fit(X_train_bal, y_train_bal)
    rf_metrics = evaluate_model("Random Forest (SMOTE)", rf_model, X_test.to_numpy(dtype=np.float32), y_test)

    # Select winning model by F1 score (balancing Precision & Recall on imbalanced test set)
    if xgb_metrics["f1_score"] >= rf_metrics["f1_score"]:
        best_model = xgb_model
        best_metrics = xgb_metrics
    else:
        best_model = rf_model
        best_metrics = rf_metrics

    # Save confusion matrix figure for the winning model
    cm = np.array(best_metrics["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Pred Legit", "Pred Fraud"])
    ax.set_yticklabels(["True Legit", "True Fraud"])
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black")
    ax.set_title(f"{best_metrics['model']} Confusion Matrix")
    plt.tight_layout()
    cm_plot_path = ARTIFACTS_DIR / "phase2_confusion_matrix.png"
    plt.savefig(cm_plot_path, dpi=150)
    plt.close()

    # Export bundle via joblib
    bundle_path = ARTIFACTS_DIR / "creditcard_smote_model.joblib"
    joblib.dump(
        {
            "model": best_model,
            "scaler": scaler,
            "scale_cols": scale_cols,
            "feature_names": feature_names,
            "model_name": best_metrics["model"],
        },
        bundle_path,
    )
    print(f"\n[Export] Saved Phase 2 model bundle to {bundle_path}")

    # SHAP explainability
    shap_summary = generate_shap_explanations(best_model, X_test, y_test, feature_names, ARTIFACTS_DIR)

    report = {
        "dataset": {
            "source": "ULB / Kaggle Credit Card Fraud (OpenML ID 1597)",
            "total_rows": total_rows,
            "fraud_rows": fraud_count,
            "fraud_pct": round(fraud_count / total_rows * 100, 4),
            "train_before_smote": {"legit": int((y_train == 0).sum()), "fraud": int((y_train == 1).sum())},
            "train_after_smote": {"legit": int((y_train_bal == 0).sum()), "fraud": int((y_train_bal == 1).sum())},
        },
        "models_compared": [xgb_metrics, rf_metrics],
        "selected_model": best_metrics,
        "artifact_path": str(bundle_path),
        "confusion_matrix_plot": str(cm_plot_path),
        "shap": shap_summary,
    }

    meta_path = ARTIFACTS_DIR / "creditcard_model_meta.json"
    meta_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[Export] Saved Phase 2 evaluation & SHAP report to {meta_path}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phase 2 SMOTE + XGBoost/RF + SHAP Pipeline")
    parser.add_argument("--download-only", action="store_true", help="Only download/cache the dataset")
    args = parser.parse_args()
    if args.download_only:
        df_cached = load_public_fraud_dataset()
        print(f"[Data] Ready: {len(df_cached):,} rows cached at {CSV_PATH}")
    else:
        run_phase2_pipeline()
