from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import Invocador, get_receptor_asignaciones
from app.api.schemas.asignacion_schemas import AsignacionRequest
from app.api.schemas.vehiculo_schemas import VehiculoResponse
from app.application.comandos.comandos import (
    ComandoAsignarConductor,
    ComandoDesasignarConductor,
    ReceptorAsignaciones,
)

router = APIRouter(prefix="/vehiculos", tags=["asignaciones"])


@router.post(
    "/{vehiculo_id}/asignar-conductor",
    response_model=VehiculoResponse,
    summary="Asignar un conductor a un vehiculo",
    description=(
        "Asigna un conductor disponible a un vehiculo disponible. "
        "Es idempotente si se repite la misma asignacion, y falla con 409 "
        "si el vehiculo o el conductor ya estan comprometidos en otra asignacion."
    ),
)
async def asignar_conductor(
    vehiculo_id: UUID,
    payload: AsignacionRequest,
    invocador: Invocador,
    receptor: Annotated[ReceptorAsignaciones, Depends(get_receptor_asignaciones)],
) -> VehiculoResponse:
    comando = ComandoAsignarConductor(vehiculo_id, payload.conductor_id)
    vehiculo = await invocador.ejecutar(comando, receptor)
    return VehiculoResponse.model_validate(vehiculo)


@router.post(
    "/{vehiculo_id}/desasignar-conductor",
    response_model=VehiculoResponse,
    summary="Desasignar el conductor de un vehiculo",
)
async def desasignar_conductor(
    vehiculo_id: UUID,
    invocador: Invocador,
    receptor: Annotated[ReceptorAsignaciones, Depends(get_receptor_asignaciones)],
) -> VehiculoResponse:
    vehiculo = await invocador.ejecutar(ComandoDesasignarConductor(vehiculo_id), receptor)
    return VehiculoResponse.model_validate(vehiculo)
