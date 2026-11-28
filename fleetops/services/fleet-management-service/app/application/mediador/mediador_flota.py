from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

from app.application.ports.events import EventPublisher
from app.application.ports.repositories import ConductorRepository, VehiculoRepository
from app.domain.entities import Conductor, EstadoConductor, Vehiculo

EVENTO_VEHICULO_SIN_CONDUCTOR = "vehiculo_sin_conductor"
EVENTO_CONDUCTOR_CAMBIO_ESTADO = "conductor_cambio_estado"
EVENTO_CONDUCTOR_ELIMINADO = "conductor_eliminado"


class MediadorFlota(ABC):
    # === PATRON GOF: MEDIATOR (Mediador) -- inicia aqui ===
    """El Mediador: el unico punto por donde se hablan los componentes de la
    flota. Los colegas (gestor de vehiculos, gestor de conductores) no se conocen
    entre si: cuando algo les pasa, se lo avisan al mediador y este decide que
    debe pasarle al otro. Asi las reglas de consistencia entre vehiculos y
    conductores viven en un solo lugar.
    """

    @abstractmethod
    async def notificar(self, emisor: ColegaFlota, evento: str, **datos: Any) -> None: ...

    # === PATRON GOF: MEDIATOR (Mediador) -- termina aqui ===


class ColegaFlota:
    # === PATRON GOF: MEDIATOR (Colega) -- inicia aqui ===
    """El Colega: un componente que solo conoce al mediador (no a los demas
    colegas)."""

    def __init__(self) -> None:
        self._mediador: MediadorFlota | None = None

    def asignar_mediador(self, mediador: MediadorFlota) -> None:
        self._mediador = mediador

    async def _avisar(self, evento: str, **datos: Any) -> None:
        if self._mediador is not None:
            await self._mediador.notificar(self, evento, **datos)


class GestorVehiculos(ColegaFlota):
    """Colega 1: opera sobre los vehiculos."""

    def __init__(self, repo: VehiculoRepository):
        super().__init__()
        self._repo = repo

    async def sin_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None:
        """Avisa (al mediador) que el vehiculo dejo de estar en ruta y quedo sin conductor."""
        await self._avisar(
            EVENTO_VEHICULO_SIN_CONDUCTOR, vehiculo=vehiculo, conductor_id=conductor_id
        )

    async def liberar_asignado_a(self, conductor_id: UUID) -> Vehiculo | None:
        """Libera al vehiculo que tenga asignado a ese conductor (si lo hay)."""
        vehiculo = await self._repo.obtener_por_conductor_id(conductor_id)
        if vehiculo is None:
            return None
        vehiculo.desasignar_conductor()
        return await self._repo.actualizar(vehiculo)


class GestorConductores(ColegaFlota):
    """Colega 2: opera sobre los conductores."""

    def __init__(self, repo: ConductorRepository):
        super().__init__()
        self._repo = repo

    async def cambio_estado(self, conductor: Conductor) -> None:
        """Avisa (al mediador) que el conductor cambio de estado."""
        await self._avisar(EVENTO_CONDUCTOR_CAMBIO_ESTADO, conductor=conductor)

    async def eliminado(self, conductor: Conductor) -> None:
        """Avisa (al mediador) que el conductor esta por eliminarse."""
        await self._avisar(EVENTO_CONDUCTOR_ELIMINADO, conductor=conductor)

    async def liberar(self, conductor_id: UUID) -> Conductor | None:
        """Devuelve a DISPONIBLE al conductor que estaba ASIGNADO a un vehiculo."""
        conductor = await self._repo.obtener_por_id(conductor_id)
        if conductor is None or conductor.estado != EstadoConductor.ASIGNADO:
            return conductor
        conductor.marcar_disponible()
        return await self._repo.actualizar(conductor)


class MediadorOperacionesFlota(MediadorFlota):
    """El Mediador concreto: conoce a los dos colegas y las reglas de consistencia:

    1. Si un vehiculo deja de estar en ruta (a mantenimiento, inactivo o disponible),
       su conductor queda libre.
    2. Si un conductor deja de estar asignado (pasa a disponible o inactivo) o se elimina
       mientras tiene un vehiculo, ese vehiculo queda libre.

    En ambos casos publica 'vehiculo.conductor_desasignado' (el evento que usan los
    otros servicios para saber que el vehiculo quedo sin conductor).
    """

    def __init__(
        self,
        vehiculos: GestorVehiculos,
        conductores: GestorConductores,
        publisher: EventPublisher,
    ):
        self._vehiculos = vehiculos
        self._conductores = conductores
        self._publisher = publisher
        vehiculos.asignar_mediador(self)
        conductores.asignar_mediador(self)

    async def notificar(self, emisor: ColegaFlota, evento: str, **datos: Any) -> None:
        if emisor is self._vehiculos and evento == EVENTO_VEHICULO_SIN_CONDUCTOR:
            vehiculo: Vehiculo = datos["vehiculo"]
            conductor_id: UUID = datos["conductor_id"]
            await self._conductores.liberar(conductor_id)
            await self._publicar_desasignado(vehiculo.id, conductor_id)

        elif emisor is self._conductores and evento == EVENTO_CONDUCTOR_ELIMINADO:
            conductor = datos["conductor"]
            vehiculo_liberado = await self._vehiculos.liberar_asignado_a(conductor.id)
            if vehiculo_liberado is not None:
                await self._publicar_desasignado(vehiculo_liberado.id, conductor.id)

        elif emisor is self._conductores and evento == EVENTO_CONDUCTOR_CAMBIO_ESTADO:
            conductor = datos["conductor"]
            if conductor.estado == EstadoConductor.ASIGNADO:
                return
            vehiculo_liberado = await self._vehiculos.liberar_asignado_a(conductor.id)
            if vehiculo_liberado is not None:
                await self._publicar_desasignado(vehiculo_liberado.id, conductor.id)

    async def _publicar_desasignado(self, vehiculo_id: UUID, conductor_id: UUID) -> None:
        await self._publisher.publicar(
            "vehiculo.conductor_desasignado",
            {"vehiculo_id": str(vehiculo_id), "conductor_id": str(conductor_id)},
        )

    # === PATRON GOF: MEDIATOR (Colega) -- termina aqui ===


def crear_mediador_flota(
    vehiculo_repo: VehiculoRepository,
    conductor_repo: ConductorRepository,
    publisher: EventPublisher,
) -> tuple[MediadorOperacionesFlota, GestorVehiculos, GestorConductores]:
    """Arma el mediador con sus dos colegas ya conectados."""
    vehiculos = GestorVehiculos(vehiculo_repo)
    conductores = GestorConductores(conductor_repo)
    return MediadorOperacionesFlota(vehiculos, conductores, publisher), vehiculos, conductores
