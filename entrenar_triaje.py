import json, joblib, numpy as np, pandas as pd
from sklearn.model_selection import train_test_split, StratifiedKFold, GridSearchCV, cross_val_predict, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, recall_score, make_scorer

SEED = 42
df = pd.read_csv("dataset_triaje_sintetico.csv")
X, y = df.drop(columns="prioridad"), df["prioridad"]

# Test aislado (15%). Todo lo demás se ajusta solo con el 85% restante
X_dev, X_te, y_dev, y_te = train_test_split(X, y, test_size=0.15, stratify=y, random_state=SEED)
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)

recall_alta = make_scorer(lambda yt, yp: recall_score(yt, yp, labels=[2], average="macro"))
scoring = {"f1_macro": "f1_macro", "acc": "accuracy", "recall_alta": recall_alta}

# Baseline con CV
lr = Pipeline([("sc", StandardScaler()),
               ("m", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED))])
r = cross_validate(lr, X_dev, y_dev, cv=cv, scoring=scoring)
print("LR  CV:", {k: f"{r['test_'+k].mean():.3f}±{r['test_'+k].std():.3f}" for k in scoring})

# SVM con búsqueda de hiperparámetros
pipe = Pipeline([("sc", StandardScaler()), ("m", SVC(probability=True, random_state=SEED))])
grid = {"m__C": [0.5, 1, 3, 10, 30],
        "m__gamma": ["scale", 0.003, 0.01, 0.03, 0.1],
        "m__class_weight": [None, "balanced"]}
gs = GridSearchCV(pipe, grid, cv=cv, scoring=scoring, refit="f1_macro", n_jobs=-1).fit(X_dev, y_dev)
best, i = gs.best_estimator_, gs.best_index_
print("Mejores parámetros:", gs.best_params_)
cv_res = {k: (gs.cv_results_["mean_test_"+k][i], gs.cv_results_["std_test_"+k][i]) for k in scoring}
for k, (m, s) in cv_res.items():
    print(f"SVM CV {k}: {m:.3f} ± {s:.3f}")

# Umbral de Alta: se elige SOLO con datos de desarrollo (nunca con el test)
proba_cv = cross_val_predict(best, X_dev, y_dev, cv=cv, method="predict_proba")
def predecir(p, t):
    return np.where(p[:, 2] >= t, 2, np.argmax(p[:, :2], axis=1))

umbral = 0.10
for t in np.arange(0.50, 0.099, -0.01):
    if recall_score(y_dev, predecir(proba_cv, t), labels=[2], average="macro") >= 0.80:
        umbral = round(float(t), 2); break
print("Umbral de Alta elegido:", umbral)

# Evaluación final en TEST (una sola vez)
best.fit(X_dev, y_dev)
pred = predecir(best.predict_proba(X_te), umbral)
print(classification_report(y_te, pred, target_names=["Baja", "Media", "Alta"]))
print(confusion_matrix(y_te, pred))

# Guardar: UN solo archivo (Pipeline) y el umbral en model_card.json
joblib.dump(best, "modelo_triaje.pkl")
card = json.load(open("model_card.json", encoding="utf-8"))
card["preprocesamiento"]["umbral_clase_alta"] = umbral
card["hiperparametros"] = gs.best_params_
json.dump(card, open("model_card.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print("Guardado modelo_triaje.pkl (Pipeline) y model_card.json")