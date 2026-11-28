from __future__ import annotations

import heapq
from abc import ABC, abstractmethod
from collections import defaultdict
from uuid import UUID

from app.domain.entities import Arista, VehiculoDisponible
from app.domain.exceptions import CriterioDesconocido, SinRutaEnGrafo
from app.domain.grafo import calcular_ruta_mas_corta


class EstrategiaRuta(ABC):
    # === PATRON GOF: STRATEGY (Estrategia) -- inicia aqui ===
    """La Estrategia: una forma intercambiable de calcular la ruta entre dos
    nodos del grafo. Todas reciben lo mismo y devuelven lo mismo (la secuencia de
    nodos y la distancia total); lo que cambia es el CRITERIO con que eligen el
    camino. Quien las usa (el Contexto) no sabe cual esta usando.
    """

    clave: str
    titulo: str
    descripcion: str

    @abstractmethod
    def calcular(
        self, aristas: list[Arista], origen_id: UUID, destino_id: UUID
    ) -> tuple[list[UUID], float]: ...

    # === PATRON GOF: STRATEGY (Estrategia) -- termina aqui ===


class RutaMasCorta(EstrategiaRuta):
    # === PATRON GOF: STRATEGY (Estrategia concreta) -- inicia aqui ===
    """Estrategia concreta 1: minimiza los kilometros (Dijkstra). Es el
    criterio que el sistema ya usaba."""

    clave = "distancia"
    titulo = "Menor distancia"
    descripcion = "Elige el camino con menos kilometros (Dijkstra)."

    def calcular(
        self, aristas: list[Arista], origen_id: UUID, destino_id: UUID
    ) -> tuple[list[UUID], float]:
        return calcular_ruta_mas_corta(aristas, origen_id, destino_id)


class RutaMenosTramos(EstrategiaRuta):
    """Estrategia concreta 2: minimiza la cantidad de tramos (paradas
    intermedias). A igual cantidad de tramos desempata por menor distancia.
    Util cuando cada parada intermedia implica una maniobra o un peaje."""

    clave = "menos_tramos"
    titulo = "Menos tramos"
    descripcion = "Elige el camino con menos tramos; si empatan, el de menos kilometros."

    def calcular(
        self, aristas: list[Arista], origen_id: UUID, destino_id: UUID
    ) -> tuple[list[UUID], float]:
        if origen_id == destino_id:
            return [origen_id], 0.0

        adyacencia: dict[UUID, list[tuple[UUID, float]]] = defaultdict(list)
        for arista in aristas:
            adyacencia[arista.nodo_origen_id].append((arista.nodo_destino_id, arista.distancia_km))
            adyacencia[arista.nodo_destino_id].append((arista.nodo_origen_id, arista.distancia_km))

        mejor: dict[UUID, tuple[int, float]] = {origen_id: (0, 0.0)}
        predecesores: dict[UUID, UUID] = {}
        visitados: set[UUID] = set()
        cola: list[tuple[int, float, UUID]] = [(0, 0.0, origen_id)]

        while cola:
            tramos, distancia, nodo = heapq.heappop(cola)
            if nodo in visitados:
                continue
            visitados.add(nodo)
            if nodo == destino_id:
                break
            for vecino, costo in adyacencia.get(nodo, []):
                candidato = (tramos + 1, distancia + costo)
                if candidato < mejor.get(vecino, (float("inf"), float("inf"))):  # type: ignore[arg-type]
                    mejor[vecino] = candidato
                    predecesores[vecino] = nodo
                    heapq.heappush(cola, (*candidato, vecino))

        if destino_id not in mejor:
            raise SinRutaEnGrafo(
                f"No existe un camino entre los nodos '{origen_id}' y '{destino_id}'"
            )

        camino = [destino_id]
        while camino[-1] != origen_id:
            camino.append(predecesores[camino[-1]])
        camino.reverse()
        return camino, mejor[destino_id][1]


ESTRATEGIAS_RUTA: dict[str, EstrategiaRuta] = {
    estrategia.clave: estrategia for estrategia in (RutaMasCorta(), RutaMenosTramos())
}


def obtener_estrategia_ruta(clave: str) -> EstrategiaRuta:
    try:
        return ESTRATEGIAS_RUTA[clave]
    except KeyError:
        validas = ", ".join(ESTRATEGIAS_RUTA)
        raise CriterioDesconocido(
            f"Criterio de ruta '{clave}' desconocido. Validos: {validas}"
        ) from None


class EstrategiaVehiculo(ABC):
    """Otra familia de estrategias: con que criterio se prefiere, entre los
    vehiculos disponibles con capacidad suficiente, al que llevara la carga."""

    clave: str
    titulo: str
    descripcion: str

    @abstractmethod
    def ordenar(self, candidatos: list[VehiculoDisponible]) -> list[VehiculoDisponible]:
        """Devuelve los candidatos del mas preferido al menos preferido."""


class MejorAjuste(EstrategiaVehiculo):
    """Estrategia concreta 1: el vehiculo de menor capacidad que alcance (criterio
    greedy de mejor ajuste que el sistema ya usaba). Deja libres los camiones
    grandes para las cargas grandes."""

    clave = "mejor_ajuste"
    titulo = "Mejor ajuste"
    descripcion = "El vehiculo de menor capacidad que alcance para la carga."

    def ordenar(self, candidatos: list[VehiculoDisponible]) -> list[VehiculoDisponible]:
        return sorted(candidatos, key=lambda v: (v.capacidad_kg, v.placa))


class MayorCapacidad(EstrategiaVehiculo):
    """Estrategia concreta 2: el vehiculo de mayor capacidad disponible. Util
    para cargas urgentes o cuando se espera sumar mas carga al mismo viaje."""

    clave = "mayor_capacidad"
    titulo = "Mayor capacidad"
    descripcion = "El vehiculo de mayor capacidad disponible (margen para sumar carga)."

    def ordenar(self, candidatos: list[VehiculoDisponible]) -> list[VehiculoDisponible]:
        return sorted(candidatos, key=lambda v: (-v.capacidad_kg, v.placa))

    # === PATRON GOF: STRATEGY (Estrategia concreta) -- termina aqui ===


ESTRATEGIAS_VEHICULO: dict[str, EstrategiaVehiculo] = {
    estrategia.clave: estrategia for estrategia in (MejorAjuste(), MayorCapacidad())
}


def obtener_estrategia_vehiculo(clave: str) -> EstrategiaVehiculo:
    try:
        return ESTRATEGIAS_VEHICULO[clave]
    except KeyError:
        validas = ", ".join(ESTRATEGIAS_VEHICULO)
        raise CriterioDesconocido(
            f"Estrategia de vehiculo '{clave}' desconocida. Validas: {validas}"
        ) from None
