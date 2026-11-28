from __future__ import annotations

from uuid import UUID

from app.application.mediador.mediador_flota import GestorVehiculos
from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.ports.events import EventPublisher
from app.application.ports.repositories import VehiculoRepository
from app.domain.entities import EstadoVehiculo, TipoVehiculo, Vehiculo
from app.domain.exceptions import PlacaDuplicada, VehiculoNoEncontrado


class CrearVehiculo:
    def __init__(self, repo: VehiculoRepository, publisher: EventPublisher):
        self._repo = repo
        self._publisher = publisher

    async def ejecutar(self, placa: str, tipo: TipoVehiculo, capacidad_kg: float) -> Vehiculo:
        existente = await self._repo.obtener_por_placa(placa)
        if existente is not None:
            raise PlacaDuplicada(f"Ya existe un vehiculo con placa '{placa}'")

        vehiculo = Vehiculo(placa=placa, tipo=tipo, capacidad_kg=capacidad_kg)
        vehiculo = await self._repo.crear(vehiculo)

        await self._publisher.publicar(
            "vehiculo.creado",
            {
                "id": str(vehiculo.id),
                "placa": vehiculo.placa,
                "tipo": vehiculo.tipo.value,
                "capacidad_kg": vehiculo.capacidad_kg,
                "estado": vehiculo.estado.value,
            },
        )
        return vehiculo


class ObtenerVehiculo:
    def __init__(self, repo: VehiculoRepository):
        self._repo = repo

    async def ejecutar(self, vehiculo_id: UUID) -> Vehiculo:
        vehiculo = await self._repo.obtener_por_id(vehiculo_id)
        if vehiculo is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")
        return vehiculo


class ListarVehiculos:
    def __init__(self, repo: VehiculoRepository):
        self._repo = repo

    async def ejecutar(self, skip: int = 0, limit: int = 100) -> list[Vehiculo]:
        return await self._repo.listar(skip=skip, limit=limit)


class ActualizarVehiculo:
    """Actualiza un vehiculo. Trabajan juntos varios patrones:
    - State: el cambio de estado lo valida el estado actual del vehiculo
      (p. ej. un vehiculo INACTIVO solo puede pasar a DISPONIBLE).
    - Mediator: si el vehiculo deja de estar en ruta, el mediador libera a su conductor.
    - Memento: antes de cambiar la ficha tecnica (tipo o capacidad) se guarda una copia
      para poder restaurarla.
    """

    def __init__(
        self,
        repo: VehiculoRepository,
        publisher: EventPublisher,
        gestor_vehiculos: GestorVehiculos | None = None,
        historial: HistorialFichaTecnica | None = None,
    ):
        self._repo = repo
        self._publisher = publisher
        self._gestor_vehiculos = gestor_vehiculos
        self._historial = historial

    async def ejecutar(
        self,
        vehiculo_id: UUID,
        tipo: TipoVehiculo | None = None,
        capacidad_kg: float | None = None,
        estado: EstadoVehiculo | None = None,
    ) -> Vehiculo:
        vehiculo = await self._repo.obtener_por_id(vehiculo_id)
        if vehiculo is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")

        conductor_previo = vehiculo.conductor_id
        cambia_ficha = (tipo is not None and tipo != vehiculo.tipo) or (
            capacidad_kg is not None and capacidad_kg != vehiculo.capacidad_kg
        )

        if estado is not None:
            vehiculo.cambiar_estado(estado)  # State: puede lanzar TransicionEstadoInvalida

        memento = (
            vehiculo.crear_memento("Antes de editar la ficha tecnica") if cambia_ficha else None
        )
        if tipo is not None:
            vehiculo.tipo = tipo
        if capacidad_kg is not None:
            vehiculo.capacidad_kg = capacidad_kg

        vehiculo = await self._repo.actualizar(vehiculo)

        if memento is not None and self._historial is not None:
            self._historial.guardar(memento)

        # Mediator: debe ir ANTES de 'vehiculo.actualizado', porque los otros servicios
        # interpretan 'conductor_desasignado' como "vehiculo DISPONIBLE" y luego deben
        # recibir el estado final real.
        if (
            self._gestor_vehiculos is not None
            and conductor_previo is not None
            and vehiculo.conductor_id is None
        ):
            await self._gestor_vehiculos.sin_conductor(vehiculo, conductor_previo)

        await self._publisher.publicar(
            "vehiculo.actualizado",
            {
                "id": str(vehiculo.id),
                "placa": vehiculo.placa,
                "tipo": vehiculo.tipo.value,
                "capacidad_kg": vehiculo.capacidad_kg,
                "estado": vehiculo.estado.value,
            },
        )
        return vehiculo


class EliminarVehiculo:
    """Elimina un vehiculo. Si tenia conductor, el mediador lo libera (antes quedaba ASIGNADO
    para siempre); y se avisa a los demas servicios que el vehiculo sale de la operacion, para
    que dejen de ofrecerlo (INACTIVO) en lugar de seguir viendolo disponible."""

    def __init__(
        self,
        repo: VehiculoRepository,
        publisher: EventPublisher | None = None,
        gestor_vehiculos: GestorVehiculos | None = None,
        historial: HistorialFichaTecnica | None = None,
    ):
        self._repo = repo
        self._publisher = publisher
        self._gestor_vehiculos = gestor_vehiculos
        self._historial = historial

    async def ejecutar(self, vehiculo_id: UUID) -> None:
        vehiculo = await self._repo.obtener_por_id(vehiculo_id)
        if vehiculo is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")

        if self._gestor_vehiculos is not None and vehiculo.conductor_id is not None:
            await self._gestor_vehiculos.sin_conductor(vehiculo, vehiculo.conductor_id)
        if self._publisher is not None:
            await self._publisher.publicar(
                "vehiculo.actualizado",
                {
                    "id": str(vehiculo.id),
                    "placa": vehiculo.placa,
                    "tipo": vehiculo.tipo.value,
                    "capacidad_kg": vehiculo.capacidad_kg,
                    "estado": EstadoVehiculo.INACTIVO.value,
                },
            )
        await self._repo.eliminar(vehiculo_id)
        if self._historial is not None:
            self._historial.olvidar(vehiculo_id)
