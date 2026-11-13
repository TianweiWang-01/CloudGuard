"""Chronological, duplicate-safe baseline comparison. Select only on validation data."""
from pathlib import Path
import hashlib
import json
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_recall_curve, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from cloudguard.inference import Predictor

FEATURES = [f'V{i}' for i in range(1, 29)] + ['Amount']

def metrics(y, scores, threshold):
    labels = scores >= threshold
    return dict(average_precision=float(average_precision_score(y, scores)),
                roc_auc=float(roc_auc_score(y, scores)),
                precision=float(precision_score(y, labels, zero_division=0)),
                recall=float(recall_score(y, labels, zero_division=0)),
                f1=float(f1_score(y, labels, zero_division=0)),
                confusion_matrix=confusion_matrix(y, labels, labels=[0, 1]).tolist())

def main():
    for directory in ['models', 'reports', 'data/processed']:
        (ROOT / directory).mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(ROOT / 'data/raw/creditcard.csv')
    # Remove exact duplicates before splitting, so duplicates cannot straddle splits.
    frame = raw.drop_duplicates().sort_values('Time', kind='stable')
    times = frame.Time.to_numpy()
    first = int(np.searchsorted(times, times[int(len(frame) * .6)], side='left'))
    second = int(np.searchsorted(times, times[int(len(frame) * .8)], side='left'))
    train, validation, test = frame.iloc[:first], frame.iloc[first:second], frame.iloc[second:]
    split_info = {name: dict(rows=len(part), frauds=int(part.Class.sum()),
                            time_min=float(part.Time.min()), time_max=float(part.Time.max()))
                  for name, part in [('train', train), ('validation', validation), ('test', test)]}
    for part in (train, validation, test):
        assert part.Class.nunique() == 2
    assert train.Time.max() < validation.Time.min() <= validation.Time.max() < test.Time.min()
    candidates = {
        'logistic_regression': make_pipeline(StandardScaler(), LogisticRegression(
            class_weight='balanced', max_iter=2000, random_state=42)),
        'random_forest': RandomForestClassifier(n_estimators=100, max_depth=12,
            min_samples_leaf=2, class_weight='balanced_subsample', n_jobs=2, random_state=42),
    }
    results = {}
    for name, estimator in candidates.items():
        started = time.perf_counter()
        estimator.fit(train[FEATURES], train.Class)
        scores = estimator.predict_proba(validation[FEATURES])[:, 1]
        precision, recall, thresholds = precision_recall_curve(validation.Class, scores)
        f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-15)
        threshold = float(thresholds[np.argmax(f1)])
        results[name] = dict(training_seconds=time.perf_counter() - started,
                             threshold=threshold, validation=metrics(validation.Class, scores, threshold))
        print(name, json.dumps(results[name]), flush=True)
    winner = max(results, key=lambda name: results[name]['validation']['average_precision'])
    estimator = candidates[winner]
    threshold = results[winner]['threshold']
    # Freeze winner and threshold before looking at test results. Do not refit on validation.
    scores = estimator.predict_proba(test[FEATURES])[:, 1]
    test_metrics = metrics(test.Class, scores, threshold)
    model = dict(type=winner, features=FEATURES, threshold=threshold, model_version='ulb-v1')
    if winner == 'logistic_regression':
        scaler, clf = estimator.steps[0][1], estimator.steps[1][1]
        model.update(mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
                     coef=clf.coef_[0].tolist(), intercept=float(clf.intercept_[0]))
    else:
        model['trees'] = []
        for clf in estimator.estimators_:
            tree = clf.tree_
            values = tree.value[:, 0, :]
            model['trees'].append(dict(left=tree.children_left.tolist(), right=tree.children_right.tolist(),
                feature=tree.feature.tolist(), threshold=tree.threshold.tolist(),
                probability=(values[:, 1] / values.sum(axis=1)).tolist()))
    model_path = ROOT / 'models/model.json'
    model_path.write_text(json.dumps(model, separators=(',', ':'), allow_nan=False) + '\n')
    joblib.dump(estimator, ROOT / 'models/model.joblib')
    predictor = Predictor(model_path)
    check = test
    actual = np.array([predictor.predict(row)['score'] for row in check[FEATURES].to_dict('records')])
    np.testing.assert_allclose(actual, estimator.predict_proba(check[FEATURES])[:, 1], atol=1e-12, rtol=1e-10)
    np.testing.assert_array_equal(actual >= threshold, scores >= threshold)
    # Local only: full natural-prevalence held-out replay, and visibly curated demo.
    replay = test.copy()
    replay.insert(0, 'transaction_id', [f'ulb-test-{index}' for index in test.index])
    replay.to_csv(ROOT / 'data/processed/test.csv', index=False)
    demo = pd.concat([replay[replay.Class == 1].head(10), replay[replay.Class == 0].head(90)])
    demo.sample(frac=1, random_state=42).to_csv(ROOT / 'data/processed/demo_curated.csv', index=False)
    first_row = replay.iloc[0]
    example = dict(transaction_id=str(first_row.transaction_id), features={k: float(first_row[k]) for k in FEATURES})
    # Example contains public anonymized dataset features, never labels.
    (ROOT / 'models/example_transaction.json').write_text(json.dumps(example, indent=2) + '\n')
    report = dict(dataset_rows=len(raw), duplicates_removed=len(raw)-len(frame), splits=split_info,
        selection='highest validation average precision; threshold maximizes validation F1',
        candidates=results, selected_model=winner, test=test_metrics,
        always_legitimate_test=dict(accuracy=float((test.Class == 0).mean()), recall=0, f1=0),
        model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
        export_check=f'All {len(test)} held-out rows: JSON inference matches sklearn probabilities and labels',
        versions=dict(python=platform.python_version(), sklearn=sklearn.__version__, numpy=np.__version__, pandas=pd.__version__))
    (ROOT / 'reports/metrics.json').write_text(json.dumps(report, indent=2) + '\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from sklearn.metrics import PrecisionRecallDisplay, ConfusionMatrixDisplay
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    PrecisionRecallDisplay.from_predictions(test.Class, scores, ax=axes[0], name=winner)
    ConfusionMatrixDisplay.from_predictions(test.Class, scores >= threshold, ax=axes[1], colorbar=False)
    axes[0].set_title('Held-out chronological test set')
    axes[1].set_title(f'Threshold = {threshold:.9f}')
    fig.tight_layout()
    fig.savefig(ROOT / 'reports/test_evaluation.png', dpi=160)
    plt.close(fig)
    print(json.dumps(dict(selected_model=winner, test=test_metrics), indent=2))

if __name__ == '__main__':
    main()
