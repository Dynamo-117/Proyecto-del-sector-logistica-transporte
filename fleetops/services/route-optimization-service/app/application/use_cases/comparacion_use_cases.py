from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.ports.repositories import AristaRepository, NodoRepository
from app.domain.estrategias import ESTRATEGIAS_RUTA
from app.domain.exceptions import NodoNoEncontrado, PlanInvalido


@dataclass(frozen=True)
class ResultadoEstrategia:
    clave: str
    titulo: str
    descripcion: str
    nodos: list[UUID]
    recorrido: list[str]
    distancia_km: float
    cantidad_tramos: int


@dataclass(frozen=True)
class ComparacionRutas:
    origen: str
    destino: str
    resultados: list[ResultadoEstrategia]


class CompararEstrategiasRuta:
    """Calcula la misma ruta con cada estrategia disponible (patron Strategy)
    para poder compararlas lado a lado: kilometros, tramos y recorrido."""

    def __init__(self, nodo_repo: NodoRepository, arista_repo: AristaRepository):
        self._nodo_repo = nodo_repo
        self._arista_repo = arista_repo

    async def ejecutar(self, origen_id: UUID, destino_id: UUID) -> ComparacionRutas:
        nombres = {nodo.id: nodo.nombre for nodo in await self._nodo_repo.listar()}
        for nodo_id in (origen_id, destino_id):
            if nodo_id not in nombres:
                raise NodoNoEncontrado(f"Nodo '{nodo_id}' no encontrado")
        if origen_id == destino_id:
            raise PlanInvalido("El origen y el destino deben ser nodos distintos")

        aristas = await self._arista_repo.listar_todas()
        resultados = []
        for estrategia in ESTRATEGIAS_RUTA.values():
            camino, distancia = estrategia.calcular(aristas, origen_id, destino_id)
            resultados.append(
                ResultadoEstrategia(
                    clave=estrategia.clave,
                    titulo=estrategia.titulo,
                    descripcion=estrategia.descripcion,
                    nodos=camino,
                    recorrido=[nombres[n] for n in camino],
                    distancia_km=distancia,
                    cantidad_tramos=len(camino) - 1,
                )
            )
        return ComparacionRutas(nombres[origen_id], nombres[destino_id], resultados)
