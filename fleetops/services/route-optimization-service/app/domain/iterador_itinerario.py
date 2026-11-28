from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar
from uuid import UUID

from app.domain.itinerario import ComponenteRuta, Tramo, Trayecto

T = TypeVar("T")


class IteradorItinerario(ABC, Generic[T]):
    # === PATRON GOF: ITERATOR (Iterador) -- inicia aqui ===
    """El Iterador: recorre el itinerario (un arbol Composite) de a un elemento
    por vez, sin que quien lo usa conozca como esta armado el arbol ni tenga que
    escribir recursion. Cada subclase define UN orden de recorrido; el arbol no
    cambia cuando se agrega un recorrido nuevo.
    """

    @abstractmethod
    def hay_siguiente(self) -> bool: ...

    @abstractmethod
    def siguiente(self) -> T: ...

    # Tambien se puede usar con "for ... in iterador" (protocolo de Python).
    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        if not self.hay_siguiente():
            raise StopIteration
        return self.siguiente()

    # === PATRON GOF: ITERATOR (Iterador) -- termina aqui ===


class IteradorTramos(IteradorItinerario[Tramo]):
    # === PATRON GOF: ITERATOR (Iterador concreto) -- inicia aqui ===
    """Recorrido en profundidad que entrega solo las hojas (los tramos), en el
    orden real del viaje. Usa una pila explicita, no recursion: funciona igual
    con itinerarios muy profundos."""

    def __init__(self, raiz: ComponenteRuta):
        self._pila: list[ComponenteRuta] = [raiz]
        self._pendiente: Tramo | None = None
        self._avanzar()

    def _avanzar(self) -> None:
        """Deja en _pendiente la proxima hoja (o None si ya no quedan)."""
        self._pendiente = None
        while self._pila:
            componente = self._pila.pop()
            if isinstance(componente, Trayecto):
                self._pila.extend(reversed(componente.hijos))
            elif isinstance(componente, Tramo):
                self._pendiente = componente
                return

    def hay_siguiente(self) -> bool:
        return self._pendiente is not None

    def siguiente(self) -> Tramo:
        if self._pendiente is None:
            raise StopIteration
        actual = self._pendiente
        self._avanzar()
        return actual


class IteradorPorNiveles(IteradorItinerario[tuple[int, ComponenteRuta]]):
    """Recorrido en anchura: entrega TODOS los nodos del arbol (compuestos y
    hojas), primero la raiz, luego sus hijos, luego los nietos...; cada uno
    junto con su nivel de profundidad."""

    def __init__(self, raiz: ComponenteRuta):
        self._cola: deque[tuple[int, ComponenteRuta]] = deque([(0, raiz)])

    def hay_siguiente(self) -> bool:
        return bool(self._cola)

    def siguiente(self) -> tuple[int, ComponenteRuta]:
        if not self._cola:
            raise StopIteration
        nivel, componente = self._cola.popleft()
        if isinstance(componente, Trayecto):
            self._cola.extend((nivel + 1, hijo) for hijo in componente.hijos)
        return nivel, componente

    # === PATRON GOF: ITERATOR (Iterador concreto) -- termina aqui ===


class ColeccionItinerario:
    # === PATRON GOF: ITERATOR (Coleccion) -- inicia aqui ===
    """La Coleccion (agregado): envuelve la raiz de un itinerario y fabrica el
    iterador que se le pida. Quien la usa pide un recorrido; no sabe que clase de
    iterador lo hace."""

    def __init__(self, raiz: Trayecto):
        self._raiz = raiz

    def crear_iterador_tramos(self) -> IteradorTramos:
        return IteradorTramos(self._raiz)

    def crear_iterador_por_niveles(self) -> IteradorPorNiveles:
        return IteradorPorNiveles(self._raiz)

    def __iter__(self) -> Iterator[Tramo]:
        return self.crear_iterador_tramos()

    # === PATRON GOF: ITERATOR (Coleccion) -- termina aqui ===


@dataclass(frozen=True)
class PasoHojaRuta:
    orden: int
    trayecto: str
    origen: str
    destino: str
    distancia_km: float
    acumulado_km: float
    restante_km: float


def generar_hoja_de_ruta(itinerario: Trayecto, nombres: Mapping[UUID, str]) -> list[PasoHojaRuta]:
    """La hoja de ruta paso a paso: recorre los tramos en orden con un
    IteradorTramos y va acumulando la distancia recorrida y la que falta."""
    total = itinerario.distancia_km()
    pasos: list[PasoHojaRuta] = []
    acumulado = 0.0
    hijos: tuple[ComponenteRuta, ...] = itinerario.hijos or (itinerario,)
    for trayecto in hijos:
        for tramo in IteradorTramos(trayecto):
            origen_id, destino_id = tramo.nodos()
            acumulado += tramo.distancia_km()
            pasos.append(
                PasoHojaRuta(
                    orden=len(pasos) + 1,
                    trayecto=trayecto.nombre,
                    origen=nombres.get(origen_id, str(origen_id)),
                    destino=nombres.get(destino_id, str(destino_id)),
                    distancia_km=tramo.distancia_km(),
                    acumulado_km=acumulado,
                    restante_km=max(total - acumulado, 0.0),
                )
            )
    return pasos
