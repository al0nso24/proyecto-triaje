import json, joblib, numpy as np, pandas as pd

M = joblib.load("modelo_triaje.pkl")
CARD = json.load(open("model_card.json", encoding="utf-8"))
COLS, UMBRAL = CARD["features"], CARD["preprocesamiento"]["umbral_clase_alta"]

def clasificar(**kw):
    base = dict.fromkeys(COLS, 0); base.update(kw)
    p = M.predict_proba(pd.DataFrame([base])[COLS])[0]
    return 2 if p[2] >= UMBRAL else int(np.argmax(p[:2]))

def test_cp01_baja():
    assert clasificar(edad=26, temperatura=36.6, frec_cardiaca=74,
                      frec_respiratoria=16, saturacion_o2=98, presion_sistolica=115) == 0

def test_cp03_alta():
    assert clasificar(edad=68, temperatura=38.2, frec_cardiaca=125, frec_respiratoria=24,
                      saturacion_o2=88.5, presion_sistolica=170, dificultad_respiratoria=1,
                      dolor_toracico=1, fiebre_persistente=1, tos=1, malestar_general=1) == 2