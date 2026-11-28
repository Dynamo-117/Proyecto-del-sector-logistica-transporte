"""Demostracion del patron STATE en fleet-management-service.

Un vehiculo se comporta distinto segun su estado: uno en mantenimiento no puede
recibir conductor, uno inactivo solo puede reactivarse, uno en ruta pierde su
conductor al salir de ruta... En vez de llenar la clase Vehiculo de condicionales
("si esta INACTIVO entonces..."), cada estado es un objeto que sabe que se puede
hacer en el.

El script recorre los cuatro estados, prueba las transiciones permitidas y las
prohibidas, y muestra como un vehiculo cambia de comportamiento al cambiar de
estado. No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/fleet-management-service, con el entorno virtual activo):
    python -m scripts.demo_state
"""

from uuid import uuid4

from app.domain.entities import EstadoVehiculo, TipoVehiculo, Vehiculo
from app.domain.estados_vehiculo import estado_para
from app.domain.exceptions import DomainError


def intentar(descripcion: str, accion) -> None:
    try:
        accion()
        print(f"   {descripcion:<58} permitido")
    except DomainError as error:
        print(f"   {descripcion:<58} RECHAZADO -> {error.codigo}")


def main() -> None:
    print("PATRON STATE -- fleet-management-service\n")

    print("1) Cada estado es un objeto con su propio comportamiento\n")
    print(f"   {'estado':<15}{'clase del objeto':<17}{'puede pasar a':<36}")
    for estado in EstadoVehiculo:
        objeto = estado_para(estado)
        destinos = ", ".join(sorted(e.value for e in objeto.transiciones))
        print(f"   {estado.value:<15}{type(objeto).__name__:<17}{destinos}")

    print("\n2) Un mismo vehiculo cambia de comportamiento al cambiar de estado\n")
    vehiculo = Vehiculo(placa="TRK001", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    print(f"   Vehiculo TRK001 -> {vehiculo.estado.value}: {vehiculo.comportamiento.descripcion}")
    intentar("asignarle un conductor", lambda: vehiculo.asignar_conductor(uuid4()))
    print(
        f"   Ahora esta {vehiculo.estado.value} (objeto {type(vehiculo.comportamiento).__name__})"
    )
    intentar(
        "asignarle OTRO conductor (ya esta en ruta)", lambda: vehiculo.asignar_conductor(uuid4())
    )
    intentar(
        "pasarlo a MANTENIMIENTO", lambda: vehiculo.cambiar_estado(EstadoVehiculo.MANTENIMIENTO)
    )
    print(f"   Al salir de ruta quedo sin conductor: conductor_id = {vehiculo.conductor_id}")
    intentar(
        "asignarle un conductor (esta en mantenimiento)",
        lambda: vehiculo.asignar_conductor(uuid4()),
    )
    intentar(
        "pasarlo directamente a EN_RUTA", lambda: vehiculo.cambiar_estado(EstadoVehiculo.EN_RUTA)
    )
    intentar("pasarlo a INACTIVO", lambda: vehiculo.cambiar_estado(EstadoVehiculo.INACTIVO))
    intentar(
        "pasarlo de INACTIVO a MANTENIMIENTO",
        lambda: vehiculo.cambiar_estado(EstadoVehiculo.MANTENIMIENTO),
    )
    intentar(
        "reactivarlo (INACTIVO -> DISPONIBLE)",
        lambda: vehiculo.cambiar_estado(EstadoVehiculo.DISPONIBLE),
    )
    print(f"   Estado final: {vehiculo.estado.value}")

    print("\n3) El mensaje de error dice a donde si se puede ir\n")
    try:
        Vehiculo("XYZ", TipoVehiculo.MOTO, 80, estado=EstadoVehiculo.INACTIVO).cambiar_estado(
            EstadoVehiculo.EN_RUTA
        )
    except DomainError as error:
        print(f"   {error.mensaje}")

    print("\nRESULTADO: el vehiculo no tiene condicionales por estado; cada estado decide lo suyo.")


if __name__ == "__main__":
    main()
