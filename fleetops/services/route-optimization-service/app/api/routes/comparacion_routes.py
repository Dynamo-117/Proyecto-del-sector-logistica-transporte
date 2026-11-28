from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import AristaRepo, NodoRepo
from app.api.schemas.plan_schemas import (
    ComparacionRequest,
    ComparacionResponse,
    EstrategiaInfoResponse,
    EstrategiasDisponiblesResponse,
    ResultadoEstrategiaResponse,
)
from app.application.use_cases.comparacion_use_cases import CompararEstrategiasRuta
from app.domain.estrategias import ESTRATEGIAS_RUTA, ESTRATEGIAS_VEHICULO

router = APIRouter(tags=["estrategias"])


def get_comparar_estrategias(
    nodo_repo: NodoRepo, arista_repo: AristaRepo
) -> CompararEstrategiasRuta:
    return CompararEstrategiasRuta(nodo_repo, arista_repo)


@router.get(
    "/estrategias",
    response_model=EstrategiasDisponiblesResponse,
    summary="Listar las estrategias disponibles (patron Strategy)",
)
async def listar_estrategias() -> EstrategiasDisponiblesResponse:
    def info(estrategias) -> list[EstrategiaInfoResponse]:
        return [
            EstrategiaInfoResponse(clave=e.clave, titulo=e.titulo, descripcion=e.descripcion)
            for e in estrategias.values()
        ]

    return EstrategiasDisponiblesResponse(
        rutas=info(ESTRATEGIAS_RUTA), vehiculos=info(ESTRATEGIAS_VEHICULO)
    )


@router.post(
    "/comparaciones",
    response_model=ComparacionResponse,
    summary="Comparar las estrategias de ruta entre dos nodos",
    description="Calcula la misma ruta con cada estrategia para verlas lado a lado.",
)
async def comparar_estrategias(
    payload: ComparacionRequest,
    use_case: Annotated[CompararEstrategiasRuta, Depends(get_comparar_estrategias)],
) -> ComparacionResponse:
    comparacion = await use_case.ejecutar(payload.origen_nodo_id, payload.destino_nodo_id)
    menor_distancia = min(r.distancia_km for r in comparacion.resultados)
    menos_tramos = min(r.cantidad_tramos for r in comparacion.resultados)
    return ComparacionResponse(
        origen=comparacion.origen,
        destino=comparacion.destino,
        resultados=[
            ResultadoEstrategiaResponse(
                clave=r.clave,
                titulo=r.titulo,
                descripcion=r.descripcion,
                distancia_km=r.distancia_km,
                cantidad_tramos=r.cantidad_tramos,
                recorrido=r.recorrido,
                mas_corta=r.distancia_km == menor_distancia,
                menos_tramos=r.cantidad_tramos == menos_tramos,
            )
            for r in comparacion.resultados
        ],
    )
