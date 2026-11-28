from uuid import uuid4

import pytest

from app.domain.itinerario import ComponenteRuta, Tramo, Trayecto
from app.domain.visitantes_itinerario import (
    VisitanteEstimacion,
    VisitanteItinerario,
    VisitanteTramoMasLargo,
)

A, B, C, D = (uuid4() for _ in range(4))


def _itinerario() -> Trayecto:
    primero = Trayecto("A -> C")
    primero.agregar(Tramo(A, B, 100))
    primero.agregar(Tramo(B, C, 50))
    segundo = Trayecto("C -> D")
    segundo.agregar(Tramo(C, D, 250))
    itinerario = Trayecto("Itinerario")
    itinerario.agregar(primero)
    itinerario.agregar(segundo)
    return itinerario


def test_el_visitante_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        VisitanteItinerario()  # type: ignore[abstract]


def test_todos_los_elementos_del_composite_aceptan_visitantes():
    assert hasattr(ComponenteRuta, "aceptar")
    assert isinstance(Tramo(A, B, 1), ComponenteRuta)


def test_el_tramo_se_deja_visitar_por_el_metodo_de_su_tipo():
    visitados: list[str] = []

    class Espia(VisitanteItinerario):
        def visitar_tramo(self, tramo):
            visitados.append("tramo")

        def visitar_trayecto(self, trayecto):
            visitados.append("trayecto")

    Tramo(A, B, 1).aceptar(Espia())
    Trayecto("t").aceptar(Espia())

    assert visitados == ["tramo", "trayecto"]  # doble despacho: cada nodo llama al suyo


def test_por_defecto_un_trayecto_deja_pasar_al_visitante_por_todos_sus_hijos():
    contados: list[float] = []

    class Contador(VisitanteItinerario):
        def visitar_tramo(self, tramo):
            contados.append(tramo.distancia_km())

    _itinerario().aceptar(Contador())

    assert contados == [100, 50, 250]


def test_estimacion_suma_tiempo_combustible_y_costo():
    visitante = VisitanteEstimacion(velocidad_kmh=50, consumo_l_100km=20, precio_litro=3_000)

    _itinerario().aceptar(visitante)
    r = visitante.resultado

    assert r.distancia_km == 400
    assert r.tiempo_horas == pytest.approx(8.0)  # 400 km / 50 km/h
    assert r.combustible_litros == pytest.approx(80.0)  # 400 km * 20 L / 100
    assert r.costo_combustible == pytest.approx(240_000)  # 80 L * 3 000


def test_estimacion_desglosa_por_trayecto_y_los_desgloses_suman_el_total():
    visitante = VisitanteEstimacion(velocidad_kmh=50, consumo_l_100km=20, precio_litro=3_000)

    _itinerario().aceptar(visitante)
    por_trayecto = visitante.resultado.por_trayecto

    assert [t.nombre for t in por_trayecto] == ["A -> C", "C -> D"]
    assert [t.distancia_km for t in por_trayecto] == [150, 250]
    assert sum(t.costo for t in por_trayecto) == pytest.approx(
        visitante.resultado.costo_combustible
    )
    assert sum(t.tiempo_horas for t in por_trayecto) == pytest.approx(
        visitante.resultado.tiempo_horas
    )


def test_estimacion_con_valores_por_defecto():
    visitante = VisitanteEstimacion()

    Tramo(A, B, 120).aceptar(visitante)

    assert visitante.resultado.tiempo_horas == pytest.approx(2.0)  # 120 km a 60 km/h
    assert visitante.resultado.combustible_litros == pytest.approx(33.6)  # 28 L / 100 km


@pytest.mark.parametrize(
    ("velocidad", "consumo", "precio"), [(0, 20, 1), (50, 0, 1), (50, 20, -1), (-5, 20, 1)]
)
def test_estimacion_rechaza_parametros_invalidos(velocidad, consumo, precio):
    with pytest.raises(ValueError):
        VisitanteEstimacion(velocidad, consumo, precio)


def test_tramo_mas_largo():
    visitante = VisitanteTramoMasLargo()

    _itinerario().aceptar(visitante)

    assert visitante.tramo is not None
    assert (visitante.tramo.origen_id, visitante.tramo.destino_id) == (C, D)
    assert visitante.tramo.distancia_km == 250


def test_tramo_mas_largo_sin_tramos_es_none():
    visitante = VisitanteTramoMasLargo()

    Trayecto("vacio").aceptar(visitante)

    assert visitante.tramo is None


def test_varios_visitantes_sobre_el_mismo_arbol_sin_modificarlo():
    itinerario = _itinerario()
    distancia_antes = itinerario.distancia_km()

    itinerario.aceptar(VisitanteEstimacion())
    itinerario.aceptar(VisitanteTramoMasLargo())

    assert itinerario.distancia_km() == distancia_antes
    assert itinerario.cantidad_tramos() == 3
