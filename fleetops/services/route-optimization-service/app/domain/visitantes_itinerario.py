from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from uuid import UUID

from app.domain.itinerario import Tramo, Trayecto


class VisitanteItinerario(ABC):
    # === PATRON GOF: VISITOR (Visitante) -- inicia aqui ===
    """El Visitante: una OPERACION nueva sobre el itinerario (calcular costos,
    buscar el tramo mas largo...) escrita fuera de las clases del arbol. Tiene un
    metodo por cada tipo de nodo; el nodo le dice "visitame" con aceptar() y el
    visitante recibe al nodo ya con su tipo concreto (doble despacho).

    Agregar una operacion nueva es agregar un visitante; los nodos del arbol no
    se modifican.
    """

    @abstractmethod
    def visitar_tramo(self, tramo: Tramo) -> None: ...

    def visitar_trayecto(self, trayecto: Trayecto) -> None:
        """Por defecto un trayecto simplemente deja pasar al visitante por todos
        sus hijos; los visitantes que necesiten hacer algo mas lo sobrescriben."""
        for hijo in trayecto.hijos:
            hijo.aceptar(self)

    # === PATRON GOF: VISITOR (Visitante) -- termina aqui ===


@dataclass(frozen=True)
class EstimacionTrayecto:
    nombre: str
    distancia_km: float
    tiempo_horas: float
    combustible_litros: float
    costo: float


@dataclass
class EstimacionViaje:
    distancia_km: float = 0.0
    tiempo_horas: float = 0.0
    combustible_litros: float = 0.0
    costo_combustible: float = 0.0
    por_trayecto: list[EstimacionTrayecto] = field(default_factory=list)


class VisitanteEstimacion(VisitanteItinerario):
    # === PATRON GOF: VISITOR (Visitante concreto) -- inicia aqui ===
    """Visitante concreto 1: estima el tiempo de viaje y el costo de combustible
    de cada tramo y los va sumando, tambien por trayecto. Los parametros
    (velocidad, consumo, precio) son valores de referencia ajustables."""

    def __init__(
        self,
        velocidad_kmh: float = 60.0,
        consumo_l_100km: float = 28.0,
        precio_litro: float = 2_800.0,
    ):
        if velocidad_kmh <= 0 or consumo_l_100km <= 0 or precio_litro < 0:
            raise ValueError("Velocidad y consumo deben ser positivos y el precio no negativo")
        self._velocidad = velocidad_kmh
        self._consumo = consumo_l_100km
        self._precio = precio_litro
        self.resultado = EstimacionViaje()

    def visitar_tramo(self, tramo: Tramo) -> None:
        km = tramo.distancia_km()
        litros = km * self._consumo / 100
        self.resultado.distancia_km += km
        self.resultado.tiempo_horas += km / self._velocidad
        self.resultado.combustible_litros += litros
        self.resultado.costo_combustible += litros * self._precio

    def visitar_trayecto(self, trayecto: Trayecto) -> None:
        antes = (
            self.resultado.distancia_km,
            self.resultado.tiempo_horas,
            self.resultado.combustible_litros,
            self.resultado.costo_combustible,
        )
        super().visitar_trayecto(trayecto)  # deja pasar al visitante por los hijos
        if any(isinstance(hijo, Tramo) for hijo in trayecto.hijos):
            self.resultado.por_trayecto.append(
                EstimacionTrayecto(
                    nombre=trayecto.nombre,
                    distancia_km=self.resultado.distancia_km - antes[0],
                    tiempo_horas=self.resultado.tiempo_horas - antes[1],
                    combustible_litros=self.resultado.combustible_litros - antes[2],
                    costo=self.resultado.costo_combustible - antes[3],
                )
            )


@dataclass(frozen=True)
class TramoDestacado:
    origen_id: UUID
    destino_id: UUID
    distancia_km: float


class VisitanteTramoMasLargo(VisitanteItinerario):
    """Visitante concreto 2: busca el tramo mas largo del itinerario (el que mas
    pesa en el viaje). Misma estructura, otra operacion: no toca ningun nodo."""

    def __init__(self) -> None:
        self.tramo: TramoDestacado | None = None

    def visitar_tramo(self, tramo: Tramo) -> None:
        if self.tramo is None or tramo.distancia_km() > self.tramo.distancia_km:
            origen_id, destino_id = tramo.nodos()
            self.tramo = TramoDestacado(origen_id, destino_id, tramo.distancia_km())

    # === PATRON GOF: VISITOR (Visitante concreto) -- termina aqui ===
