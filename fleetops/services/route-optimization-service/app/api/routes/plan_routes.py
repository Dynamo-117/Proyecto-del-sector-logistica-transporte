from fastapi import APIRouter

from app.api.dependencies import AristaRepo, NodoRepo
from app.api.schemas.plan_schemas import (
    EstimacionResponse,
    EstimacionTrayectoResponse,
    PasoHojaRutaResponse,
    PlanRutaRequest,
    PlanRutaResponse,
    TramoDestacadoResponse,
)
from app.application.use_cases.plan_use_cases import PlanificarRutaConParadas
from app.domain.estrategias import obtener_estrategia_ruta
from app.domain.iterador_itinerario import ColeccionItinerario, generar_hoja_de_ruta
from app.domain.visitantes_itinerario import VisitanteEstimacion, VisitanteTramoMasLargo

router = APIRouter(prefix="/planes", tags=["planes"])


@router.post(
    "",
    response_model=PlanRutaResponse,
    summary="Planificar una ruta con varias paradas",
    description=(
        "Calcula el camino entre cada par de paradas consecutivas (con la estrategia de ruta "
        "elegida) y devuelve el itinerario como arbol: itinerario -> trayectos -> tramos "
        "(Composite). Incluye la hoja de ruta paso a paso (Iterator) y la estimacion de "
        "tiempo y combustible (Visitor)."
    ),
)
async def planificar_ruta(
    payload: PlanRutaRequest, nodo_repo: NodoRepo, arista_repo: AristaRepo
) -> PlanRutaResponse:
    estrategia = obtener_estrategia_ruta(payload.criterio)
    use_case = PlanificarRutaConParadas(nodo_repo, arista_repo, estrategia)
    itinerario, nombres = await use_case.ejecutar(payload.paradas)

    # Iterator: la hoja de ruta se arma recorriendo los tramos en orden.
    hoja = generar_hoja_de_ruta(itinerario, nombres)
    coleccion = ColeccionItinerario(itinerario)
    profundidad = max(nivel for nivel, _ in coleccion.crear_iterador_por_niveles()) + 1

    # Visitor: dos operaciones distintas sobre el mismo arbol, sin modificarlo.
    estimacion = VisitanteEstimacion(
        payload.velocidad_kmh, payload.consumo_l_100km, payload.precio_litro
    )
    itinerario.aceptar(estimacion)
    mas_largo = VisitanteTramoMasLargo()
    itinerario.aceptar(mas_largo)
    resumen = estimacion.resultado

    return PlanRutaResponse(
        criterio=estrategia.clave,
        distancia_km=itinerario.distancia_km(),
        cantidad_tramos=itinerario.cantidad_tramos(),
        profundidad_arbol=profundidad,
        paradas=[nombres[p] for p in payload.paradas],
        nodos=itinerario.nodos(),
        estructura=itinerario.describir(nombres),
        hoja_de_ruta=[
            PasoHojaRutaResponse(
                orden=p.orden,
                trayecto=p.trayecto,
                origen=p.origen,
                destino=p.destino,
                distancia_km=p.distancia_km,
                acumulado_km=p.acumulado_km,
                restante_km=p.restante_km,
            )
            for p in hoja
        ],
        estimacion=EstimacionResponse(
            velocidad_kmh=payload.velocidad_kmh,
            consumo_l_100km=payload.consumo_l_100km,
            precio_litro=payload.precio_litro,
            tiempo_horas=resumen.tiempo_horas,
            combustible_litros=resumen.combustible_litros,
            costo_combustible=resumen.costo_combustible,
            por_trayecto=[
                EstimacionTrayectoResponse(
                    nombre=t.nombre,
                    distancia_km=t.distancia_km,
                    tiempo_horas=t.tiempo_horas,
                    combustible_litros=t.combustible_litros,
                    costo=t.costo,
                )
                for t in resumen.por_trayecto
            ],
        ),
        tramo_mas_largo=(
            TramoDestacadoResponse(
                origen=nombres.get(mas_largo.tramo.origen_id, str(mas_largo.tramo.origen_id)),
                destino=nombres.get(mas_largo.tramo.destino_id, str(mas_largo.tramo.destino_id)),
                distancia_km=mas_largo.tramo.distancia_km,
            )
            if mas_largo.tramo
            else None
        ),
    )
