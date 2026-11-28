from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import get_evaluar_regla
from app.api.schemas.regla_schemas import (
    EvaluacionReglaResponse,
    EvaluarReglaRequest,
    NodoArbolResponse,
    ReglaEstandarResponse,
)
from app.application.use_cases.regla_use_cases import EvaluarReglaPersonalizada
from app.domain.tipos_mantenimiento import FABRICA_TIPOS

router = APIRouter(tags=["reglas"])


@router.post(
    "/vehiculos/{vehiculo_id}/evaluar-regla",
    response_model=EvaluacionReglaResponse,
    summary="Evaluar una regla de mantenimiento personalizada",
    description=(
        "Interpreta una regla escrita en el lenguaje de reglas (patron Interpreter) contra "
        "la ultima lectura del vehiculo y la compara con la regla estandar del tipo "
        "(patron Template Method). No genera alertas."
    ),
)
async def evaluar_regla(
    vehiculo_id: UUID,
    payload: EvaluarReglaRequest,
    use_case: Annotated[EvaluarReglaPersonalizada, Depends(get_evaluar_regla)],
) -> EvaluacionReglaResponse:
    evaluacion = await use_case.ejecutar(vehiculo_id, payload.expresion, payload.tipo)
    return EvaluacionReglaResponse(
        expresion=evaluacion.expresion,
        cumple=evaluacion.resultado.cumple,
        motivo=evaluacion.resultado.motivo,
        variables=evaluacion.resultado.variables,
        arbol=NodoArbolResponse.model_validate(evaluacion.arbol),
        regla_estandar=ReglaEstandarResponse(
            nombre=FABRICA_TIPOS.obtener(evaluacion.tipo).nombre,
            cumple=evaluacion.regla_estandar.cumple,
            motivo=evaluacion.regla_estandar.motivo,
        ),
    )
