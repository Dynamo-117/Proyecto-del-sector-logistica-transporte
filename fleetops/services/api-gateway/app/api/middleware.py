import json
import re
import uuid

import jwt
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.application.cadena.manejadores import (
    ManejadorAuditoria,
    ManejadorAutenticacion,
    ManejadorAutorizacionRol,
    ManejadorRutaPublica,
    ManejadorSolicitud,
    ReglaRol,
    SolicitudEntrante,
    TokenInvalidoError,
)
from app.core.logging import correlation_id_var, get_logger

CORRELATION_ID_HEADER = b"x-correlation-id"

logger = get_logger(__name__)


class CorrelationIdMiddleware:
    """Middleware ASGI puro (no BaseHTTPMiddleware): BaseHTTPMiddleware envuelve
    el canal de recepcion en un stream propio, lo que rompe request.is_disconnected()
    y respuestas de larga duracion (streaming/SSE) reenviadas a traves del gateway."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        correlation_id = headers.get(CORRELATION_ID_HEADER, b"").decode() or str(uuid.uuid4())
        token = correlation_id_var.set(correlation_id)

        async def send_con_correlation_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message.get("headers", []),
                    (CORRELATION_ID_HEADER, correlation_id.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_con_correlation_id)
        finally:
            correlation_id_var.reset(token)


RUTAS_PUBLICAS = {"/health", "/ready"}
LOGIN_PATH = "/fleet/auth/login"

# Reglas de autorizacion por rol (las consume ManejadorAutorizacionRol):
# - Editar (PATCH) o eliminar (DELETE) un vehiculo/conductor puntual requiere rol
#   ADMINISTRADOR. Crear (POST) y asignar/desasignar conductor (POST, subruta
#   aparte) quedan abiertos a OPERADOR: son "operaciones normales" segun los
#   roles definidos, no acciones destructivas ni de edicion de datos existentes.
# - Restaurar la ficha tecnica de un vehiculo a una version anterior (Memento de
#   fleet-management-service) cambia datos existentes, asi que tambien exige ADMINISTRADOR.
REGLAS_ROL = (
    ReglaRol(
        metodos=frozenset({"PATCH", "DELETE"}),
        patron=re.compile(r"^/fleet/(vehiculos|conductores)/[^/]+$"),
        rol_requerido="ADMINISTRADOR",
    ),
    ReglaRol(
        metodos=frozenset({"POST"}),
        patron=re.compile(r"^/fleet/vehiculos/[^/]+/restaurar$"),
        rol_requerido="ADMINISTRADOR",
    ),
)


def _registrar_acceso(datos: dict) -> None:
    logger.info("acceso_autorizado", **datos)


def construir_cadena_acceso(secret_key: str, algorithm: str = "HS256") -> ManejadorSolicitud:
    """Arma la cadena de responsabilidad que decide si una peticion entra:
    ruta publica -> autenticacion (JWT) -> autorizacion por rol -> auditoria."""

    def decodificar(token: str) -> dict:
        try:
            return jwt.decode(token, secret_key, algorithms=[algorithm])
        except jwt.PyJWTError as exc:
            raise TokenInvalidoError(str(exc)) from exc

    primero = ManejadorRutaPublica(RUTAS_PUBLICAS, ("POST", LOGIN_PATH))
    primero.encadenar(ManejadorAutenticacion(decodificar)).encadenar(
        ManejadorAutorizacionRol(REGLAS_ROL)
    ).encadenar(ManejadorAuditoria(_registrar_acceso))
    return primero


async def _enviar_error(send: Send, status_code: int, codigo: str, mensaje: str) -> None:
    body = json.dumps({"codigo": codigo, "mensaje": mensaje, "detalle": None}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": body})


class JWTAuthMiddleware:
    """Middleware ASGI puro (no BaseHTTPMiddleware, ver CorrelationIdMiddleware
    arriba). Es solo el adaptador entre ASGI y la cadena de responsabilidad
    (ver construir_cadena_acceso): traduce la peticion, consulta la cadena y
    responde con el error que esta decida, o deja pasar la peticion."""

    def __init__(self, app: ASGIApp, secret_key: str, algorithm: str = "HS256"):
        self.app = app
        self._cadena = construir_cadena_acceso(secret_key, algorithm)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        solicitud = SolicitudEntrante(
            metodo=scope["method"],
            ruta=scope["path"],
            authorization=headers.get(b"authorization", b"").decode(),
        )

        decision = self._cadena.manejar(solicitud)
        if not decision.permitida:
            await _enviar_error(send, decision.status_code, decision.codigo, decision.mensaje)
            return

        await self.app(scope, receive, send)
