import re

import pytest

from app.api.middleware import construir_cadena_acceso
from app.application.cadena.manejadores import (
    Decision,
    ManejadorAuditoria,
    ManejadorAutenticacion,
    ManejadorAutorizacionRol,
    ManejadorRutaPublica,
    ManejadorSolicitud,
    ReglaRol,
    SolicitudEntrante,
    TokenInvalidoError,
)

REGLA_ADMIN = ReglaRol(
    metodos=frozenset({"DELETE"}),
    patron=re.compile(r"^/items/[^/]+$"),
    rol_requerido="ADMINISTRADOR",
)


def _decodificar(token: str) -> dict:
    if token == "admin":
        return {"sub": "u-1", "rol": "ADMINISTRADOR"}
    if token == "operador":
        return {"sub": "u-2", "rol": "OPERADOR"}
    raise TokenInvalidoError("token malo")


def _cadena(registro: list | None = None):
    registro = registro if registro is not None else []
    primero = ManejadorRutaPublica({"/health"}, ("POST", "/login"))
    primero.encadenar(ManejadorAutenticacion(_decodificar)).encadenar(
        ManejadorAutorizacionRol([REGLA_ADMIN])
    ).encadenar(ManejadorAuditoria(registro.append))
    return primero, registro


def _solicitud(metodo="GET", ruta="/items", authorization="") -> SolicitudEntrante:
    return SolicitudEntrante(metodo=metodo, ruta=ruta, authorization=authorization)


def test_ruta_publica_termina_la_cadena_sin_pedir_token():
    cadena, registro = _cadena()

    decision = cadena.manejar(_solicitud(ruta="/health"))

    assert decision.permitida
    assert registro == []  # la auditoria no se alcanzo: la cadena se detuvo antes


def test_login_es_publico_solo_con_post():
    cadena, _ = _cadena()

    assert cadena.manejar(_solicitud("POST", "/login")).permitida
    assert cadena.manejar(_solicitud("GET", "/login")).status_code == 401


def test_sin_header_authorization_rechaza_con_401_no_autenticado():
    cadena, _ = _cadena()

    decision = cadena.manejar(_solicitud())

    assert not decision.permitida
    assert (decision.status_code, decision.codigo) == (401, "NO_AUTENTICADO")


def test_token_invalido_rechaza_con_401_token_invalido():
    cadena, _ = _cadena()

    decision = cadena.manejar(_solicitud(authorization="Bearer basura"))

    assert (decision.status_code, decision.codigo) == (401, "TOKEN_INVALIDO")


def test_operador_en_operacion_de_admin_rechaza_con_403():
    cadena, _ = _cadena()

    decision = cadena.manejar(_solicitud("DELETE", "/items/1", "Bearer operador"))

    assert (decision.status_code, decision.codigo) == (403, "ROL_NO_AUTORIZADO")
    assert "ADMINISTRADOR" in decision.mensaje


def test_administrador_en_operacion_de_admin_pasa():
    cadena, _ = _cadena()

    assert cadena.manejar(_solicitud("DELETE", "/items/1", "Bearer admin")).permitida


def test_operador_en_operacion_normal_pasa():
    cadena, _ = _cadena()

    assert cadena.manejar(_solicitud("GET", "/items", "Bearer operador")).permitida


def test_auditoria_registra_solo_los_accesos_autorizados():
    cadena, registro = _cadena()

    cadena.manejar(_solicitud("GET", "/items", "Bearer operador"))
    cadena.manejar(_solicitud("DELETE", "/items/1", "Bearer operador"))  # rechazada por rol
    cadena.manejar(_solicitud("GET", "/items", "Bearer basura"))  # rechazada por token

    assert registro == [{"usuario_id": "u-2", "rol": "OPERADOR", "metodo": "GET", "ruta": "/items"}]


def test_cada_eslabon_ve_lo_que_dejaron_los_anteriores():
    cadena, _ = _cadena()
    solicitud = _solicitud("GET", "/items", "Bearer admin")

    cadena.manejar(solicitud)

    assert solicitud.claims == {"sub": "u-1", "rol": "ADMINISTRADOR"}


def test_la_cadena_es_extensible_con_un_eslabon_nuevo_sin_tocar_los_demas():
    class ManejadorHorarioCerrado(ManejadorSolicitud):
        def _procesar(self, solicitud):
            if solicitud.ruta.startswith("/cierre"):
                return Decision.rechazar(423, "FUERA_DE_HORARIO", "Servicio cerrado")
            return None

    cadena, _ = _cadena()
    nuevo = ManejadorHorarioCerrado()
    nuevo.encadenar(cadena)  # el eslabon nuevo se pone de primero

    assert nuevo.manejar(_solicitud("GET", "/cierre/x", "Bearer admin")).status_code == 423
    assert nuevo.manejar(_solicitud("GET", "/items", "Bearer admin")).permitida


def test_final_de_cadena_sin_decision_permite():
    class Pasa(ManejadorSolicitud):
        def _procesar(self, solicitud):
            return None

    assert Pasa().manejar(_solicitud()).permitida


@pytest.mark.parametrize(
    ("metodo", "ruta", "esperado"),
    [
        ("PATCH", "/fleet/vehiculos/abc", 403),
        ("DELETE", "/fleet/conductores/abc", 403),
        ("POST", "/fleet/vehiculos/abc/restaurar", 403),
        ("POST", "/fleet/vehiculos/abc/asignar-conductor", 200),
        ("POST", "/fleet/operaciones/deshacer", 200),
        ("GET", "/fleet/vehiculos/abc/historial", 200),
    ],
)
def test_cadena_real_del_gateway_con_operador(metodo, ruta, esperado):
    import jwt

    token = jwt.encode({"sub": "u", "rol": "OPERADOR"}, "secreto-de-prueba", algorithm="HS256")
    cadena = construir_cadena_acceso("secreto-de-prueba")

    decision = cadena.manejar(_solicitud(metodo, ruta, f"Bearer {token}"))

    assert decision.status_code == esperado
