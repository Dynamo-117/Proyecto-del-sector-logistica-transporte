from __future__ import annotations

from collections import deque
from uuid import UUID

from app.domain.memento_vehiculo import FichaTecnicaMemento


class HistorialFichaTecnica:
    # === PATRON GOF: MEMENTO (Cuidador) -- inicia aqui ===
    """El Cuidador: guarda los mementos de cada vehiculo (los mas recientes, hasta
    un maximo) y los entrega cuando se pide deshacer. No mira ni modifica su
    contenido: solo los almacena en orden.

    Vive en la memoria del servicio: el historial se reinicia si el servicio se
    reinicia.
    """

    def __init__(self, capacidad_por_vehiculo: int = 20):
        self._capacidad = capacidad_por_vehiculo
        self._por_vehiculo: dict[UUID, deque[FichaTecnicaMemento]] = {}

    def guardar(self, memento: FichaTecnicaMemento) -> None:
        pila = self._por_vehiculo.setdefault(memento.vehiculo_id, deque(maxlen=self._capacidad))
        pila.append(memento)

    def listar(self, vehiculo_id: UUID) -> list[FichaTecnicaMemento]:
        """Del mas reciente al mas antiguo."""
        return list(reversed(self._por_vehiculo.get(vehiculo_id, ())))

    def olvidar(self, vehiculo_id: UUID) -> None:
        """Borra todas las versiones de un vehiculo (por ejemplo, al eliminarlo)."""
        self._por_vehiculo.pop(vehiculo_id, None)

    def retirar_ultimo(self, vehiculo_id: UUID) -> FichaTecnicaMemento | None:
        pila = self._por_vehiculo.get(vehiculo_id)
        return pila.pop() if pila else None

    # === PATRON GOF: MEMENTO (Cuidador) -- termina aqui ===
