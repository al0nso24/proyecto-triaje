import joblib
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedKFold, cross_validate
import numpy as np

#Carga de datos
df = pd.read_csv('dataset_triaje_sintetico.csv')
X = df.drop('prioridad', axis=1)
y = df['prioridad']

#Partición Train (85%), Test (15%)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.15, random_state=42, stratify=y
)

#Escalamiento
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

#Validación cruzada estratificada (5 folds) para obtener métricas de validación
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
#Modelo Baseline: Regresión Logística
baseline = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
#Modelo principal (SVM entrenado con datos escalados)
modelo_svm = SVC(probability=True, class_weight="balanced", random_state=42)

cv_lr = cross_validate(baseline, X_train_scaled, y_train, cv=cv, scoring='recall_macro')
cv_svm = cross_validate(modelo_svm, X_train_scaled, y_train, cv=cv, scoring='recall_macro')

print(f"CV Recall Macro (Reg. Logística): {cv_lr['test_score'].mean():.4f}")
print(f"CV Recall Macro (SVM)           : {cv_svm['test_score'].mean():.4f}")

# Ajustar en todo el set de entrenamiento escalado
baseline.fit(X_train_scaled, y_train)
modelo_svm.fit(X_train_scaled, y_train)

#Función para imprimir métricas de Validación y Prueba
def evaluar_modelo(nombre, modelo, X_v, y_v, X_t, y_t):
    pred_v = modelo.predict(X_v)
    pred_t = modelo.predict(X_t)
    print(f'\n=== {nombre} ===')
    print(
       f'Accuracy  -> Val: {accuracy_score(y_v, pred_v):.4f} | Test:'
       f' {accuracy_score(y_t, pred_t):.4f}'
    )
    print(
        'Precision -> Val:'
        f" {precision_score(y_v, pred_v, average='weighted'):.4f} | Test:"
        f" {precision_score(y_t, pred_t, average='weighted'):.4f}"
    )
    print(
        'Recall    -> Val:'
        f" {recall_score(y_v, pred_v, average='weighted'):.4f} | Test:"
        f" {recall_score(y_t, pred_t, average='weighted'):.4f}"
    )
    print(
        'F1-Score  -> Val:'
        f" {f1_score(y_v, pred_v, average='weighted'):.4f} | Test:"
        f" {f1_score(y_t, pred_t, average='weighted'):.4f}"
    )
    return pred_t

evaluar_modelo(
    "Baseline (Regresión Logística)",
    baseline,
    X_train_scaled,
    y_train,
    X_test_scaled,
    y_test
)

#X_val_scaled y X_test_scaled para el SVM
y_pred_test = evaluar_modelo(
    "Modelo Principal (SVM)", modelo_svm, X_train_scaled, y_train, X_test_scaled, y_test
)

UMBRAL_CRITICO = 0.35
def predecirUmbral(modelo, X_datos, umbral = UMBRAL_CRITICO):
    # Obtener probabilidades de predicción
    probabilidades = modelo.predict_proba(X_datos)
    
    #Inicializar lista para almacenar predicciones
    predicciones = []
    
    for prob in probabilidades:
        #Si la probabilidad de la clase crítica (índice 2) es mayor o igual al umbral, asignar clase crítica
        if prob[2] >= umbral:
            predicciones.append(2)
        else:
            #De lo contrario, asignar la clase con la mayor probabilidad entre las clases 0 y 1
            predicciones.append(int(np.argmax(prob[:2])))
    
    return np.array(predicciones)

y_pred_test = predecirUmbral(modelo_svm, X_test_scaled, umbral = UMBRAL_CRITICO)

print("\nReporte detallado por clase (SVM - Test):")
print(
    classification_report(
        y_test,
        y_pred_test,
        target_names=['0-Leve', '1-Moderado', '2-Crítico']
    )
)

#Generar y guardar Gráfico de Barras de la Matriz de Confusión (Evidencia)
cm = confusion_matrix(y_test, y_pred_test)

#Convirtiendo matriz de confusión a un DataFrame para graficar barras limpias
df_cm = pd.DataFrame(
    cm,
    index=['Real: Leve (0)', 'Real: Moderado (1)', 'Real: Crítico (2)'],
    columns=[
        'Pred: Leve (0)',
        'Pred: Moderado (1)',
        'Pred: Crítico (2)',
    ],
).reset_index()

df_cm_melted = df_cm.melt(
    id_vars='index', var_name='Prediccion', value_name='Cantidad'
)

df_cm_melted = df_cm_melted.rename(columns={'index': 'Valor_Real'})

plt.figure(figsize=(8, 5))
sns.barplot(
    data=df_cm_melted,
    x='Valor_Real',
    y='Cantidad',
    hue='Prediccion',
    palette='Blues',
)

plt.title(
    'Evaluación por Clases - Matriz de Confusión (SVM, umbral crítico = 0.35)',
    fontsize=11,
    weight='bold',
)

plt.xlabel('Categoría Real del Paciente', fontsize=10)
plt.ylabel('Cantidad de Pacientes', fontsize=10)
plt.legend(title='Resultado del Modelo', bbox_to_anchor=(1.05, 1), loc='upper left')
plt.tight_layout()
plt.savefig('matriz_confusion.png', dpi=300)
print("Gráfico de barras guardado como 'matriz_confusion.png'")

#Serialización del modelo
joblib.dump(modelo_svm, 'modelo_triaje.pkl')
joblib.dump(scaler, "scaler_triaje.pkl")
print("Modelo serializado y escalador guardados")

#Prueba de inferencia rápida en consola
paciente_nuevo = pd.DataFrame([{
    'edad': 68,
    'temperatura': 38.2,
    'frec_cardiaca': 125,
    'frec_respiratoria': 24,
    'saturacion_o2': 88.5,
    'presion_sistolica': 170,
    'dificultad_respiratoria': 1,
    'dolor_toracico': 1,
    'sangrado': 0,
    'perdida_conciencia': 0,
    'fiebre_persistente': 1,
    'vomitos': 0,
    'dolor_abdominal': 0,
    'dolor de cabeza': 0,
    'tos': 1,
    'malestar_general': 1,
}])

#Escalando también los datos del paciente nuevo antes de predecir con SVM
paciente_nuevo_scaled = scaler.transform(paciente_nuevo)
prediccion = predecirUmbral(modelo_svm, paciente_nuevo_scaled, umbral=UMBRAL_CRITICO)[0]

niveles = {
    0: 'Prioridad 0 - Leve',
    1: 'Prioridad 1 - Moderado',
    2: 'Prioridad 2 - Crítico (Atención Inmediata)',
}

print(f'\nPrueba con paciente nuevo -> Resultado: {niveles[prediccion]}')