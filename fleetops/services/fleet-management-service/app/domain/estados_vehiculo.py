from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from app.domain.entities import EstadoVehiculo
from app.domain.exceptions import TransicionEstadoInvalida, VehiculoNoDisponible

if TYPE_CHECKING:
    from app.domain.entities import Vehiculo


class EstadoVehiculoState(ABC):
    # === PATRON GOF: STATE (Estado) -- inicia aqui ===
    """El Estado: el COMPORTAMIENTO de un vehiculo segun su situacion actual. Cada
    estado concreto sabe a que estados se puede pasar, si admite asignarle un
    conductor y que pasa al liberarlo. El Contexto (Vehiculo) no tiene condicionales
    por estado: le delega la decision al objeto de estado que corresponde.
    """

    estado: EstadoVehiculo
    descripcion: str
    transiciones: frozenset[EstadoVehiculo]  # a que estados se puede pasar con un cambio manual

    def puede_pasar_a(self, nuevo: EstadoVehiculo) -> bool:
        return nuevo == self.estado or nuevo in self.transiciones

    def cambiar_a(self, vehiculo: Vehiculo, nuevo: EstadoVehiculo) -> None:
        if nuevo == self.estado:
            return
        if not self.puede_pasar_a(nuevo):
            permitidos = ", ".join(sorted(e.value for e in self.transiciones)) or "ninguno"
            raise TransicionEstadoInvalida(
                f"Un vehiculo {self.estado.value} no puede pasar a {nuevo.value}. "
                f"Estados permitidos desde aqui: {permitidos}"
            )
        self._salir(vehiculo)
        vehiculo.estado = nuevo
        vehiculo.actualizado_en = datetime.now(UTC)

    def _salir(self, vehiculo: Vehiculo) -> None:  # noqa: B027 - gancho opcional (hook)
        """Gancho: lo que hay que hacer al abandonar este estado (nada por defecto)."""

    @abstractmethod
    def asignar_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None: ...

    def desasignar_conductor(self, vehiculo: Vehiculo) -> None:
        vehiculo.conductor_id = None
        vehiculo.actualizado_en = datetime.now(UTC)

    # === PATRON GOF: STATE (Estado) -- termina aqui ===


class Disponible(EstadoVehiculoState):
    # === PATRON GOF: STATE (Estado concreto) -- inicia aqui ===
    estado = EstadoVehiculo.DISPONIBLE
    descripcion = "Libre y sin conductor: listo para recibir una asignacion"
    transiciones = frozenset({EstadoVehiculo.MANTENIMIENTO, EstadoVehiculo.INACTIVO})

    def asignar_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None:
        vehiculo.conductor_id = conductor_id
        vehiculo.estado = EstadoVehiculo.EN_RUTA
        vehiculo.actualizado_en = datetime.now(UTC)


class EnRuta(EstadoVehiculoState):
    estado = EstadoVehiculo.EN_RUTA
    descripcion = "Con un conductor asignado y en operacion"
    transiciones = frozenset(
        {EstadoVehiculo.DISPONIBLE, EstadoVehiculo.MANTENIMIENTO, EstadoVehiculo.INACTIVO}
    )

    def _salir(self, vehiculo: Vehiculo) -> None:
        # Un vehiculo solo tiene conductor mientras esta EN_RUTA: al salir queda libre.
        vehiculo.conductor_id = None

    def asignar_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None:
        raise VehiculoNoDisponible(
            f"Vehiculo '{vehiculo.id}' no esta disponible para asignacion (ya esta en ruta)"
        )

    def desasignar_conductor(self, vehiculo: Vehiculo) -> None:
        vehiculo.conductor_id = None
        vehiculo.estado = EstadoVehiculo.DISPONIBLE
        vehiculo.actualizado_en = datetime.now(UTC)


class EnMantenimiento(EstadoVehiculoState):
    estado = EstadoVehiculo.MANTENIMIENTO
    descripcion = "En el taller: no se le puede asignar conductor ni carga"
    transiciones = frozenset({EstadoVehiculo.DISPONIBLE, EstadoVehiculo.INACTIVO})

    def asignar_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None:
        raise VehiculoNoDisponible(
            f"Vehiculo '{vehiculo.id}' no esta disponible para asignacion (en mantenimiento)"
        )


class Inactivo(EstadoVehiculoState):
    estado = EstadoVehiculo.INACTIVO
    descripcion = "Fuera de la operacion: solo puede reactivarse"
    transiciones = frozenset({EstadoVehiculo.DISPONIBLE})

    def asignar_conductor(self, vehiculo: Vehiculo, conductor_id: UUID) -> None:
        raise VehiculoNoDisponible(
            f"Vehiculo '{vehiculo.id}' no esta disponible para asignacion (inactivo)"
        )

    # === PATRON GOF: STATE (Estado concreto) -- termina aqui ===


_ESTADOS: dict[EstadoVehiculo, EstadoVehiculoState] = {
    s.estado: s for s in (Disponible(), EnRuta(), EnMantenimiento(), Inactivo())
}


def estado_para(estado: EstadoVehiculo) -> EstadoVehiculoState:
    """Entrega el objeto de estado que corresponde a un valor del enum."""
    return _ESTADOS[estado]
