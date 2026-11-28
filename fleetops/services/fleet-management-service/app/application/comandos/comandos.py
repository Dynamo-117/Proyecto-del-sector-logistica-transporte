from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.ports.repositories import VehiculoRepository
from app.application.use_cases.asignacion_use_cases import (
    AsignarConductorAVehiculo,
    DesasignarConductorDeVehiculo,
)
from app.domain.entities import Vehiculo
from app.domain.exceptions import (
    ConductorNoEncontrado,
    OperacionNoReversible,
    SinOperacionesParaDeshacer,
    VehiculoNoEncontrado,
)


class ReceptorAsignaciones:
    # === PATRON GOF: COMMAND (Receptor) -- inicia aqui ===
    """El Receptor: quien realmente sabe hacer el trabajo (asignar y desasignar
    conductores). Los comandos le piden las cosas; no las hacen ellos. Se arma
    con los casos de uso de la peticion actual."""

    def __init__(
        self,
        vehiculo_repo: VehiculoRepository,
        asignar: AsignarConductorAVehiculo,
        desasignar: DesasignarConductorDeVehiculo,
    ):
        self._vehiculo_repo = vehiculo_repo
        self._asignar = asignar
        self._desasignar = desasignar

    async def conductor_actual(self, vehiculo_id: UUID) -> UUID | None:
        vehiculo = await self._vehiculo_repo.obtener_por_id(vehiculo_id)
        if vehiculo is None:
            raise VehiculoNoEncontrado(f"Vehiculo '{vehiculo_id}' no encontrado")
        return vehiculo.conductor_id

    async def asignar(self, vehiculo_id: UUID, conductor_id: UUID) -> Vehiculo:
        return await self._asignar.ejecutar(vehiculo_id, conductor_id)

    async def desasignar(self, vehiculo_id: UUID) -> Vehiculo:
        return await self._desasignar.ejecutar(vehiculo_id)

    # === PATRON GOF: COMMAND (Receptor) -- termina aqui ===


class Comando(ABC):
    # === PATRON GOF: COMMAND (Comando) -- inicia aqui ===
    """El Comando: una operacion convertida en un objeto. Sabe ejecutarse y
    tambien deshacerse, y recuerda lo necesario para ello (que vehiculo, que
    conductor). Como es un objeto, se puede guardar en un historial, listar y
    deshacer mas tarde, aunque ya haya pasado la peticion que lo ejecuto.
    """

    tipo: str
    hubo_cambio: bool = True

    def __init__(self, vehiculo_id: UUID):
        self.vehiculo_id = vehiculo_id
        self.conductor_id: UUID | None = None

    @property
    @abstractmethod
    def descripcion(self) -> str: ...

    @abstractmethod
    async def ejecutar(self, receptor: ReceptorAsignaciones) -> Vehiculo: ...

    @abstractmethod
    async def deshacer(self, receptor: ReceptorAsignaciones) -> Vehiculo: ...

    # === PATRON GOF: COMMAND (Comando) -- termina aqui ===


class ComandoAsignarConductor(Comando):
    # === PATRON GOF: COMMAND (Comando concreto) -- inicia aqui ===
    tipo = "ASIGNAR_CONDUCTOR"

    def __init__(self, vehiculo_id: UUID, conductor_id: UUID):
        super().__init__(vehiculo_id)
        self.conductor_id = conductor_id

    @property
    def descripcion(self) -> str:
        return f"Asignar el conductor {self.conductor_id} al vehiculo {self.vehiculo_id}"

    async def ejecutar(self, receptor: ReceptorAsignaciones) -> Vehiculo:
        assert self.conductor_id is not None
        # Repetir una asignacion que ya existe no cambia nada: no hay nada que deshacer.
        self.hubo_cambio = await receptor.conductor_actual(self.vehiculo_id) != self.conductor_id
        return await receptor.asignar(self.vehiculo_id, self.conductor_id)

    async def deshacer(self, receptor: ReceptorAsignaciones) -> Vehiculo:
        if await receptor.conductor_actual(self.vehiculo_id) != self.conductor_id:
            raise OperacionNoReversible(
                "No se puede deshacer: el vehiculo ya no tiene asignado a ese conductor"
            )
        return await receptor.desasignar(self.vehiculo_id)


class ComandoDesasignarConductor(Comando):
    tipo = "DESASIGNAR_CONDUCTOR"

    @property
    def descripcion(self) -> str:
        quien = f" (conductor {self.conductor_id})" if self.conductor_id else ""
        return f"Liberar el vehiculo {self.vehiculo_id}{quien}"

    async def ejecutar(self, receptor: ReceptorAsignaciones) -> Vehiculo:
        self.conductor_id = await receptor.conductor_actual(self.vehiculo_id)
        self.hubo_cambio = self.conductor_id is not None  # sin conductor no hay nada que deshacer
        return await receptor.desasignar(self.vehiculo_id)

    async def deshacer(self, receptor: ReceptorAsignaciones) -> Vehiculo:
        if self.conductor_id is None:
            raise OperacionNoReversible("No hay nada que deshacer: el vehiculo no tenia conductor")
        if await receptor.conductor_actual(self.vehiculo_id) is not None:
            raise OperacionNoReversible(
                "No se puede deshacer: el vehiculo ya tiene otro conductor asignado"
            )
        return await receptor.asignar(self.vehiculo_id, self.conductor_id)

    # === PATRON GOF: COMMAND (Comando concreto) -- termina aqui ===


@dataclass(frozen=True)
class RegistroOperacion:
    id: UUID
    tipo: str
    descripcion: str
    vehiculo_id: UUID
    conductor_id: UUID | None
    ejecutada_en: datetime
    deshecha: bool = False
    reversible: bool = True


class InvocadorOperaciones:
    # === PATRON GOF: COMMAND (Invocador) -- inicia aqui ===
    """El Invocador: ejecuta los comandos y lleva el historial. No sabe que hace
    cada comando: solo los ejecuta, los apila y, cuando se lo piden, deshace el
    ultimo. Vive en la memoria del servicio (el historial se reinicia con el
    servicio)."""

    def __init__(self, capacidad: int = 50):
        self._historial: deque[RegistroOperacion] = deque(maxlen=capacidad)
        self._pila: list[tuple[RegistroOperacion, Comando]] = []
        self._capacidad = capacidad

    async def ejecutar(self, comando: Comando, receptor: ReceptorAsignaciones) -> Vehiculo:
        vehiculo = await comando.ejecutar(receptor)
        if comando.hubo_cambio:
            registro = RegistroOperacion(
                id=uuid4(),
                tipo=comando.tipo,
                descripcion=comando.descripcion,
                vehiculo_id=comando.vehiculo_id,
                conductor_id=comando.conductor_id,
                ejecutada_en=datetime.now(UTC),
            )
            self._historial.append(registro)
            self._pila.append((registro, comando))
            del self._pila[: -self._capacidad]
        return vehiculo

    async def deshacer_ultima(
        self, receptor: ReceptorAsignaciones
    ) -> tuple[RegistroOperacion, Vehiculo]:
        if not self._pila:
            raise SinOperacionesParaDeshacer("No hay operaciones para deshacer")
        registro, comando = self._pila[-1]
        try:
            vehiculo = await comando.deshacer(receptor)
        except (OperacionNoReversible, VehiculoNoEncontrado, ConductorNoEncontrado) as error:
            # Ya no hay forma de deshacerla (el vehiculo cambio de conductor o alguno de los
            # dos fue eliminado): se descarta de la pila para no bloquear las anteriores y
            # queda marcada en el historial. Otros errores (p. ej. el conductor esta ocupado
            # ahora) pueden pasar, asi que en ese caso la operacion sigue pendiente.
            self._pila.pop()
            self._actualizar_registro(replace(registro, reversible=False))
            if isinstance(error, OperacionNoReversible):
                raise
            raise OperacionNoReversible(
                "No se puede deshacer: el vehiculo o el conductor ya no existen"
            ) from error
        self._pila.pop()
        deshecha = replace(registro, deshecha=True)
        self._actualizar_registro(deshecha)
        return deshecha, vehiculo

    def _actualizar_registro(self, nuevo: RegistroOperacion) -> None:
        self._historial = deque(
            (nuevo if r.id == nuevo.id else r for r in self._historial),
            maxlen=self._capacidad,
        )

    def historial(self) -> list[RegistroOperacion]:
        """La mas reciente primero."""
        return list(reversed(self._historial))

    @property
    def pendientes_de_deshacer(self) -> int:
        return len(self._pila)

    # === PATRON GOF: COMMAND (Invocador) -- termina aqui ===
