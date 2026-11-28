from __future__ import annotations

from collections import deque
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.application.observer.observer import (
    EventoTelemetria,
    NotificadorTelemetria,
    ObservadorTelemetria,
)
from app.application.ports.realtime import RealtimeBroadcaster

LIMITE_VELOCIDAD_KMH = 100.0


class ObservadorSSE(ObservadorTelemetria):
    # === PATRON GOF: OBSERVER (Observador concreto) -- inicia aqui ===
    """Observador concreto 1: reparte cada lectura a los clientes conectados por
    SSE. Es el difusor en tiempo real que el servicio ya tenia, ahora convertido
    en un observador mas."""

    def __init__(self, difusor: RealtimeBroadcaster):
        self._difusor = difusor

    async def actualizar(self, evento: EventoTelemetria) -> None:
        await self._difusor.publicar(evento.vehiculo_id, evento.payload)

    def suscribirse(self, vehiculo_id: UUID) -> AbstractAsyncContextManager:
        return self._difusor.suscribirse(vehiculo_id)


@dataclass(frozen=True)
class AlertaVelocidad:
    vehiculo_id: UUID
    velocidad_kmh: float
    limite_kmh: float
    latitud: float
    longitud: float
    timestamp: datetime


class ObservadorExcesoVelocidad(ObservadorTelemetria):
    """Observador concreto 2: vigila la velocidad. Registra una alerta cuando un
    vehiculo pasa el limite y no vuelve a registrar otra hasta que baje del limite
    y lo vuelva a superar (una alerta por episodio, no una por lectura)."""

    def __init__(self, limite_kmh: float = LIMITE_VELOCIDAD_KMH, capacidad: int = 200):
        self.limite_kmh = limite_kmh
        self._alertas: deque[AlertaVelocidad] = deque(maxlen=capacidad)
        self._en_exceso: set[UUID] = set()

    async def actualizar(self, evento: EventoTelemetria) -> None:
        if evento.velocidad_kmh > self.limite_kmh:
            if evento.vehiculo_id not in self._en_exceso:
                self._en_exceso.add(evento.vehiculo_id)
                self._alertas.append(
                    AlertaVelocidad(
                        vehiculo_id=evento.vehiculo_id,
                        velocidad_kmh=evento.velocidad_kmh,
                        limite_kmh=self.limite_kmh,
                        latitud=evento.latitud,
                        longitud=evento.longitud,
                        timestamp=evento.timestamp,
                    )
                )
        else:
            self._en_exceso.discard(evento.vehiculo_id)

    def recientes(self, limite: int = 50) -> list[AlertaVelocidad]:
        """Las alertas mas nuevas primero."""
        return list(reversed(self._alertas))[:limite]

    @property
    def total(self) -> int:
        return len(self._alertas)

    @property
    def vehiculos_en_exceso(self) -> int:
        return len(self._en_exceso)


@dataclass
class ResumenEstadisticas:
    lecturas_recibidas: int = 0
    vehiculos_reportando: int = 0
    en_movimiento: int = 0
    detenidos: int = 0


class ObservadorEstadisticas(ObservadorTelemetria):
    """Observador concreto 3: lleva la cuenta de lo que llega: lecturas totales,
    cuantos vehiculos han reportado y cuantos estan hoy en movimiento o detenidos
    (segun su ultima lectura)."""

    def __init__(self) -> None:
        self._lecturas = 0
        self._ultimo_estado: dict[UUID, str] = {}

    async def actualizar(self, evento: EventoTelemetria) -> None:
        self._lecturas += 1
        self._ultimo_estado[evento.vehiculo_id] = evento.estado_movimiento

    def resumen(self) -> ResumenEstadisticas:
        estados = list(self._ultimo_estado.values())
        return ResumenEstadisticas(
            lecturas_recibidas=self._lecturas,
            vehiculos_reportando=len(estados),
            en_movimiento=estados.count("EN_MOVIMIENTO"),
            detenidos=estados.count("DETENIDO"),
        )

    # === PATRON GOF: OBSERVER (Observador concreto) -- termina aqui ===


@dataclass
class SistemaNotificacion:
    """El conjunto ya armado: el sujeto y los observadores que hay que consultar."""

    notificador: NotificadorTelemetria
    velocidad: ObservadorExcesoVelocidad
    estadisticas: ObservadorEstadisticas
    observadores: list[ObservadorTelemetria] = field(default_factory=list)


def crear_sistema_notificacion(
    difusor: RealtimeBroadcaster, limite_velocidad_kmh: float = LIMITE_VELOCIDAD_KMH
) -> SistemaNotificacion:
    """Arma el sujeto con sus tres observadores (SSE, velocidad y estadisticas)."""
    sse = ObservadorSSE(difusor)
    velocidad = ObservadorExcesoVelocidad(limite_velocidad_kmh)
    estadisticas = ObservadorEstadisticas()
    notificador = NotificadorTelemetria(sse)
    notificador.adjuntar(velocidad)
    notificador.adjuntar(estadisticas)
    return SistemaNotificacion(
        notificador=notificador,
        velocidad=velocidad,
        estadisticas=estadisticas,
        observadores=[sse, velocidad, estadisticas],
    )
