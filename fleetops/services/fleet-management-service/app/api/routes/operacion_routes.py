from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_invocador, get_receptor_asignaciones
from app.api.schemas.operacion_schemas import (
    DeshacerResponse,
    OperacionesResponse,
    OperacionResponse,
)
from app.api.schemas.vehiculo_schemas import VehiculoResponse
from app.application.comandos.comandos import InvocadorOperaciones, ReceptorAsignaciones

router = APIRouter(prefix="/operaciones", tags=["operaciones"])


@router.get(
    "",
    response_model=OperacionesResponse,
    summary="Historial de operaciones de asignacion",
    description=(
        "Las asignaciones y liberaciones de conductor ejecutadas como comandos "
        "(patron Command), de la mas reciente a la mas antigua. Viven en la memoria del "
        "servicio: se reinician si el servicio se reinicia."
    ),
)
async def listar_operaciones(
    invocador: Annotated[InvocadorOperaciones, Depends(get_invocador)],
) -> OperacionesResponse:
    return OperacionesResponse(
        pendientes_de_deshacer=invocador.pendientes_de_deshacer,
        operaciones=[OperacionResponse.model_validate(o) for o in invocador.historial()],
    )


@router.post(
    "/deshacer",
    response_model=DeshacerResponse,
    summary="Deshacer la ultima operacion de asignacion",
    description=(
        "Deshace la ultima asignacion o liberacion que siga vigente: asignar se deshace "
        "liberando al conductor y liberar se deshace volviendo a asignarlo. Falla con 409 "
        "si ya no es posible (por ejemplo, el vehiculo cambio de conductor)."
    ),
)
async def deshacer_ultima(
    invocador: Annotated[InvocadorOperaciones, Depends(get_invocador)],
    receptor: Annotated[ReceptorAsignaciones, Depends(get_receptor_asignaciones)],
) -> DeshacerResponse:
    registro, vehiculo = await invocador.deshacer_ultima(receptor)
    return DeshacerResponse(
        operacion=OperacionResponse.model_validate(registro),
        vehiculo=VehiculoResponse.model_validate(vehiculo),
    )
