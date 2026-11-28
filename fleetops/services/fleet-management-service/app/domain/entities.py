from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from app.domain.memento_vehiculo import FichaTecnicaMemento


class TipoVehiculo(str, Enum):
    CAMION = "CAMION"
    FURGON = "FURGON"
    MOTO = "MOTO"
    VAN = "VAN"


class EstadoVehiculo(str, Enum):
    DISPONIBLE = "DISPONIBLE"
    EN_RUTA = "EN_RUTA"
    MANTENIMIENTO = "MANTENIMIENTO"
    INACTIVO = "INACTIVO"


class EstadoConductor(str, Enum):
    DISPONIBLE = "DISPONIBLE"
    ASIGNADO = "ASIGNADO"
    INACTIVO = "INACTIVO"


class RolUsuario(str, Enum):
    ADMINISTRADOR = "ADMINISTRADOR"
    OPERADOR = "OPERADOR"


@dataclass
class Vehiculo:
    placa: str
    tipo: TipoVehiculo
    capacidad_kg: float
    id: UUID = field(default_factory=uuid4)
    estado: EstadoVehiculo = EstadoVehiculo.DISPONIBLE
    conductor_id: UUID | None = None
    creado_en: datetime = field(default_factory=lambda: datetime.now(UTC))
    actualizado_en: datetime = field(default_factory=lambda: datetime.now(UTC))

    # --- PATRON GOF: STATE (Contexto) --------------------------------------------------------
    # El vehiculo no decide por si mismo que puede hacer segun su estado: se lo pregunta al
    # objeto de estado que corresponde (ver estados_vehiculo.py). Import local: ese modulo
    # importa este.
    @property
    def comportamiento(self):
        from app.domain.estados_vehiculo import estado_para

        return estado_para(self.estado)

    @property
    def transiciones_permitidas(self) -> list[EstadoVehiculo]:
        return sorted(self.comportamiento.transiciones, key=lambda e: e.value)

    def asignar_conductor(self, conductor_id: UUID) -> None:
        self.comportamiento.asignar_conductor(self, conductor_id)

    def desasignar_conductor(self) -> None:
        self.comportamiento.desasignar_conductor(self)

    def cambiar_estado(self, nuevo: EstadoVehiculo) -> None:
        self.comportamiento.cambiar_a(self, nuevo)

    # --- PATRON GOF: MEMENTO (Originador) ----------------------------------------------------
    def crear_memento(self, motivo: str) -> FichaTecnicaMemento:
        """Guarda una copia congelada de la ficha tecnica (tipo y capacidad)."""
        return FichaTecnicaMemento.crear(self.id, self.tipo, self.capacidad_kg, motivo)

    def restaurar(self, memento: FichaTecnicaMemento) -> None:
        """Vuelve la ficha tecnica a lo que decia el memento."""
        if memento.vehiculo_id != self.id:
            raise ValueError("El memento pertenece a otro vehiculo")
        self.tipo = memento.tipo
        self.capacidad_kg = memento.capacidad_kg
        self.actualizado_en = datetime.now(UTC)


@dataclass
class Conductor:
    nombre: str
    licencia: str
    id: UUID = field(default_factory=uuid4)
    estado: EstadoConductor = EstadoConductor.DISPONIBLE
    creado_en: datetime = field(default_factory=lambda: datetime.now(UTC))
    actualizado_en: datetime = field(default_factory=lambda: datetime.now(UTC))

    def marcar_asignado(self) -> None:
        self.estado = EstadoConductor.ASIGNADO
        self.actualizado_en = datetime.now(UTC)

    def marcar_disponible(self) -> None:
        self.estado = EstadoConductor.DISPONIBLE
        self.actualizado_en = datetime.now(UTC)


@dataclass
class Usuario:
    email: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)
    rol: RolUsuario = RolUsuario.OPERADOR
    activo: bool = True
    creado_en: datetime = field(default_factory=lambda: datetime.now(UTC))
    actualizado_en: datetime = field(default_factory=lambda: datetime.now(UTC))
