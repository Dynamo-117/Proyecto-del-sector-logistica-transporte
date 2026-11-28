"""Demostracion del patron COMMAND en fleet-management-service.

Asignar o liberar un conductor es una operacion; con Command esa operacion se
convierte en un OBJETO (un comando) que sabe ejecutarse y deshacerse. Como es un
objeto, se puede guardar en un historial, listar y deshacer mas tarde:

  Cliente -> Invocador -> Comando -> Receptor (quien hace el trabajo de verdad)

El script ejecuta varias operaciones, las lista, deshace la ultima (como lo hace
el boton "Deshacer" del frontend) y prueba los casos en que no se puede deshacer.
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/fleet-management-service, con el entorno virtual activo):
    python -m scripts.demo_command
"""

import asyncio

from app.application.comandos.comandos import (
    ComandoAsignarConductor,
    ComandoDesasignarConductor,
    InvocadorOperaciones,
    ReceptorAsignaciones,
)
from app.application.use_cases.asignacion_use_cases import (
    AsignarConductorAVehiculo,
    DesasignarConductorDeVehiculo,
)
from app.domain.entities import Conductor, TipoVehiculo, Vehiculo
from app.domain.exceptions import DomainError
from tests.unit.fakes import FakeConductorRepository, FakeEventPublisher, FakeVehiculoRepository


def situacion(vehiculos: list[Vehiculo], nombres: dict) -> str:
    return "  |  ".join(
        f"{v.placa}: {nombres.get(v.conductor_id, 'sin conductor')} ({v.estado.value})"
        for v in vehiculos
    )


async def main() -> None:
    repo_v, repo_c, publicador = (
        FakeVehiculoRepository(),
        FakeConductorRepository(),
        FakeEventPublisher(),
    )
    receptor = ReceptorAsignaciones(
        repo_v,
        AsignarConductorAVehiculo(repo_v, repo_c, publicador),
        DesasignarConductorDeVehiculo(repo_v, repo_c, publicador),
    )
    invocador = InvocadorOperaciones()
    camion = await repo_v.crear(
        Vehiculo(placa="TRK001", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    )
    furgon = await repo_v.crear(
        Vehiculo(placa="VAN002", tipo=TipoVehiculo.FURGON, capacidad_kg=500)
    )
    ana = await repo_c.crear(Conductor(nombre="Ana", licencia="L1"))
    beto = await repo_c.crear(Conductor(nombre="Beto", licencia="L2"))
    nombres = {ana.id: "Ana", beto.id: "Beto"}
    flota = [camion, furgon]

    print("PATRON COMMAND -- fleet-management-service\n")

    print("1) Cada operacion se ejecuta como un comando y queda en el historial\n")
    await invocador.ejecutar(ComandoAsignarConductor(camion.id, ana.id), receptor)
    await invocador.ejecutar(ComandoAsignarConductor(furgon.id, beto.id), receptor)
    await invocador.ejecutar(ComandoDesasignarConductor(camion.id), receptor)
    print(f"   {situacion(flota, nombres)}\n")
    print(f"   {'operacion':<22}{'vehiculo':<10}conductor")
    for registro in invocador.historial():
        placa = {camion.id: "TRK001", furgon.id: "VAN002"}[registro.vehiculo_id]
        conductor = nombres.get(registro.conductor_id, "-")
        print(f"   {registro.tipo:<22}{placa:<10}{conductor}")

    print("\n2) Deshacer la ultima (liberar a Ana de TRK001 -> vuelve a asignarla)\n")
    registro, _ = await invocador.deshacer_ultima(receptor)
    print(f"   deshecho: {registro.tipo}")
    print(f"   {situacion(flota, nombres)}")

    print("\n3) Deshacer otra vez (la asignacion de Beto a VAN002 -> se libera)\n")
    registro, _ = await invocador.deshacer_ultima(receptor)
    print(f"   deshecho: {registro.tipo}")
    print(f"   {situacion(flota, nombres)}")

    print("\n4) Casos en los que NO se puede deshacer, y por que\n")
    await receptor.desasignar(camion.id)  # alguien libera TRK001 sin pasar por el invocador
    await receptor.asignar(camion.id, beto.id)  # y lo asigna a otro conductor
    try:
        await invocador.deshacer_ultima(receptor)
    except DomainError as error:
        print(f"   {error.codigo}: {error.mensaje}")
    print(f"   (la operacion sigue pendiente: {invocador.pendientes_de_deshacer})")

    vacio = InvocadorOperaciones()
    try:
        await vacio.deshacer_ultima(receptor)
    except DomainError as error:
        print(f"   {error.codigo}: {error.mensaje}")

    print("\nRESULTADO: las operaciones son objetos: se registran, se listan y se deshacen.")


if __name__ == "__main__":
    asyncio.run(main())
