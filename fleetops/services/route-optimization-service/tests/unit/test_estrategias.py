from uuid import uuid4

import pytest

from app.application.use_cases.asignacion_use_cases import SolicitarAsignacionCarga
from app.application.use_cases.comparacion_use_cases import CompararEstrategiasRuta
from app.application.use_cases.plan_use_cases import PlanificarRutaConParadas
from app.domain.entities import Arista, EstadoVehiculo, Nodo, VehiculoDisponible
from app.domain.estrategias import (
    ESTRATEGIAS_RUTA,
    EstrategiaRuta,
    EstrategiaVehiculo,
    MayorCapacidad,
    MejorAjuste,
    RutaMasCorta,
    RutaMenosTramos,
    obtener_estrategia_ruta,
    obtener_estrategia_vehiculo,
)
from app.domain.exceptions import (
    CriterioDesconocido,
    NodoNoEncontrado,
    PlanInvalido,
    SinRutaEnGrafo,
)
from tests.unit.fakes import (
    FakeAristaRepository,
    FakeCargaRepository,
    FakeNodoRepository,
    FakeRutaRepository,
    FakeVehiculoDisponibleRepository,
)

A, B, C, D, ISLA = (uuid4() for _ in range(5))


def _grafo() -> list[Arista]:
    """A-B-C-D en cadena (3 tramos, 30 km) y un atajo directo A-D de 50 km."""
    return [
        Arista(A, B, 10),
        Arista(B, C, 10),
        Arista(C, D, 10),
        Arista(A, D, 50),
    ]


def test_las_estrategias_abstractas_no_se_pueden_instanciar():
    with pytest.raises(TypeError):
        EstrategiaRuta()  # type: ignore[abstract]
    with pytest.raises(TypeError):
        EstrategiaVehiculo()  # type: ignore[abstract]


def test_menor_distancia_prefiere_el_camino_de_menos_kilometros():
    camino, distancia = RutaMasCorta().calcular(_grafo(), A, D)

    assert camino == [A, B, C, D]
    assert distancia == 30


def test_menos_tramos_prefiere_el_atajo_aunque_tenga_mas_kilometros():
    camino, distancia = RutaMenosTramos().calcular(_grafo(), A, D)

    assert camino == [A, D]
    assert distancia == 50


def test_menos_tramos_desempata_por_distancia():
    aristas = [Arista(A, B, 10), Arista(B, D, 10), Arista(A, C, 5), Arista(C, D, 5)]

    camino, distancia = RutaMenosTramos().calcular(aristas, A, D)

    assert camino == [A, C, D]  # ambos tienen 2 tramos; este suma 10 km y el otro 20
    assert distancia == 10


def test_ambas_estrategias_coinciden_cuando_no_hay_alternativas():
    aristas = [Arista(A, B, 10), Arista(B, C, 20)]

    assert RutaMasCorta().calcular(aristas, A, C) == RutaMenosTramos().calcular(aristas, A, C)


def test_origen_igual_a_destino_en_ambas():
    assert RutaMasCorta().calcular(_grafo(), A, A) == ([A], 0.0)
    assert RutaMenosTramos().calcular(_grafo(), A, A) == ([A], 0.0)


@pytest.mark.parametrize("estrategia", [RutaMasCorta(), RutaMenosTramos()])
def test_sin_camino_ambas_lanzan_el_mismo_error(estrategia):
    with pytest.raises(SinRutaEnGrafo):
        estrategia.calcular(_grafo(), A, ISLA)


def test_fabrica_de_estrategias_de_ruta():
    assert isinstance(obtener_estrategia_ruta("distancia"), RutaMasCorta)
    assert isinstance(obtener_estrategia_ruta("menos_tramos"), RutaMenosTramos)
    with pytest.raises(CriterioDesconocido) as error:
        obtener_estrategia_ruta("inventada")
    assert "distancia" in error.value.mensaje


def test_fabrica_de_estrategias_de_vehiculo():
    assert isinstance(obtener_estrategia_vehiculo("mejor_ajuste"), MejorAjuste)
    assert isinstance(obtener_estrategia_vehiculo("mayor_capacidad"), MayorCapacidad)
    with pytest.raises(CriterioDesconocido):
        obtener_estrategia_vehiculo("inventada")


def _vehiculos():
    return [
        VehiculoDisponible(uuid4(), "GGG300", 3000, EstadoVehiculo.DISPONIBLE),
        VehiculoDisponible(uuid4(), "PPP100", 1000, EstadoVehiculo.DISPONIBLE),
        VehiculoDisponible(uuid4(), "MMM200", 2000, EstadoVehiculo.DISPONIBLE),
    ]


def test_mejor_ajuste_ordena_de_menor_a_mayor_capacidad():
    assert [v.placa for v in MejorAjuste().ordenar(_vehiculos())] == ["PPP100", "MMM200", "GGG300"]


def test_mayor_capacidad_ordena_de_mayor_a_menor():
    assert [v.placa for v in MayorCapacidad().ordenar(_vehiculos())] == [
        "GGG300",
        "MMM200",
        "PPP100",
    ]


def test_las_estrategias_de_vehiculo_no_modifican_la_lista_original():
    original = _vehiculos()
    copia = list(original)

    MayorCapacidad().ordenar(original)

    assert original == copia


# --- el Contexto: los casos de uso usan la estrategia que les entreguen -------------------------


@pytest.fixture
async def repos():
    repos = {
        "nodo": FakeNodoRepository(),
        "arista": FakeAristaRepository(),
        "carga": FakeCargaRepository(),
        "ruta": FakeRutaRepository(),
        "vehiculo": FakeVehiculoDisponibleRepository(),
    }
    for nodo_id, nombre in ((A, "A"), (B, "B"), (C, "C"), (D, "D")):
        await repos["nodo"].crear(Nodo(nombre=nombre, latitud=0, longitud=0, id=nodo_id))
    for arista in _grafo():
        await repos["arista"].crear(arista)
    for vehiculo in _vehiculos():
        await repos["vehiculo"].registrar_o_actualizar(vehiculo)
    return repos


def _caso_de_uso(repos, **estrategias) -> SolicitarAsignacionCarga:
    return SolicitarAsignacionCarga(
        repos["nodo"],
        repos["arista"],
        repos["carga"],
        repos["ruta"],
        repos["vehiculo"],
        **estrategias,
    )


async def test_sin_estrategias_el_comportamiento_es_el_de_siempre(repos):
    ruta = await _caso_de_uso(repos).ejecutar(A, D, 500, 1)

    assert ruta.distancia_km == 30
    assert (await repos["vehiculo"].obtener(ruta.vehiculo_id)).placa == "PPP100"


async def test_el_contexto_usa_la_estrategia_de_ruta_recibida(repos):
    ruta = await _caso_de_uso(repos, estrategia_ruta=RutaMenosTramos()).ejecutar(A, D, 500, 1)

    assert ruta.distancia_km == 50
    assert ruta.nodos == [A, D]


async def test_el_contexto_usa_la_estrategia_de_vehiculo_recibida(repos):
    ruta = await _caso_de_uso(repos, estrategia_vehiculo=MayorCapacidad()).ejecutar(A, D, 500, 1)

    assert (await repos["vehiculo"].obtener(ruta.vehiculo_id)).placa == "GGG300"


async def test_la_estrategia_de_vehiculo_respeta_la_capacidad_minima(repos):
    ruta = await _caso_de_uso(repos, estrategia_vehiculo=MejorAjuste()).ejecutar(A, D, 2500, 1)

    assert (await repos["vehiculo"].obtener(ruta.vehiculo_id)).placa == "GGG300"


async def test_las_dos_estrategias_se_combinan(repos):
    caso = _caso_de_uso(
        repos, estrategia_ruta=RutaMenosTramos(), estrategia_vehiculo=MayorCapacidad()
    )

    ruta = await caso.ejecutar(A, D, 100, 1)

    assert ruta.distancia_km == 50
    assert (await repos["vehiculo"].obtener(ruta.vehiculo_id)).placa == "GGG300"


async def test_el_plan_con_paradas_tambien_acepta_estrategia(repos):
    por_distancia, _ = await PlanificarRutaConParadas(repos["nodo"], repos["arista"]).ejecutar(
        [A, D]
    )
    por_tramos, _ = await PlanificarRutaConParadas(
        repos["nodo"], repos["arista"], RutaMenosTramos()
    ).ejecutar([A, D])

    assert (por_distancia.distancia_km(), por_distancia.cantidad_tramos()) == (30, 3)
    assert (por_tramos.distancia_km(), por_tramos.cantidad_tramos()) == (50, 1)


async def test_comparar_estrategias_devuelve_un_resultado_por_estrategia(repos):
    comparacion = await CompararEstrategiasRuta(repos["nodo"], repos["arista"]).ejecutar(A, D)

    assert (comparacion.origen, comparacion.destino) == ("A", "D")
    assert [r.clave for r in comparacion.resultados] == list(ESTRATEGIAS_RUTA)
    por_clave = {r.clave: r for r in comparacion.resultados}
    assert (por_clave["distancia"].distancia_km, por_clave["distancia"].cantidad_tramos) == (30, 3)
    assert (por_clave["menos_tramos"].distancia_km, por_clave["menos_tramos"].cantidad_tramos) == (
        50,
        1,
    )
    assert por_clave["distancia"].recorrido == ["A", "B", "C", "D"]


async def test_comparar_valida_los_nodos(repos):
    comparador = CompararEstrategiasRuta(repos["nodo"], repos["arista"])

    with pytest.raises(NodoNoEncontrado):
        await comparador.ejecutar(A, uuid4())
    with pytest.raises(PlanInvalido):
        await comparador.ejecutar(A, A)
