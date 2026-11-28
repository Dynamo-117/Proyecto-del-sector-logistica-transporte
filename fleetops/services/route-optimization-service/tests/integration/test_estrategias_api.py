from uuid import uuid4

import pytest_asyncio

from app.infrastructure.db.models import VehiculoDisponibleModel


async def _nodo(client, nombre):
    return (
        await client.post("/nodos", json={"nombre": nombre, "latitud": 0, "longitud": 0})
    ).json()


async def _conectar(client, origen, destino, km):
    await client.post(
        f"/nodos/{origen['id']}/conexiones",
        json={"nodo_destino_id": destino["id"], "distancia_km": km},
    )


@pytest_asyncio.fixture
async def grafo(client):
    """Bogota-Tunja-Bucaramanga-Cucuta en cadena (650 km, 3 tramos) y un atajo
    directo Bogota-Cucuta de 700 km."""
    a, b, c, d = [await _nodo(client, n) for n in ("Bogota", "Tunja", "Bucaramanga", "Cucuta")]
    await _conectar(client, a, b, 150)
    await _conectar(client, b, c, 280)
    await _conectar(client, c, d, 220)
    await _conectar(client, a, d, 700)
    return a, b, c, d


@pytest_asyncio.fixture
async def dos_vehiculos(session_factory):
    ids = {}
    async with session_factory() as session:
        for placa, capacidad in (("PEQ100", 1000), ("GRA300", 3000)):
            vehiculo_id = uuid4()
            ids[placa] = vehiculo_id
            session.add(
                VehiculoDisponibleModel(
                    id=vehiculo_id, placa=placa, capacidad_kg=capacidad, estado="DISPONIBLE"
                )
            )
        await session.commit()
    return ids


async def test_listar_estrategias_disponibles(client):
    respuesta = await client.get("/estrategias")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert [e["clave"] for e in cuerpo["rutas"]] == ["distancia", "menos_tramos"]
    assert [e["clave"] for e in cuerpo["vehiculos"]] == ["mejor_ajuste", "mayor_capacidad"]
    assert all(e["titulo"] and e["descripcion"] for e in cuerpo["rutas"] + cuerpo["vehiculos"])


async def test_comparar_estrategias_de_ruta(client, grafo):
    a, _, _, d = grafo

    respuesta = await client.post(
        "/comparaciones", json={"origen_nodo_id": a["id"], "destino_nodo_id": d["id"]}
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["origen"], cuerpo["destino"]) == ("Bogota", "Cucuta")
    por_clave = {r["clave"]: r for r in cuerpo["resultados"]}
    assert por_clave["distancia"]["distancia_km"] == 650
    assert por_clave["distancia"]["cantidad_tramos"] == 3
    assert por_clave["distancia"]["recorrido"] == ["Bogota", "Tunja", "Bucaramanga", "Cucuta"]
    assert por_clave["distancia"]["mas_corta"] is True
    assert por_clave["distancia"]["menos_tramos"] is False
    assert por_clave["menos_tramos"]["distancia_km"] == 700
    assert por_clave["menos_tramos"]["cantidad_tramos"] == 1
    assert por_clave["menos_tramos"]["menos_tramos"] is True
    assert por_clave["menos_tramos"]["mas_corta"] is False


async def test_comparar_con_nodo_inexistente_devuelve_404(client, grafo):
    a, *_ = grafo

    respuesta = await client.post(
        "/comparaciones", json={"origen_nodo_id": a["id"], "destino_nodo_id": str(uuid4())}
    )

    assert respuesta.status_code == 404


async def test_comparar_origen_igual_a_destino_devuelve_422(client, grafo):
    a, *_ = grafo

    respuesta = await client.post(
        "/comparaciones", json={"origen_nodo_id": a["id"], "destino_nodo_id": a["id"]}
    )

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "PLAN_INVALIDO"


async def test_cargas_sin_parametros_se_comportan_como_siempre(client, grafo, dos_vehiculos):
    a, _, _, d = grafo

    respuesta = await client.post(
        "/cargas",
        json={
            "origen_nodo_id": a["id"],
            "destino_nodo_id": d["id"],
            "peso_kg": 500,
            "volumen_m3": 1,
        },
    )

    assert respuesta.status_code == 201
    ruta = respuesta.json()
    assert ruta["distancia_km"] == 650
    assert ruta["vehiculo_placa"] == "PEQ100"
    assert (ruta["criterio_ruta"], ruta["estrategia_vehiculo"]) == ("distancia", "mejor_ajuste")


async def test_cargas_con_estrategias_elegidas(client, grafo, dos_vehiculos):
    a, _, _, d = grafo

    respuesta = await client.post(
        "/cargas?criterio_ruta=menos_tramos&estrategia_vehiculo=mayor_capacidad",
        json={
            "origen_nodo_id": a["id"],
            "destino_nodo_id": d["id"],
            "peso_kg": 500,
            "volumen_m3": 1,
        },
    )

    assert respuesta.status_code == 201
    ruta = respuesta.json()
    assert ruta["distancia_km"] == 700
    assert len(ruta["nodos"]) == 2
    assert ruta["vehiculo_placa"] == "GRA300"
    assert (ruta["criterio_ruta"], ruta["estrategia_vehiculo"]) == (
        "menos_tramos",
        "mayor_capacidad",
    )


async def test_cargas_con_estrategia_desconocida_devuelve_422(client, grafo, dos_vehiculos):
    a, _, _, d = grafo

    respuesta = await client.post(
        "/cargas?criterio_ruta=inventado",
        json={
            "origen_nodo_id": a["id"],
            "destino_nodo_id": d["id"],
            "peso_kg": 500,
            "volumen_m3": 1,
        },
    )

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "CRITERIO_DESCONOCIDO"


async def test_plan_incluye_hoja_de_ruta_estimacion_y_tramo_mas_largo(client, grafo):
    a, b, c, d = grafo

    respuesta = await client.post(
        "/planes",
        json={
            "paradas": [a["id"], c["id"], d["id"]],
            "velocidad_kmh": 50,
            "consumo_l_100km": 20,
            "precio_litro": 3000,
        },
    )

    assert respuesta.status_code == 200
    plan = respuesta.json()
    assert plan["criterio"] == "distancia"
    assert plan["distancia_km"] == 650
    assert plan["profundidad_arbol"] == 3  # itinerario -> trayectos -> tramos
    # Iterator: la hoja de ruta recorre los 3 tramos en orden, acumulando
    hoja = plan["hoja_de_ruta"]
    assert [(p["origen"], p["destino"]) for p in hoja] == [
        ("Bogota", "Tunja"),
        ("Tunja", "Bucaramanga"),
        ("Bucaramanga", "Cucuta"),
    ]
    assert [p["acumulado_km"] for p in hoja] == [150, 430, 650]
    assert [p["restante_km"] for p in hoja] == [500, 220, 0]
    # Visitor: estimacion y tramo mas largo sobre el mismo arbol
    estimacion = plan["estimacion"]
    assert estimacion["tiempo_horas"] == 13.0  # 650 km a 50 km/h
    assert estimacion["combustible_litros"] == 130.0  # 650 km * 20 L / 100
    assert estimacion["costo_combustible"] == 390_000
    assert [t["nombre"] for t in estimacion["por_trayecto"]] == [
        "Bogota -> Bucaramanga",
        "Bucaramanga -> Cucuta",
    ]
    assert plan["tramo_mas_largo"] == {
        "origen": "Tunja",
        "destino": "Bucaramanga",
        "distancia_km": 280,
    }


async def test_plan_con_criterio_menos_tramos(client, grafo):
    a, _, _, d = grafo

    respuesta = await client.post(
        "/planes", json={"paradas": [a["id"], d["id"]], "criterio": "menos_tramos"}
    )

    assert respuesta.status_code == 200
    plan = respuesta.json()
    assert plan["criterio"] == "menos_tramos"
    assert plan["cantidad_tramos"] == 1
    assert plan["distancia_km"] == 700
    assert len(plan["hoja_de_ruta"]) == 1


async def test_plan_con_criterio_desconocido_o_parametros_invalidos_devuelve_422(client, grafo):
    a, _, _, d = grafo

    criterio = await client.post(
        "/planes", json={"paradas": [a["id"], d["id"]], "criterio": "inventado"}
    )
    velocidad = await client.post(
        "/planes", json={"paradas": [a["id"], d["id"]], "velocidad_kmh": 0}
    )

    assert criterio.status_code == 422
    assert criterio.json()["codigo"] == "CRITERIO_DESCONOCIDO"
    assert velocidad.status_code == 422
