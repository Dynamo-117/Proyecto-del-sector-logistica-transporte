import asyncio

import pytest_asyncio

from app.api.dependencies import (
    get_broadcaster,
    get_observador_estadisticas,
    get_observador_velocidad,
)
from app.application.observer.observadores import crear_sistema_notificacion
from app.infrastructure.realtime.in_memory_broadcaster import InMemoryBroadcaster


@pytest_asyncio.fixture
async def sistema(app):
    """La misma conexion que hace main.py: sujeto + tres observadores."""
    sistema = crear_sistema_notificacion(InMemoryBroadcaster())
    app.dependency_overrides[get_broadcaster] = lambda: sistema.notificador
    app.dependency_overrides[get_observador_velocidad] = lambda: sistema.velocidad
    app.dependency_overrides[get_observador_estadisticas] = lambda: sistema.estadisticas
    return sistema


async def _lectura(client, vehiculo_id, velocidad):
    respuesta = await client.post(
        "/telemetria",
        json={
            "vehiculo_id": str(vehiculo_id),
            "latitud": 4.7,
            "longitud": -74.0,
            "velocidad_kmh": velocidad,
        },
    )
    assert respuesta.status_code == 201


async def test_sin_lecturas_no_hay_alertas_ni_estadisticas(client, sistema):
    alertas = await client.get("/alertas-velocidad")
    estadisticas = await client.get("/estadisticas")

    assert alertas.status_code == 200
    assert alertas.json() == {
        "limite_kmh": 100.0,
        "total": 0,
        "vehiculos_en_exceso": 0,
        "alertas": [],
    }
    assert estadisticas.json() == {
        "lecturas_recibidas": 0,
        "vehiculos_reportando": 0,
        "en_movimiento": 0,
        "detenidos": 0,
    }


async def test_la_ingesta_alimenta_alertas_de_velocidad_y_estadisticas(
    client, sistema, vehiculo_conocido
):
    for velocidad in (60, 120, 130, 40):
        await _lectura(client, vehiculo_conocido, velocidad)

    alertas = (await client.get("/alertas-velocidad")).json()
    estadisticas = (await client.get("/estadisticas")).json()

    assert alertas["total"] == 1  # un solo episodio: 120 y 130 seguidos
    assert alertas["alertas"][0]["vehiculo_id"] == str(vehiculo_conocido)
    assert alertas["alertas"][0]["velocidad_kmh"] == 120
    assert alertas["alertas"][0]["limite_kmh"] == 100
    assert alertas["vehiculos_en_exceso"] == 0  # ya bajo a 40
    assert estadisticas["lecturas_recibidas"] == 4
    assert estadisticas["vehiculos_reportando"] == 1
    assert estadisticas["en_movimiento"] == 1


async def test_el_parametro_limit_acota_las_alertas(client, sistema, vehiculo_conocido):
    for _ in range(3):
        await _lectura(client, vehiculo_conocido, 150)
        await _lectura(client, vehiculo_conocido, 20)

    todas = (await client.get("/alertas-velocidad")).json()
    una = (await client.get("/alertas-velocidad?limit=1")).json()

    assert todas["total"] == 3
    assert len(una["alertas"]) == 1
    assert (await client.get("/alertas-velocidad?limit=0")).status_code == 422


async def test_el_stream_sse_sigue_recibiendo_las_lecturas_con_el_sujeto(
    client, sistema, vehiculo_conocido
):
    async with sistema.notificador.suscribirse(vehiculo_conocido) as cola:
        await _lectura(client, vehiculo_conocido, 77)
        recibido = await asyncio.wait_for(cola.get(), timeout=1)

    assert recibido["velocidad_kmh"] == 77
    assert recibido["vehiculo_id"] == str(vehiculo_conocido)
