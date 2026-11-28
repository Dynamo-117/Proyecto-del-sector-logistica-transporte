from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from app.domain.entities import TipoVehiculo


@dataclass(frozen=True)
class FichaTecnicaMemento:
    # === PATRON GOF: MEMENTO (Memento) -- inicia aqui ===
    """El Memento: una copia congelada (inmutable) de la ficha tecnica de un
    vehiculo (tipo y capacidad) en un momento dado. Solo el Originador (Vehiculo)
    sabe usar su contenido para restaurarse; quien lo guarda (el Cuidador) solo lo
    almacena y puede leer su etiqueta (cuando y por que se guardo), nunca
    modificarlo.

    El estado operativo (DISPONIBLE, EN_RUTA...) y el conductor NO forman parte de
    la ficha: los gobiernan el State y el Mediator, y devolverlos a un valor viejo
    dejaria la flota inconsistente.
    """

    vehiculo_id: UUID
    tipo: TipoVehiculo
    capacidad_kg: float
    motivo: str
    guardado_en: datetime

    @classmethod
    def crear(
        cls, vehiculo_id: UUID, tipo: TipoVehiculo, capacidad_kg: float, motivo: str
    ) -> FichaTecnicaMemento:
        return cls(vehiculo_id, tipo, capacidad_kg, motivo, datetime.now(UTC))

    # === PATRON GOF: MEMENTO (Memento) -- termina aqui ===
