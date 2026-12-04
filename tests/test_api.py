"""Pruebas automáticas de la API Flask (20 pruebas). Con tests/test_modelo.py suman 22.

Cubren CP01 a CP13 del informe (sección 9.1), además del inicio de sesión, el registro, el panel y el
tiempo de respuesta. Ejecutar:  pytest -v      (tiempo de respuesta:  pytest -s -k tiempo_de_respuesta)
"""
import statistics
import time

BASE = {"nombre": "Paciente de prueba", "edad": 30, "temperatura": 36.6, "frec_cardiaca": 75,
        "frec_respiratoria": 16, "saturacion_o2": 98, "presion_sistolica": 120,
        "dificultad_respiratoria": 0, "dolor_toracico": 0, "sangrado": 0, "perdida_conciencia": 0,
        "fiebre_persistente": 0, "vomitos": 0, "dolor_abdominal": 0, "dolor de cabeza": 0,
        "tos": 0, "malestar_general": 0}


def paciente(**cambios):
    d = dict(BASE)
    d.update(cambios)
    return d


CP01 = paciente(nombre="CP01", edad=26, temperatura=36.6, frec_cardiaca=74, frec_respiratoria=16,
                saturacion_o2=98, presion_sistolica=115)
CP02 = paciente(nombre="CP02", edad=32, temperatura=38.4, frec_cardiaca=98, frec_respiratoria=20,
                saturacion_o2=96, presion_sistolica=118, fiebre_persistente=1, tos=1, malestar_general=1)
CP03 = paciente(nombre="CP03", edad=68, temperatura=38.2, frec_cardiaca=125, frec_respiratoria=24,
                saturacion_o2=88.5, presion_sistolica=170, dificultad_respiratoria=1, dolor_toracico=1,
                fiebre_persistente=1, tos=1, malestar_general=1)


def registrar(client, headers, datos):
    r = client.post("/api/atenciones", json=datos, headers=headers)
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()


# ---------------------------------------------------------------- estado de la API
def test_health_informa_modelo_y_16_variables(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "modelo": "SVM RBF", "variables": 16}


# ---------------------------------------------------------------- CP01 a CP03: predicción
def test_cp01_paciente_de_bajo_riesgo_sugiere_baja(client, enf):
    res = registrar(client, enf, CP01)
    assert res["prioridad_sugerida"] == "Baja"
    assert abs(sum(res["probabilidades"].values()) - 1) < 0.01
    assert res["aviso"].startswith("Sugerencia orientativa")


def test_cp02_paciente_moderado_sugiere_media(client, enf):
    res = registrar(client, enf, CP02)
    assert res["prioridad_sugerida"] == "Media"


def test_cp03_paciente_critico_sugiere_alta_con_criticos_y_factores(client, enf):
    res = registrar(client, enf, CP03)
    assert res["prioridad_sugerida"] == "Alta"
    assert len(res["criticos"]) >= 3
    assert len(res["factores"]) >= 3
    assert res["alerta_seguridad"] is False  # la alerta solo aparece cuando el modelo NO sugiere Alta


# ---------------------------------------------------------------- CP04: validación de entradas
def test_cp04_entradas_invalidas_devuelven_400_con_mensaje(client, enf):
    casos = [paciente(saturacion_o2=120),
             {k: v for k, v in BASE.items() if k != "temperatura"},
             paciente(nombre=""),
             paciente(tos=2),
             paciente(edad="abc")]
    for datos in casos:
        r = client.post("/api/atenciones", json=datos, headers=enf)
        assert r.status_code == 400, datos
        assert r.get_json()["errores"]
    r = client.post("/api/atenciones", json=paciente(saturacion_o2=120), headers=enf)
    assert "'saturacion_o2' fuera de rango (50-100)" in r.get_json()["errores"]


def test_cp04_limites_de_saturacion_50_y_100_se_aceptan_y_49_9_y_100_1_se_rechazan(client, enf):
    for valor in (50, 100):
        assert client.post("/api/atenciones", json=paciente(saturacion_o2=valor), headers=enf).status_code == 201
    for valor in (49.9, 100.1):
        assert client.post("/api/atenciones", json=paciente(saturacion_o2=valor), headers=enf).status_code == 400


# ---------------------------------------------------------------- CP05: alerta de valores críticos
def test_cp05_alerta_de_valores_criticos_cuando_el_modelo_no_sugiere_alta(client, enf):
    for cambio in ({"saturacion_o2": 88}, {"frec_cardiaca": 140}, {"presion_sistolica": 80}):
        res = registrar(client, enf, paciente(**cambio))
        assert res["criticos"], cambio
        assert res["alerta_seguridad"] == (res["prioridad_sugerida"] != "Alta")


# ---------------------------------------------------------------- CP06 a CP10: revisión, historial, cola
def test_cp06_modificar_prioridad_exige_motivo(client, enf):
    aid = registrar(client, enf, CP01)["id"]  # el modelo sugiere Baja
    r = client.patch(f"/api/atenciones/{aid}/revision", json={"prioridad_final": "Media"}, headers=enf)
    assert r.status_code == 400
    assert "motivo es obligatorio" in r.get_json()["errores"][0]
    r = client.patch(f"/api/atenciones/{aid}/revision",
                     json={"prioridad_final": "Media", "motivo": "Paciente refiere mareos"}, headers=enf)
    assert r.status_code == 200
    datos = r.get_json()
    assert datos["prioridad_final"] == "Media" and datos["prioridad_actual"] == "Media"
    assert datos["revisada_por"] == "Ana Torres (Enfermería)"


def test_cp07_historial_registra_modelo_modificacion_y_estado_con_responsable(client, enf, med):
    aid = registrar(client, enf, CP01)["id"]
    client.patch(f"/api/atenciones/{aid}/revision",
                 json={"prioridad_final": "Media", "motivo": "Antecedente relevante"}, headers=med)
    client.patch(f"/api/atenciones/{aid}/estado", json={"estado": "En atención"}, headers=med)
    eventos = client.get(f"/api/atenciones/{aid}/historial", headers=enf).get_json()
    assert [e["accion"].split(".")[0] for e in eventos] == [
        "El modelo sugiere prioridad Baja", "Modificó Baja → Media", "Estado: En atención"]
    assert eventos[0]["responsable"] == "Modelo ML"
    assert eventos[1]["responsable"] == "Dr. Ruiz (Médico)"
    assert all(e["fecha"] for e in eventos)


def test_cp08_cola_ordena_por_prioridad_y_permite_filtrar_y_buscar(client, enf):
    registrar(client, enf, paciente(nombre="Leve Uno"))
    registrar(client, enf, paciente(nombre="Leve Dos"))
    registrar(client, enf, dict(CP03, nombre="Caso crit"))
    cola = client.get("/api/cola", headers=enf).get_json()
    assert [c["prioridad"] for c in cola] == ["Alta", "Baja", "Baja"]
    solo_alta = client.get("/api/cola?prioridad=Alta", headers=enf).get_json()
    assert [c["nombre"] for c in solo_alta] == ["Caso crit"]
    assert len(client.get("/api/cola?q=crit", headers=enf).get_json()) == 1


def test_cp09_cambio_de_estado_valido_200_e_invalido_400(client, enf):
    aid = registrar(client, enf, CP01)["id"]
    r = client.patch(f"/api/atenciones/{aid}/estado", json={"estado": "En atención"}, headers=enf)
    assert r.status_code == 200 and r.get_json()["estado"] == "En atención"
    r = client.patch(f"/api/atenciones/{aid}/estado", json={"estado": "Volando"}, headers=enf)
    assert r.status_code == 400


def test_cp10_confirmacion_duplicada_devuelve_409_y_no_duplica_eventos(client, enf):
    aid = registrar(client, enf, CP01)["id"]
    r1 = client.patch(f"/api/atenciones/{aid}/revision", json={"prioridad_final": "Baja"}, headers=enf)
    r2 = client.patch(f"/api/atenciones/{aid}/revision", json={"prioridad_final": "Baja"}, headers=enf)
    assert r1.status_code == 200
    assert r2.status_code == 409
    assert r2.get_json()["errores"] == ["Esta atención ya fue revisada con esa prioridad"]
    eventos = client.get(f"/api/atenciones/{aid}/historial", headers=enf).get_json()
    assert sum(e["accion"].startswith("Confirmó") for e in eventos) == 1


# ---------------------------------------------------------------- CP11 a CP13: seguridad
def test_cp11_el_servidor_fija_el_rol_enfermeria_al_registrar(client):
    r = client.post("/api/auth/registro", json={"nombre": "Hacker", "correo": "hacker1@x.pe",
                                                "clave": "123456", "rol": "Administrador"})
    assert r.status_code == 201
    assert r.get_json()["usuario"]["rol"] == "Enfermería"


def test_cp12_sin_token_o_con_token_falso_devuelve_401(client):
    assert client.get("/api/cola").status_code == 401
    r = client.get("/api/cola", headers={"Authorization": "Bearer token.falso.123"})
    assert r.status_code == 401


def test_cp13_el_administrador_consulta_pero_no_registra_pacientes(client, adm):
    r = client.post("/api/atenciones", json=CP01, headers=adm)
    assert r.status_code == 403
    assert "no tiene permiso" in r.get_json()["errores"][0]
    assert client.get("/api/cola", headers=adm).status_code == 200


# ---------------------------------------------------------------- sesión, registro y panel
def test_login_correcto_devuelve_token_y_rol(client):
    r = client.post("/api/auth/login", json={"correo": "MEDICO@demo.pe", "clave": "Clave-de-prueba-123"})
    assert r.status_code == 200
    datos = r.get_json()
    assert datos["token"] and datos["usuario"]["rol"] == "Médico"


def test_login_con_credenciales_invalidas_devuelve_401(client):
    r = client.post("/api/auth/login", json={"correo": "enfermera@demo.pe", "clave": "incorrecta"})
    assert r.status_code == 401
    assert r.get_json()["errores"] == ["Correo o contraseña incorrectos"]


def test_registro_valida_campos_y_rechaza_correo_repetido(client):
    r = client.post("/api/auth/registro", json={"nombre": "", "correo": "sin-arroba", "clave": "123"})
    assert r.status_code == 400
    assert len(r.get_json()["errores"]) == 3
    r = client.post("/api/auth/registro", json={"nombre": "Otra", "correo": "enfermera@demo.pe", "clave": "123456"})
    assert r.status_code == 409


def test_resumen_cuenta_pacientes_del_dia_y_calcula_la_mediana_de_registro(client, enf):
    for seg in (60, 90, 120):
        registrar(client, enf, dict(CP01, segundos_registro=seg))
    r = client.get("/api/resumen", headers=enf).get_json()
    assert r["pacientes_hoy"] == 3
    assert r["en_espera"] == 3
    assert r["con_tiempo"] == 3
    assert r["mediana_registro_seg"] == 90


# ---------------------------------------------------------------- tiempo de respuesta
def test_tiempo_de_respuesta_de_la_prediccion(client, enf):
    tiempos = []
    for _ in range(30):
        t0 = time.perf_counter()
        r = client.post("/api/atenciones", json=CP01, headers=enf)
        tiempos.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 201
    tiempos.sort()
    mediana, p95, maximo = statistics.median(tiempos), tiempos[int(0.95 * len(tiempos)) - 1], tiempos[-1]
    print(f"\nTiempo de respuesta (30 peticiones, ms): mediana {mediana:.1f} | p95 {p95:.1f} | máximo {maximo:.1f}")
    assert mediana < 1000  # criterio del equipo: mediana menor de 1 s por registro