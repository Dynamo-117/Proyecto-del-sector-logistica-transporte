from uuid import uuid4

import pytest

from app.domain.iterador_itinerario import (
    ColeccionItinerario,
    IteradorItinerario,
    IteradorPorNiveles,
    IteradorTramos,
    generar_hoja_de_ruta,
)
from app.domain.itinerario import Tramo, Trayecto

A, B, C, D, E = (uuid4() for _ in range(5))
NOMBRES = {A: "Bogota", B: "Tunja", C: "Bucaramanga", D: "Cucuta", E: "Pamplona"}


def _itinerario() -> Trayecto:
    """Itinerario -> [A->C: (A-B, B-C)], [C->E: (C-D, D-E)]"""
    primero = Trayecto("Bogota -> Bucaramanga")
    primero.agregar(Tramo(A, B, 150))
    primero.agregar(Tramo(B, C, 280))
    segundo = Trayecto("Bucaramanga -> Pamplona")
    segundo.agregar(Tramo(C, D, 200))
    segundo.agregar(Tramo(D, E, 70))
    itinerario = Trayecto("Itinerario")
    itinerario.agregar(primero)
    itinerario.agregar(segundo)
    return itinerario


def test_el_iterador_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        IteradorItinerario()  # type: ignore[abstract]


def test_iterador_de_tramos_entrega_solo_las_hojas_en_orden_de_viaje():
    tramos = list(IteradorTramos(_itinerario()))

    assert [t.nodos() for t in tramos] == [[A, B], [B, C], [C, D], [D, E]]
    assert all(isinstance(t, Tramo) for t in tramos)


def test_iterador_de_tramos_se_puede_usar_a_mano_con_hay_siguiente():
    iterador = IteradorTramos(_itinerario())
    distancias = []
    while iterador.hay_siguiente():
        distancias.append(iterador.siguiente().distancia_km())

    assert distancias == [150, 280, 200, 70]
    with pytest.raises(StopIteration):
        iterador.siguiente()


def test_iterador_de_tramos_con_un_solo_tramo_o_un_trayecto_vacio():
    assert [t.distancia_km() for t in IteradorTramos(Tramo(A, B, 9))] == [9]
    assert list(IteradorTramos(Trayecto("vacio"))) == []


def test_iterador_de_tramos_cubre_trayectos_anidados_a_cualquier_profundidad():
    raiz = Trayecto("raiz")
    actual = raiz
    for i in range(500):  # mas profundo que el limite de recursion de Python
        hijo = Trayecto(f"nivel {i}")
        actual.agregar(hijo)
        actual = hijo
    actual.agregar(Tramo(A, B, 1))

    assert len(list(IteradorTramos(raiz))) == 1


def test_iterador_por_niveles_entrega_todos_los_nodos_de_arriba_hacia_abajo():
    recorrido = [(nivel, c.nombre) for nivel, c in IteradorPorNiveles(_itinerario())]

    assert [n for n, _ in recorrido] == [0, 1, 1, 2, 2, 2, 2]
    assert recorrido[0] == (0, "Itinerario")
    assert [nombre for n, nombre in recorrido if n == 1] == [
        "Bogota -> Bucaramanga",
        "Bucaramanga -> Pamplona",
    ]


def test_dos_recorridos_distintos_sobre_el_mismo_arbol_no_se_estorban():
    coleccion = ColeccionItinerario(_itinerario())
    en_profundidad = coleccion.crear_iterador_tramos()
    por_niveles = coleccion.crear_iterador_por_niveles()

    primer_tramo = en_profundidad.siguiente()
    raiz = por_niveles.siguiente()

    assert primer_tramo.nodos() == [A, B]
    assert raiz[1].nombre == "Itinerario"
    assert len(list(en_profundidad)) == 3  # los que faltaban


def test_la_coleccion_es_iterable_directamente():
    assert [t.distancia_km() for t in ColeccionItinerario(_itinerario())] == [150, 280, 200, 70]


def test_hoja_de_ruta_acumula_la_distancia_y_lo_que_falta():
    pasos = generar_hoja_de_ruta(_itinerario(), NOMBRES)

    assert [p.orden for p in pasos] == [1, 2, 3, 4]
    assert [(p.origen, p.destino) for p in pasos][0] == ("Bogota", "Tunja")
    assert [p.acumulado_km for p in pasos] == [150, 430, 630, 700]
    assert [p.restante_km for p in pasos] == [550, 270, 70, 0]
    assert [p.trayecto for p in pasos] == [
        "Bogota -> Bucaramanga",
        "Bogota -> Bucaramanga",
        "Bucaramanga -> Pamplona",
        "Bucaramanga -> Pamplona",
    ]


def test_hoja_de_ruta_de_un_itinerario_sin_trayectos_intermedios():
    itinerario = Trayecto("Itinerario")
    itinerario.agregar(Tramo(A, B, 150))

    pasos = generar_hoja_de_ruta(itinerario, NOMBRES)

    assert len(pasos) == 1
    assert pasos[0].restante_km == 0
