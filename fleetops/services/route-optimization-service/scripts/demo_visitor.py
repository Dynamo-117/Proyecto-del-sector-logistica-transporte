"""Demostracion del patron VISITOR en route-optimization-service.

El itinerario (arbol Composite) debe poder responder preguntas nuevas: cuanto
tardara el viaje, cuanto combustible y dinero costara, cual es el tramo mas
largo... Escribir cada operacion dentro de las clases Tramo y Trayecto las
llenaria de codigo que no es suyo. Con Visitor, cada operacion es una clase
aparte (un visitante) que recorre el arbol; Tramo y Trayecto solo ofrecen aceptar().

El script aplica dos visitantes distintos al mismo itinerario y muestra que el
arbol no cambia. No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/route-optimization-service, con el entorno virtual activo):
    python -m scripts.demo_visitor
"""

from uuid import uuid4

from app.domain.itinerario import Tramo, Trayecto
from app.domain.visitantes_itinerario import (
    VisitanteEstimacion,
    VisitanteItinerario,
    VisitanteTramoMasLargo,
)

BOGOTA, TUNJA, BUCARAMANGA, CUCUTA = (uuid4() for _ in range(4))
NOMBRES = {BOGOTA: "Bogota", TUNJA: "Tunja", BUCARAMANGA: "Bucaramanga", CUCUTA: "Cucuta"}


def armar_itinerario() -> Trayecto:
    primero = Trayecto("Bogota -> Bucaramanga")
    primero.agregar(Tramo(BOGOTA, TUNJA, 150))
    primero.agregar(Tramo(TUNJA, BUCARAMANGA, 280))
    segundo = Trayecto("Bucaramanga -> Cucuta")
    segundo.agregar(Tramo(BUCARAMANGA, CUCUTA, 200))
    itinerario = Trayecto("Itinerario")
    itinerario.agregar(primero)
    itinerario.agregar(segundo)
    return itinerario


def horas_y_minutos(horas: float) -> str:
    total = round(horas * 60)
    return f"{total // 60} h {total % 60:02d} min"


def main() -> None:
    itinerario = armar_itinerario()
    print("PATRON VISITOR -- route-optimization-service\n")
    print(
        f"Itinerario: {itinerario.cantidad_tramos()} tramos, {itinerario.distancia_km():.0f} km "
        "(Bogota -> Bucaramanga -> Cucuta)\n"
    )

    print("1) Visitante 1: estimacion de tiempo y combustible (60 km/h, 28 L/100 km, $2 800/L)\n")
    estimacion = VisitanteEstimacion(velocidad_kmh=60, consumo_l_100km=28, precio_litro=2_800)
    itinerario.aceptar(estimacion)
    r = estimacion.resultado
    print(f"   {'trayecto':<26}{'km':>6}{'tiempo':>12}{'litros':>9}{'costo':>12}")
    for t in r.por_trayecto:
        print(
            f"   {t.nombre:<26}{t.distancia_km:>6.0f}{horas_y_minutos(t.tiempo_horas):>12}"
            f"{t.combustible_litros:>9.1f}{t.costo:>12,.0f}"
        )
    print(
        f"   {'TOTAL':<26}{r.distancia_km:>6.0f}{horas_y_minutos(r.tiempo_horas):>12}"
        f"{r.combustible_litros:>9.1f}{r.costo_combustible:>12,.0f}"
    )

    print("\n2) Visitante 2: el tramo mas largo (otra operacion, el mismo arbol)\n")
    mas_largo = VisitanteTramoMasLargo()
    itinerario.aceptar(mas_largo)
    tramo = mas_largo.tramo
    assert tramo is not None
    print(
        f"   {NOMBRES[tramo.origen_id]} -> {NOMBRES[tramo.destino_id]}: {tramo.distancia_km:.0f} km"
    )

    print("\n3) Un visitante nuevo se escribe sin tocar Tramo ni Trayecto (aqui: contar nodos)\n")

    class VisitanteContador(VisitanteItinerario):
        def __init__(self) -> None:
            self.tramos = 0
            self.trayectos = 0

        def visitar_tramo(self, tramo: Tramo) -> None:
            self.tramos += 1

        def visitar_trayecto(self, trayecto: Trayecto) -> None:
            self.trayectos += 1
            super().visitar_trayecto(trayecto)

    contador = VisitanteContador()
    itinerario.aceptar(contador)
    print(f"   {contador.trayectos} trayectos (contando el itinerario) y {contador.tramos} tramos")

    tramos, km = itinerario.cantidad_tramos(), itinerario.distancia_km()
    print()
    print(f"El arbol sigue igual: {tramos} tramos, {km:.0f} km")
    print()
    print("RESULTADO: tres operaciones sobre el mismo arbol, cada una en su clase.")


if __name__ == "__main__":
    main()
