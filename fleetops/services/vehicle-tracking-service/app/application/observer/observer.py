from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.application.observer.observadores import ObservadorSSE

logger = get_logger(__name__)


@dataclass(frozen=True)
class EventoTelemetria:
    """Lo que el sujeto le cuenta a sus observadores: una lectura nueva."""

    vehiculo_id: UUID
    latitud: float
    longitud: float
    velocidad_kmh: float
    estado_movimiento: str
    timestamp: datetime
    payload: dict[str, Any]  # el mismo dict que se transmite por SSE

    @classmethod
    def desde_payload(cls, vehiculo_id: UUID, payload: dict[str, Any]) -> EventoTelemetria:
        return cls(
            vehiculo_id=vehiculo_id,
            latitud=payload["latitud"],
            longitud=payload["longitud"],
            velocidad_kmh=payload["velocidad_kmh"],
            estado_movimiento=payload["estado_movimiento"],
            timestamp=datetime.fromisoformat(payload["timestamp"]),
            payload=payload,
        )


class ObservadorTelemetria(ABC):
    # === PATRON GOF: OBSERVER (Observador) -- inicia aqui ===
    """El Observador: cualquier cosa que quiera enterarse cuando llega una lectura
    nueva (difundir por SSE, vigilar la velocidad, llevar estadisticas...). Solo
    implementa actualizar(); no sabe quien mas esta suscrito ni de donde viene el
    evento."""

    @abstractmethod
    async def actualizar(self, evento: EventoTelemetria) -> None: ...

    # === PATRON GOF: OBSERVER (Observador) -- termina aqui ===


class NotificadorTelemetria:
    # === PATRON GOF: OBSERVER (Sujeto) -- inicia aqui ===
    """El Sujeto: mantiene la lista de observadores y los avisa a todos cada vez
    que se publica una lectura. Quien publica (IngestarTelemetria) solo habla con
    el sujeto; agregar o quitar observadores no le cambia nada.

    Cumple tambien el puerto RealtimeBroadcaster (publicar / suscribirse), asi que
    se conecta donde antes iba el difusor SSE sin tocar el caso de uso.

    Un observador que falle NO impide que los demas se enteren ni que la lectura
    se registre: el error se anota y se sigue.
    """

    def __init__(self, difusor_sse: ObservadorSSE | None = None):
        self._observadores: list[ObservadorTelemetria] = []
        self._difusor_sse = difusor_sse
        if difusor_sse is not None:
            self.adjuntar(difusor_sse)

    def adjuntar(self, observador: ObservadorTelemetria) -> None:
        if observador not in self._observadores:
            self._observadores.append(observador)

    def retirar(self, observador: ObservadorTelemetria) -> None:
        if observador in self._observadores:
            self._observadores.remove(observador)

    @property
    def observadores(self) -> tuple[ObservadorTelemetria, ...]:
        return tuple(self._observadores)

    async def notificar(self, evento: EventoTelemetria) -> None:
        for observador in list(self._observadores):
            try:
                await observador.actualizar(evento)
            except Exception:  # un observador roto no debe afectar a los demas
                logger.exception("observador_fallo", observador=type(observador).__name__)

    # --- puerto RealtimeBroadcaster -------------------------------------------------------
    async def publicar(self, vehiculo_id: UUID, payload: dict[str, Any]) -> None:
        await self.notificar(EventoTelemetria.desde_payload(vehiculo_id, payload))

    def suscribirse(self, vehiculo_id: UUID) -> AbstractAsyncContextManager:
        if self._difusor_sse is None:
            raise RuntimeError("Este notificador no tiene un difusor SSE al cual suscribirse")
        return self._difusor_sse.suscribirse(vehiculo_id)

    # === PATRON GOF: OBSERVER (Sujeto) -- termina aqui ===
