"""Demostracion del patron STRATEGY en route-optimization-service.

Hay mas de una forma razonable de resolver dos decisiones del servicio:

  - Que ruta tomar entre dos nodos: la de menos kilometros (Dijkstra) o la de
    menos tramos (menos paradas intermedias).
  - Que vehiculo lleva la carga: el de mejor ajuste (menor capacidad suficiente)
    o el de mayor capacidad.

Cada forma es una estrategia intercambiable con la misma interfaz. El caso de uso
(el Contexto) usa la que le entreguen, sin condicionales ni saber cual es.
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/route-optimization-service, con el entorno virtual activo):
    python -m scripts.demo_strategy
"""

from uuid import uuid4

from app.domain.entities import Arista, EstadoVehiculo, VehiculoDisponible
from app.domain.estrategias import ESTRATEGIAS_RUTA, ESTRATEGIAS_VEHICULO

BOGOTA, TUNJA, BUCARAMANGA, CUCUTA = (uuid4() for _ in range(4))
NOMBRES = {BOGOTA: "Bogota", TUNJA: "Tunja", BUCARAMANGA: "Bucaramanga", CUCUTA: "Cucuta"}


def main() -> None:
    aristas = [
        Arista(BOGOTA, TUNJA, 150),
        Arista(TUNJA, BUCARAMANGA, 280),
        Arista(BUCARAMANGA, CUCUTA, 220),
        Arista(BOGOTA, CUCUTA, 700),  # atajo directo, mas largo
    ]
    print("PATRON STRATEGY -- route-optimization-service\n")
    print("Grafo: Bogota-Tunja 150, Tunja-Bucaramanga 280, Bucaramanga-Cucuta 220,")
    print("       y un tramo directo Bogota-Cucuta de 700 km\n")

    print("1) Misma ruta (Bogota -> Cucuta), distintas estrategias de ruta\n")
    print(f"   {'estrategia':<18}{'km':>6}{'tramos':>8}   recorrido")
    for estrategia in ESTRATEGIAS_RUTA.values():
        camino, distancia = estrategia.calcular(aristas, BOGOTA, CUCUTA)
        recorrido = " -> ".join(NOMBRES[n] for n in camino)
        print(f"   {estrategia.titulo:<18}{distancia:>6.0f}{len(camino) - 1:>8}   {recorrido}")

    flota = [
        VehiculoDisponible(uuid4(), "GRA300", 3000, EstadoVehiculo.DISPONIBLE),
        VehiculoDisponible(uuid4(), "PEQ100", 1000, EstadoVehiculo.DISPONIBLE),
        VehiculoDisponible(uuid4(), "MED200", 2000, EstadoVehiculo.DISPONIBLE),
    ]
    print("\n2) Carga de 800 kg: flota disponible PEQ100 (1000 kg), MED200 (2000), GRA300 (3000)\n")
    print(f"   {'estrategia':<18}{'elegido':<10}orden de preferencia")
    for estrategia in ESTRATEGIAS_VEHICULO.values():
        ordenados = estrategia.ordenar([v for v in flota if v.capacidad_kg >= 800])
        orden = " > ".join(v.placa for v in ordenados)
        print(f"   {estrategia.titulo:<18}{ordenados[0].placa:<10}{orden}")

    print("\n3) El Contexto no cambia: solo recibe otra estrategia\n")
    for clave in ESTRATEGIAS_RUTA:
        estrategia = ESTRATEGIAS_RUTA[clave]
        camino, distancia = estrategia.calcular(aristas, BOGOTA, CUCUTA)
        print(
            f"   contexto.estrategia_ruta = {type(estrategia).__name__:<16} -> {distancia:.0f} km"
        )

    print("\nRESULTADO: criterios intercambiables detras de una misma interfaz; agregar uno nuevo")
    print("es agregar una clase, sin tocar los casos de uso.")


if __name__ == "__main__":
    main()
