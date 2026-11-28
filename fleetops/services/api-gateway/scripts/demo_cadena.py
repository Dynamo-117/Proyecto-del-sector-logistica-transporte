"""Demostracion del patron CHAIN OF RESPONSIBILITY en api-gateway.

Cada peticion que llega al gateway recorre una cadena de eslabones; cada eslabon
revisa UNA cosa y resuelve la peticion o la pasa al siguiente:

    ruta publica -> autenticacion (JWT) -> autorizacion por rol -> auditoria

El script envia varias peticiones a la cadena real del gateway y muestra en
que eslabon se resolvio cada una. Al final agrega un eslabon nuevo (horario de
mantenimiento) sin tocar ninguno de los existentes.
No requiere que los servicios esten corriendo.

Uso (desde services/api-gateway, con el entorno virtual activo):
    python -m scripts.demo_cadena
"""

import logging

import jwt
import structlog

from app.api.middleware import construir_cadena_acceso
from app.application.cadena.manejadores import (
    Decision,
    ManejadorSolicitud,
    SolicitudEntrante,
)

CLAVE = "clave-de-demostracion"

# El eslabon de auditoria escribe en el log; aqui se silencia para no mezclarlo con la tabla.
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING))


def token(rol: str) -> str:
    return jwt.encode({"sub": f"usuario-{rol.lower()}", "rol": rol}, CLAVE, algorithm="HS256")


def _con_traza(eslabon: ManejadorSolicitud, recorrido: list[str]):
    original = eslabon.manejar
    nombre = type(eslabon).__name__.removeprefix("Manejador")

    def manejar(solicitud: SolicitudEntrante) -> Decision:
        recorrido.append(nombre)
        return original(solicitud)

    return manejar


def trazar(cadena: ManejadorSolicitud) -> list[str]:
    """Hace que cada eslabon anote su nombre cuando recibe la peticion."""
    recorrido: list[str] = []
    eslabon: ManejadorSolicitud | None = cadena
    while eslabon is not None:
        eslabon.manejar = _con_traza(eslabon, recorrido)  # type: ignore[method-assign]
        eslabon = eslabon._siguiente
    return recorrido


def probar(cadena: ManejadorSolicitud, recorrido: list[str], titulo: str, **datos: str) -> None:
    recorrido.clear()
    decision = cadena.manejar(SolicitudEntrante(**datos))
    resultado = (
        "PERMITIDA" if decision.permitida else f"RECHAZADA {decision.status_code} {decision.codigo}"
    )
    print(f"   {titulo:<46} {' > '.join(recorrido):<66} {resultado}")


def main() -> None:
    print("PATRON CHAIN OF RESPONSIBILITY -- api-gateway\n")
    print("1) Cadena real del gateway: ruta publica > autenticacion > rol > auditoria\n")
    cadena = construir_cadena_acceso(CLAVE)
    recorrido = trazar(cadena)
    print(f"   {'peticion':<46} {'eslabones que la vieron':<66} resultado")
    print("   " + "-" * 128)
    probar(cadena, recorrido, "GET /health (publica)", metodo="GET", ruta="/health")
    probar(
        cadena, recorrido, "GET /fleet/vehiculos sin token", metodo="GET", ruta="/fleet/vehiculos"
    )
    probar(
        cadena,
        recorrido,
        "GET /fleet/vehiculos con token falso",
        metodo="GET",
        ruta="/fleet/vehiculos",
        authorization="Bearer falso",
    )
    probar(
        cadena,
        recorrido,
        "GET /fleet/vehiculos (OPERADOR)",
        metodo="GET",
        ruta="/fleet/vehiculos",
        authorization=f"Bearer {token('OPERADOR')}",
    )
    probar(
        cadena,
        recorrido,
        "DELETE /fleet/vehiculos/1 (OPERADOR)",
        metodo="DELETE",
        ruta="/fleet/vehiculos/1",
        authorization=f"Bearer {token('OPERADOR')}",
    )
    probar(
        cadena,
        recorrido,
        "DELETE /fleet/vehiculos/1 (ADMINISTRADOR)",
        metodo="DELETE",
        ruta="/fleet/vehiculos/1",
        authorization=f"Bearer {token('ADMINISTRADOR')}",
    )
    probar(
        cadena,
        recorrido,
        "POST .../restaurar (OPERADOR)",
        metodo="POST",
        ruta="/fleet/vehiculos/1/restaurar",
        authorization=f"Bearer {token('OPERADOR')}",
    )

    print("\n2) Se agrega un eslabon NUEVO sin modificar los existentes\n")

    class ManejadorMantenimientoProgramado(ManejadorSolicitud):
        def _procesar(self, solicitud: SolicitudEntrante) -> Decision | None:
            if solicitud.ruta.startswith("/navigation"):
                return Decision.rechazar(503, "EN_MANTENIMIENTO", "Navegacion en mantenimiento")
            return None

    nuevo = ManejadorMantenimientoProgramado()
    nuevo.encadenar(construir_cadena_acceso(CLAVE))
    recorrido2 = trazar(nuevo)
    probar(
        nuevo,
        recorrido2,
        "GET /navigation/rutas (eslabon nuevo)",
        metodo="GET",
        ruta="/navigation/rutas",
        authorization=f"Bearer {token('ADMINISTRADOR')}",
    )
    probar(
        nuevo,
        recorrido2,
        "GET /fleet/vehiculos (sigue igual)",
        metodo="GET",
        ruta="/fleet/vehiculos",
        authorization=f"Bearer {token('OPERADOR')}",
    )

    print("\nRESULTADO: cada eslabon decide una sola cosa y la cadena crece sin tocar el resto.")


if __name__ == "__main__":
    main()
