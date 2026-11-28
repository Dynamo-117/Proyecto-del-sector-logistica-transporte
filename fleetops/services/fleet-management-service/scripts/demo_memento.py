"""Demostracion del patron MEMENTO en fleet-management-service.

Editar la ficha tecnica de un vehiculo (tipo y capacidad) es facil de hacer mal:
un numero equivocado y el dato anterior se pierde. Con Memento, antes de cada
edicion el vehiculo (Originador) crea una copia congelada de su ficha (Memento) y
un historial (Cuidador) la guarda; asi se puede volver a cualquier version
anterior sin exponer ni duplicar la logica interna del vehiculo.

El script edita un vehiculo varias veces, lista las versiones guardadas y las
restaura una a una. No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/fleet-management-service, con el entorno virtual activo):
    python -m scripts.demo_memento
"""

import asyncio
from dataclasses import FrozenInstanceError

from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.use_cases.ficha_use_cases import ListarHistorialFicha, RestaurarFichaTecnica
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo
from app.domain.entities import EstadoVehiculo, TipoVehiculo, Vehiculo
from tests.unit.fakes import FakeEventPublisher, FakeVehiculoRepository


def ficha(vehiculo: Vehiculo) -> str:
    return f"{vehiculo.tipo.value}, {vehiculo.capacidad_kg:.0f} kg (estado {vehiculo.estado.value})"


async def main() -> None:
    repo, publicador, historial = (
        FakeVehiculoRepository(),
        FakeEventPublisher(),
        HistorialFichaTecnica(),
    )
    vehiculo = await repo.crear(
        Vehiculo(placa="TRK001", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    )
    actualizar = ActualizarVehiculo(repo, publicador, historial=historial)

    print("PATRON MEMENTO -- fleet-management-service\n")
    print(f"Ficha inicial : {ficha(vehiculo)}\n")

    print("1) Tres ediciones; antes de cada una el vehiculo guarda un memento\n")
    await actualizar.ejecutar(vehiculo.id, capacidad_kg=1500)
    print(f"   edicion 1 -> {ficha(vehiculo)}")
    await actualizar.ejecutar(vehiculo.id, tipo=TipoVehiculo.FURGON, capacidad_kg=900)
    print(f"   edicion 2 -> {ficha(vehiculo)}")
    await actualizar.ejecutar(vehiculo.id, capacidad_kg=99999)  # un error de digitacion
    print(f"   edicion 3 -> {ficha(vehiculo)}   <- numero equivocado")
    await actualizar.ejecutar(vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO)
    print("   (cambiar solo el estado NO guarda memento: no es parte de la ficha)\n")

    print("2) El historial (Cuidador) guarda las versiones, la mas reciente primero\n")
    versiones = await ListarHistorialFicha(repo, historial).ejecutar(vehiculo.id)
    for numero, v in enumerate(versiones, start=1):
        print(f"   version {numero}: {v.tipo.value}, {v.capacidad_kg:.0f} kg  ({v.motivo})")

    print("\n3) El memento es inmutable: nadie puede alterarlo despues de guardado")
    try:
        versiones[0].capacidad_kg = 1  # type: ignore[misc]
    except FrozenInstanceError:
        print("   versiones[0].capacidad_kg = 1  ->  FrozenInstanceError")

    print("\n4) Restaurar deshace las ediciones de a una\n")
    restaurar = RestaurarFichaTecnica(repo, publicador, historial)
    for _ in range(3):
        await restaurar.ejecutar(vehiculo.id)
        print(f"   restaurar -> {ficha(vehiculo)}")
    print(f"   quedan {len(historial.listar(vehiculo.id))} versiones guardadas")

    print("\n   Nota: el estado (MANTENIMIENTO) no cambio al restaurar; lo gobierna el State.")
    print("\nRESULTADO: la ficha tecnica se puede devolver a cualquier version anterior sin")
    print("que el historial conozca los detalles internos del vehiculo.")


if __name__ == "__main__":
    asyncio.run(main())
