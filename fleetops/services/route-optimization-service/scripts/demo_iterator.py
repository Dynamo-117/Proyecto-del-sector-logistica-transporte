"""Demostracion del patron ITERATOR en route-optimization-service.

Un itinerario con varias paradas es un arbol (Composite): itinerario ->
trayectos -> tramos. Recorrerlo "a mano" exige recursion y conocer su estructura.
Con Iterator se recorre con un simple ciclo, y se puede elegir el orden:

  - IteradorTramos: en profundidad, solo las hojas (los tramos, en orden de viaje)
  - IteradorPorNiveles: en anchura, todos los nodos de arriba hacia abajo

El script arma un itinerario Bogota -> Bucaramanga -> Pamplona, lo recorre de las
dos formas y genera la hoja de ruta paso a paso (la misma que muestra el frontend).
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/route-optimization-service, con el entorno virtual activo):
    python -m scripts.demo_iterator
"""

from uuid import uuid4

from app.domain.iterador_itinerario import ColeccionItinerario, generar_hoja_de_ruta
from app.domain.itinerario import Tramo, Trayecto

BOGOTA, TUNJA, BUCARAMANGA, CUCUTA, PAMPLONA = (uuid4() for _ in range(5))
NOMBRES = {
    BOGOTA: "Bogota",
    TUNJA: "Tunja",
    BUCARAMANGA: "Bucaramanga",
    CUCUTA: "Cucuta",
    PAMPLONA: "Pamplona",
}


def armar_itinerario() -> Trayecto:
    primero = Trayecto("Bogota -> Bucaramanga")
    primero.agregar(Tramo(BOGOTA, TUNJA, 150))
    primero.agregar(Tramo(TUNJA, BUCARAMANGA, 280))
    segundo = Trayecto("Bucaramanga -> Pamplona")
    segundo.agregar(Tramo(BUCARAMANGA, CUCUTA, 200))
    segundo.agregar(Tramo(CUCUTA, PAMPLONA, 70))
    itinerario = Trayecto("Itinerario")
    itinerario.agregar(primero)
    itinerario.agregar(segundo)
    return itinerario


def main() -> None:
    itinerario = armar_itinerario()
    coleccion = ColeccionItinerario(itinerario)
    print("PATRON ITERATOR -- route-optimization-service\n")
    print("Itinerario: Bogota -> Bucaramanga -> Pamplona (arbol de 3 niveles)\n")

    print("1) IteradorTramos: en profundidad, solo las hojas, en orden de viaje\n")
    for numero, tramo in enumerate(coleccion.crear_iterador_tramos(), start=1):
        origen, destino = (NOMBRES[n] for n in tramo.nodos())
        print(f"   tramo {numero}: {origen:<12} -> {destino:<12} {tramo.distancia_km():>5.0f} km")

    print("\n2) IteradorPorNiveles: en anchura, todos los nodos con su nivel\n")
    for nivel, componente in coleccion.crear_iterador_por_niveles():
        tipo = "tramo" if isinstance(componente, Tramo) else "trayecto"
        nombre = (
            " -> ".join(NOMBRES[n] for n in componente.nodos()[:2])
            if isinstance(componente, Tramo)
            else componente.nombre
        )
        print(f"   {'    ' * nivel}nivel {nivel}  [{tipo}] {nombre}")

    print("\n3) Dos iteradores sobre el mismo arbol, cada uno con su propio avance\n")
    en_profundidad = coleccion.crear_iterador_tramos()
    por_niveles = coleccion.crear_iterador_por_niveles()
    print(f"   profundidad -> primer tramo : {en_profundidad.siguiente().distancia_km():.0f} km")
    print(f"   niveles     -> primer nodo  : {por_niveles.siguiente()[1].nombre}")
    print(f"   profundidad -> segundo tramo: {en_profundidad.siguiente().distancia_km():.0f} km")

    print("\n4) Hoja de ruta paso a paso (se arma recorriendo con IteradorTramos)\n")
    print(f"   {'#':<3}{'tramo':<26}{'km':>6}{'recorrido':>11}{'falta':>8}")
    for paso in generar_hoja_de_ruta(itinerario, NOMBRES):
        tramo = f"{paso.origen} -> {paso.destino}"
        print(
            f"   {paso.orden:<3}{tramo:<26}{paso.distancia_km:>6.0f}"
            f"{paso.acumulado_km:>11.0f}{paso.restante_km:>8.0f}"
        )

    print("\nRESULTADO: el arbol se recorre con un ciclo simple y en el orden que se pida,")
    print("sin recursion ni conocer como esta armado.")


if __name__ == "__main__":
    main()
