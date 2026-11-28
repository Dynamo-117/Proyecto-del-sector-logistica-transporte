from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any


class TokenInvalidoError(Exception):
    """Lo lanza quien decodifica el token cuando no es valido o ya expiro."""


@dataclass
class SolicitudEntrante:
    """Lo unico que la cadena necesita saber de una peticion HTTP: no depende
    de ASGI, de FastAPI ni de ninguna libreria web."""

    metodo: str
    ruta: str
    authorization: str = ""
    claims: dict[str, Any] | None = None


@dataclass(frozen=True)
class Decision:
    permitida: bool
    status_code: int = 200
    codigo: str = ""
    mensaje: str = ""

    @classmethod
    def permitir(cls) -> Decision:
        return cls(permitida=True)

    @classmethod
    def rechazar(cls, status_code: int, codigo: str, mensaje: str) -> Decision:
        return cls(permitida=False, status_code=status_code, codigo=codigo, mensaje=mensaje)


@dataclass(frozen=True)
class ReglaRol:
    """Una regla de autorizacion: las peticiones con estos metodos sobre rutas
    que coinciden con el patron exigen un rol determinado."""

    metodos: frozenset[str]
    patron: re.Pattern[str]
    rol_requerido: str

    def aplica_a(self, solicitud: SolicitudEntrante) -> bool:
        return solicitud.metodo in self.metodos and bool(self.patron.match(solicitud.ruta))


class ManejadorSolicitud(ABC):
    # === PATRON GOF: CHAIN OF RESPONSIBILITY (Manejador) -- inicia aqui ===
    """El Manejador (Handler): un eslabon de la cadena. Cada eslabon revisa UNA
    sola cosa de la peticion y decide: resolverla (devuelve una Decision, y la
    cadena se detiene ahi) o pasarsela al siguiente eslabon (devuelve None).
    Quien arma la cadena no necesita saber cuantos eslabones hay ni que hace
    cada uno; y agregar una regla nueva es agregar un eslabon nuevo.
    """

    def __init__(self) -> None:
        self._siguiente: ManejadorSolicitud | None = None

    def encadenar(self, siguiente: ManejadorSolicitud) -> ManejadorSolicitud:
        """Enlaza el siguiente eslabon y lo devuelve, para poder escribir
        a.encadenar(b).encadenar(c) en una sola linea."""
        self._siguiente = siguiente
        return siguiente

    def manejar(self, solicitud: SolicitudEntrante) -> Decision:
        decision = self._procesar(solicitud)
        if decision is not None:
            return decision
        if self._siguiente is None:
            return Decision.permitir()
        return self._siguiente.manejar(solicitud)

    @abstractmethod
    def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
        """Devuelve una Decision si este eslabon resuelve la peticion, o None
        para pasarla al siguiente."""

    # === PATRON GOF: CHAIN OF RESPONSIBILITY (Manejador) -- termina aqui ===


class ManejadorRutaPublica(ManejadorSolicitud):
    # === PATRON GOF: CHAIN OF RESPONSIBILITY (Manejador concreto) -- inicia aqui ===
    """Primer eslabon: las rutas publicas (salud y login) se permiten de
    inmediato y la cadena termina; no hace falta autenticar a nadie."""

    def __init__(self, rutas_publicas: Iterable[str], metodo_y_ruta_login: tuple[str, str]):
        super().__init__()
        self._rutas_publicas = frozenset(rutas_publicas)
        self._login = metodo_y_ruta_login

    def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
        if solicitud.ruta in self._rutas_publicas:
            return Decision.permitir()
        if (solicitud.metodo, solicitud.ruta) == self._login:
            return Decision.permitir()
        return None


class ManejadorAutenticacion(ManejadorSolicitud):
    """Segundo eslabon: exige un JWT valido. Si lo hay, deja los datos del
    usuario (claims) en la solicitud para los eslabones siguientes."""

    def __init__(self, decodificar: Callable[[str], dict[str, Any]]):
        super().__init__()
        self._decodificar = decodificar

    def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
        if not solicitud.authorization.lower().startswith("bearer "):
            return Decision.rechazar(401, "NO_AUTENTICADO", "Falta el header Authorization Bearer")

        token = solicitud.authorization[len("Bearer ") :]
        try:
            solicitud.claims = self._decodificar(token)
        except TokenInvalidoError:
            return Decision.rechazar(401, "TOKEN_INVALIDO", "Token invalido o expirado")
        return None


class ManejadorAutorizacionRol(ManejadorSolicitud):
    """Tercer eslabon: revisa, regla por regla, si la operacion pedida exige un
    rol que el usuario no tiene."""

    def __init__(self, reglas: Iterable[ReglaRol]):
        super().__init__()
        self._reglas = tuple(reglas)

    def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
        rol = (solicitud.claims or {}).get("rol")
        for regla in self._reglas:
            if regla.aplica_a(solicitud) and rol != regla.rol_requerido:
                return Decision.rechazar(
                    403,
                    "ROL_NO_AUTORIZADO",
                    f"Esta operacion requiere rol {regla.rol_requerido}",
                )
        return None


class ManejadorAuditoria(ManejadorSolicitud):
    """Ultimo eslabon: deja constancia de cada acceso autorizado (quien, con
    que rol, que operacion). No decide nada: siempre pasa la peticion."""

    def __init__(self, registrar: Callable[[dict[str, Any]], None]):
        super().__init__()
        self._registrar = registrar

    def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
        claims = solicitud.claims or {}
        self._registrar(
            {
                "usuario_id": claims.get("sub"),
                "rol": claims.get("rol"),
                "metodo": solicitud.metodo,
                "ruta": solicitud.ruta,
            }
        )
        return None

    # === PATRON GOF: CHAIN OF RESPONSIBILITY (Manejador concreto) -- termina aqui ===
