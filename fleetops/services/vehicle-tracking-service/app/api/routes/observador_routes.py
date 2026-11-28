from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.dependencies import get_observador_estadisticas, get_observador_velocidad
from app.application.observer.observadores import (
    ObservadorEstadisticas,
    ObservadorExcesoVelocidad,
)

router = APIRouter(tags=["observadores"])


class AlertaVelocidadResponse(BaseModel):
    vehiculo_id: UUID
    velocidad_kmh: float
    limite_kmh: float
    latitud: float
    longitud: float
    timestamp: datetime


class AlertasVelocidadResponse(BaseModel):
    limite_kmh: float
    total: int
    vehiculos_en_exceso: int
    alertas: list[AlertaVelocidadResponse]


class EstadisticasResponse(BaseModel):
    lecturas_recibidas: int
    vehiculos_reportando: int
    en_movimiento: int
    detenidos: int


@router.get(
    "/alertas-velocidad",
    response_model=AlertasVelocidadResponse,
    summary="Alertas de exceso de velocidad (observador de velocidad)",
    description=(
        "Una alerta por cada vez que un vehiculo supera el limite de velocidad. "
        "Las registra el observador de velocidad cuando llega cada lectura (patron Observer). "
        "Viven en la memoria del servicio: se reinician si el servicio se reinicia."
    ),
)
async def listar_alertas_velocidad(
    observador: Annotated[ObservadorExcesoVelocidad, Depends(get_observador_velocidad)],
    limit: int = Query(default=50, ge=1, le=200),
) -> AlertasVelocidadResponse:
    return AlertasVelocidadResponse(
        limite_kmh=observador.limite_kmh,
        total=observador.total,
        vehiculos_en_exceso=observador.vehiculos_en_exceso,
        alertas=[
            AlertaVelocidadResponse(
                vehiculo_id=a.vehiculo_id,
                velocidad_kmh=a.velocidad_kmh,
                limite_kmh=a.limite_kmh,
                latitud=a.latitud,
                longitud=a.longitud,
                timestamp=a.timestamp,
            )
            for a in observador.recientes(limit)
        ],
    )


@router.get(
    "/estadisticas",
    response_model=EstadisticasResponse,
    summary="Estadisticas de la telemetria recibida (observador de estadisticas)",
)
async def obtener_estadisticas(
    observador: Annotated[ObservadorEstadisticas, Depends(get_observador_estadisticas)],
) -> EstadisticasResponse:
    resumen = observador.resumen()
    return EstadisticasResponse(
        lecturas_recibidas=resumen.lecturas_recibidas,
        vehiculos_reportando=resumen.vehiculos_reportando,
        en_movimiento=resumen.en_movimiento,
        detenidos=resumen.detenidos,
    )
