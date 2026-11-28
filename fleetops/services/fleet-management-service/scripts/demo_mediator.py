"""Demostracion del patron MEDIATOR en fleet-management-service.

Vehiculos y conductores estan relacionados: un conductor asignado tiene un
vehiculo en ruta y viceversa. Si cada uno tuviera que conocer al otro para
mantenerlos coherentes, quedarian enredados. Con Mediator, los dos (los
"colegas") solo hablan con un mediador, y las reglas de consistencia viven ahi:

  1. Si un vehiculo deja de estar en ruta, su conductor queda libre.
  2. Si un conductor deja de estar asignado, su vehiculo queda libre.

El script lo muestra con repositorios en memoria y deja ver los eventos que se
publican (y su orden). No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/fleet-management-service, con el entorno virtual activo):
    python -m scripts.demo_mediator
"""

import asyncio

from app.application.mediador.mediador_flota import crear_mediador_flota
from app.application.use_cases.asignacion_use_cases import AsignarConductorAVehiculo
from app.application.use_cases.conductor_use_cases import ActualizarConductor
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo
from app.domain.entities import (
    Conductor,
    EstadoConductor,
    EstadoVehiculo,
    TipoVehiculo,
    Vehiculo,
)
from tests.unit.fakes import FakeConductorRepository, FakeEventPublisher, FakeVehiculoRepository


async def estado(vehiculo: Vehiculo, conductor: Conductor, publicador: FakeEventPublisher) -> None:
    eventos = ", ".join(clave for clave, _ in publicador.eventos) or "(ninguno)"
    print(
        f"   vehiculo {vehiculo.placa}: {vehiculo.estado.value:<14} conductor_id: "
        f"{'asignado' if vehiculo.conductor_id else 'ninguno':<9}"
        f"| conductor {conductor.nombre}: {conductor.estado.value:<11}"
    )
    print(f"   eventos publicados: {eventos}")
    publicador.eventos.clear()


async def asignar(vehiculos, conductores, publicador, vehiculo, conductor) -> None:
    await AsignarConductorAVehiculo(vehiculos, conductores, publicador).ejecutar(
        vehiculo.id, conductor.id
    )


async def main() -> None:
    vehiculos, conductores, publicador = (
        FakeVehiculoRepository(),
        FakeConductorRepository(),
        FakeEventPublisher(),
    )
    mediador, gestor_vehiculos, gestor_conductores = crear_mediador_flota(
        vehiculos, conductores, publicador
    )
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="TRK001", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    )
    conductor = await conductores.crear(Conductor(nombre="Ana", licencia="LIC-1"))

    print("PATRON MEDIATOR -- fleet-management-service\n")
    print("Los colegas solo conocen al mediador, no se conocen entre si:")
    print(f"   mediador: {type(mediador).__name__}")
    print(f"   colegas : {type(gestor_vehiculos).__name__} y {type(gestor_conductores).__name__}\n")

    print("1) Estado inicial: Ana conduce TRK001\n")
    await asignar(vehiculos, conductores, publicador, vehiculo, conductor)
    await estado(vehiculo, conductor, publicador)

    print("\n2) El vehiculo pasa a MANTENIMIENTO: el mediador libera a Ana\n")
    await ActualizarVehiculo(vehiculos, publicador, gestor_vehiculos).ejecutar(
        vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO
    )
    await estado(vehiculo, conductor, publicador)
    print("   (el evento de desasignacion sale ANTES que el de actualizacion, para que los")
    print("    otros servicios queden con el estado final correcto: MANTENIMIENTO)")

    print("\n3) El vehiculo vuelve al servicio y se reasigna; ahora Ana pasa a INACTIVA\n")
    await ActualizarVehiculo(vehiculos, publicador, gestor_vehiculos).ejecutar(
        vehiculo.id, estado=EstadoVehiculo.DISPONIBLE
    )
    await asignar(vehiculos, conductores, publicador, vehiculo, conductor)
    publicador.eventos.clear()
    await ActualizarConductor(conductores, gestor_conductores).ejecutar(
        conductor.id, estado=EstadoConductor.INACTIVO
    )
    await estado(vehiculo, conductor, publicador)

    print("\n4) Un cambio que no afecta la relacion no dispara nada (solo el nombre)\n")
    await ActualizarConductor(conductores, gestor_conductores).ejecutar(
        conductor.id, nombre="Ana Maria"
    )
    await estado(vehiculo, conductor, publicador)

    print("\nRESULTADO: las reglas entre vehiculos y conductores viven en un solo lugar y")
    print("ninguno de los dos conoce al otro.")


if __name__ == "__main__":
    asyncio.run(main())
