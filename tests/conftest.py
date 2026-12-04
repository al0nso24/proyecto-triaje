"""Configuración común de las pruebas de la API (tests/test_api.py).

Base de datos de pruebas:
  * Por defecto se usa un SQLite temporal. backend/app.py exige MySQL, así que aquí se carga su
    código en memoria cambiando solo la línea que configura la base. El archivo no se modifica.
  * Si defines TEST_DATABASE_URL (una base MySQL vacía cuyo nombre contenga "test"), se usa esa base:
        set TEST_DATABASE_URL=mysql+pymysql://USUARIO:CLAVE@localhost:3306/triageml_test?charset=utf8mb4
Nunca se tocan las tablas de la base real: con MySQL, el nombre de la base debe contener "test".
"""
import importlib.util
import os
import pathlib
import sys
import tempfile

import pytest
from werkzeug.security import generate_password_hash

RAIZ = pathlib.Path(__file__).resolve().parents[1]
APP_PY = RAIZ / "backend" / "app.py"
LINEA_DB = 'app.config["SQLALCHEMY_DATABASE_URI"] = configurar_mysql()'
CLAVE = "Clave-de-prueba-123"  # solo existe en la base de pruebas
USUARIOS = {
    "enfermera@demo.pe": ("Ana Torres", "Enfermería"),
    "medico@demo.pe": ("Dr. Ruiz", "Médico"),
    "admin@demo.pe": ("Admin", "Administrador"),
}


def _cargar_app():
    url_test = os.getenv("TEST_DATABASE_URL", "").strip()
    codigo = APP_PY.read_text(encoding="utf-8")
    if url_test:
        nombre_bd = url_test.split("?")[0].rsplit("/", 1)[-1]
        if "test" not in nombre_bd.lower():
            pytest.exit(f"TEST_DATABASE_URL debe apuntar a una base con 'test' en el nombre (recibido: {nombre_bd}).",
                        returncode=2)
        os.environ["DATABASE_URL"] = url_test  # load_dotenv no pisa variables ya definidas
    else:
        if LINEA_DB not in codigo:
            pytest.exit("No se pudo preparar SQLite: cambió la línea de configuración en backend/app.py. "
                        "Define TEST_DATABASE_URL con una base MySQL de pruebas.", returncode=2)
        carpeta = tempfile.mkdtemp(prefix="triaje_test_")
        ruta = pathlib.Path(carpeta, "pruebas.db").as_posix()
        codigo = codigo.replace(LINEA_DB, f'app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///{ruta}"')
    modulo = importlib.util.module_from_spec(importlib.util.spec_from_file_location("triaje_app", APP_PY))
    sys.modules["triaje_app"] = modulo
    exec(compile(codigo, str(APP_PY), "exec"), modulo.__dict__)
    return modulo


@pytest.fixture(scope="session")
def triaje():
    return _cargar_app()


@pytest.fixture()
def client(triaje):
    """Cliente de pruebas con las tablas vacías y 3 usuarios (uno por rol) en cada prueba."""
    with triaje.app.app_context():
        triaje.db.drop_all()
        triaje.db.create_all()
        for correo, (nombre, rol) in USUARIOS.items():
            triaje.db.session.add(triaje.Usuario(nombre=nombre, correo=correo, rol=rol,
                                                 clave_hash=generate_password_hash(CLAVE)))
        triaje.db.session.commit()
    return triaje.app.test_client()


def _headers(client, correo):
    r = client.post("/api/auth/login", json={"correo": correo, "clave": CLAVE})
    assert r.status_code == 200, r.get_data(as_text=True)
    return {"Authorization": "Bearer " + r.get_json()["token"]}


@pytest.fixture()
def enf(client):
    return _headers(client, "enfermera@demo.pe")


@pytest.fixture()
def med(client):
    return _headers(client, "medico@demo.pe")


@pytest.fixture()
def adm(client):
    return _headers(client, "admin@demo.pe")