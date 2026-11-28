from __future__ import annotations

from uuid import UUID

from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.ports.events import EventPublisher
from app.application.ports.repositories import VehiculoRepository
from app.domain.entities import Vehiculo
from app.domain.exceptions import SinHistorial, VehiculoNoEncontrado
from app.domain.memento_vehiculo import FichaTecnicaMemento


class ListarHistorialFicha:
    """Las versiones anteriores de la ficha tecnica de un vehiculo (Memento)."""

    def __init__(self, repo: VehiculoRepository, historial: HistorialFichaTecnica):
        self._repo = repo
        self._historial = historial

    async def ejecutar(self, vehiculo_id: UUID) -> list[FichaTecnicaMemento]:
        if await self._repo.obtener_por_id(vehiculo_id) is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")
        return self._historial.listar(vehiculo_id)


class RestaurarFichaTecnica:
    """Devuelve la ficha tecnica del vehiculo (tipo y capacidad) a la version
    anterior guardada, y avisa a los demas servicios con 'vehiculo.actualizado'."""

    def __init__(
        self,
        repo: VehiculoRepository,
        publisher: EventPublisher,
        historial: HistorialFichaTecnica,
    ):
        self._repo = repo
        self._publisher = publisher
        self._historial = historial

    async def ejecutar(self, vehiculo_id: UUID) -> Vehiculo:
        vehiculo = await self._repo.obtener_por_id(vehiculo_id)
        if vehiculo is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")

        versiones = self._historial.listar(vehiculo_id)
        if not versiones:
            raise SinHistorial(f"El vehiculo '{vehiculo_id}' no tiene versiones anteriores")

        vehiculo.restaurar(versiones[0])
        vehiculo = await self._repo.actualizar(vehiculo)
        self._historial.retirar_ultimo(vehiculo_id)  # solo si se pudo guardar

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
