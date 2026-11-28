import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.application.observer.observadores import (
    ObservadorEstadisticas,
    ObservadorExcesoVelocidad,
    ObservadorSSE,
    crear_sistema_notificacion,
)
from app.application.observer.observer import (
    EventoTelemetria,
    NotificadorTelemetria,
    ObservadorTelemetria,
)
from app.application.use_cases.telemetria_use_cases import IngestarTelemetria
from app.domain.entities import VehiculoConocido
from app.infrastructure.realtime.in_memory_broadcaster import InMemoryBroadcaster
from tests.unit.fakes import FakeTelemetriaRepository, FakeVehiculoConocidoRepository

V1, V2 = uuid4(), uuid4()


def _payload(vehiculo_id, velocidad, lat=4.7, lon=-74.0):
    return {
        "vehiculo_id": str(vehiculo_id),
        "latitud": lat,
        "longitud": lon,
        "velocidad_kmh": velocidad,
        "estado_movimiento": "EN_MOVIMIENTO" if velocidad >= 1 else "DETENIDO",
        "timestamp": datetime.now(UTC).isoformat(),
    }


class Grabador(ObservadorTelemetria):
    def __init__(self):
        self.eventos: list[EventoTelemetria] = []

    async def actualizar(self, evento):
        self.eventos.append(evento)


class Roto(ObservadorTelemetria):
    async def actualizar(self, evento):
        raise RuntimeError("fallo del observador")


def test_el_observador_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        ObservadorTelemetria()  # type: ignore[abstract]


async def test_el_sujeto_avisa_a_todos_los_observadores_en_orden():
    sujeto = NotificadorTelemetria()
    a, b = Grabador(), Grabador()
    sujeto.adjuntar(a)
    sujeto.adjuntar(b)

    await sujeto.publicar(V1, _payload(V1, 50))

    assert len(a.eventos) == len(b.eventos) == 1
    assert a.eventos[0].vehiculo_id == V1
    assert a.eventos[0].velocidad_kmh == 50
    assert a.eventos[0].payload["estado_movimiento"] == "EN_MOVIMIENTO"


async def test_un_observador_retirado_deja_de_enterarse():
    sujeto = NotificadorTelemetria()
    a, b = Grabador(), Grabador()
    sujeto.adjuntar(a)
    sujeto.adjuntar(b)

    await sujeto.publicar(V1, _payload(V1, 10))
    sujeto.retirar(a)
    await sujeto.publicar(V1, _payload(V1, 20))

    assert len(a.eventos) == 1
    assert len(b.eventos) == 2


async def test_adjuntar_dos_veces_el_mismo_observador_no_lo_duplica():
    sujeto = NotificadorTelemetria()
    a = Grabador()
    sujeto.adjuntar(a)
    sujeto.adjuntar(a)

    await sujeto.publicar(V1, _payload(V1, 10))

    assert len(a.eventos) == 1
    assert sujeto.observadores == (a,)


async def test_retirar_un_observador_desconocido_no_falla():
    NotificadorTelemetria().retirar(Grabador())


async def test_sin_observadores_publicar_no_hace_nada():
    await NotificadorTelemetria().publicar(V1, _payload(V1, 10))


async def test_un_observador_roto_no_impide_que_los_demas_se_enteren():
    sujeto = NotificadorTelemetria()
    antes, despues = Grabador(), Grabador()
    sujeto.adjuntar(antes)
    sujeto.adjuntar(Roto())
    sujeto.adjuntar(despues)

    await sujeto.publicar(V1, _payload(V1, 70))  # no lanza

    assert len(antes.eventos) == len(despues.eventos) == 1


async def test_el_sujeto_conserva_el_comportamiento_sse_del_puerto_realtime_broadcaster():
    sistema = crear_sistema_notificacion(InMemoryBroadcaster())

    async with sistema.notificador.suscribirse(V1) as cola:
        await sistema.notificador.publicar(V1, _payload(V1, 33))
        recibido = await asyncio.wait_for(cola.get(), timeout=1)

    assert recibido["velocidad_kmh"] == 33


async def test_suscribirse_sin_difusor_sse_da_un_error_claro():
    with pytest.raises(RuntimeError):
        NotificadorTelemetria().suscribirse(V1)


async def test_observador_sse_reenvia_el_payload_al_difusor():
    difusor = InMemoryBroadcaster()
    observador = ObservadorSSE(difusor)

    async with difusor.suscribirse(V1) as cola:
        await observador.actualizar(EventoTelemetria.desde_payload(V1, _payload(V1, 12)))
        assert (await asyncio.wait_for(cola.get(), timeout=1))["velocidad_kmh"] == 12


async def test_exceso_de_velocidad_registra_una_alerta_por_episodio():
    vigilante = ObservadorExcesoVelocidad(limite_kmh=100)
    sujeto = NotificadorTelemetria()
    sujeto.adjuntar(vigilante)

    for velocidad in (80, 120, 130, 90, 110, 100, 101):
        await sujeto.publicar(V1, _payload(V1, velocidad))

    # episodios: 120-130 (alerta 1), baja a 90, 110 (alerta 2), 100 no es exceso, 101 (alerta 3)
    assert [a.velocidad_kmh for a in vigilante.recientes()] == [101, 110, 120]
    assert vigilante.total == 3


async def test_exceso_de_velocidad_sigue_cada_vehiculo_por_separado():
    vigilante = ObservadorExcesoVelocidad(limite_kmh=100)
    sujeto = NotificadorTelemetria()
    sujeto.adjuntar(vigilante)

    await sujeto.publicar(V1, _payload(V1, 130))
    await sujeto.publicar(V2, _payload(V2, 140))
    await sujeto.publicar(V1, _payload(V1, 135))  # sigue el mismo episodio de V1

    assert vigilante.total == 2
    assert vigilante.vehiculos_en_exceso == 2
    await sujeto.publicar(V1, _payload(V1, 50))
    assert vigilante.vehiculos_en_exceso == 1


async def test_exceso_de_velocidad_guarda_la_posicion_y_respeta_la_capacidad():
    vigilante = ObservadorExcesoVelocidad(limite_kmh=100, capacidad=3)
    sujeto = NotificadorTelemetria()
    sujeto.adjuntar(vigilante)

    for i in range(5):
        await sujeto.publicar(V1, _payload(V1, 150, lat=4.0 + i))
        await sujeto.publicar(V1, _payload(V1, 50))  # cierra el episodio

    assert vigilante.total == 3
    assert [a.latitud for a in vigilante.recientes()] == [8.0, 7.0, 6.0]
    assert [a.latitud for a in vigilante.recientes(limite=1)] == [8.0]


async def test_estadisticas_cuentan_lecturas_y_el_ultimo_estado_de_cada_vehiculo():
    estadisticas = ObservadorEstadisticas()
    sujeto = NotificadorTelemetria()
    sujeto.adjuntar(estadisticas)

    await sujeto.publicar(V1, _payload(V1, 50))
    await sujeto.publicar(V2, _payload(V2, 0))
    await sujeto.publicar(V2, _payload(V2, 30))  # V2 arranca

    resumen = estadisticas.resumen()
    assert resumen.lecturas_recibidas == 3
    assert resumen.vehiculos_reportando == 2
    assert (resumen.en_movimiento, resumen.detenidos) == (2, 0)

    await sujeto.publicar(V1, _payload(V1, 0))  # V1 se detiene
    assert (estadisticas.resumen().en_movimiento, estadisticas.resumen().detenidos) == (1, 1)


async def test_la_ingesta_real_alimenta_a_todos_los_observadores_sin_cambiar_el_caso_de_uso():
    vehiculos = FakeVehiculoConocidoRepository()
    await vehiculos.registrar(VehiculoConocido(id=V1, placa="ABC123"))
    sistema = crear_sistema_notificacion(InMemoryBroadcaster())
    ingesta = IngestarTelemetria(FakeTelemetriaRepository(), vehiculos, sistema.notificador)

    async with sistema.notificador.suscribirse(V1) as cola:
        await ingesta.ejecutar(V1, 4.7, -74.0, 120.0)
        await ingesta.ejecutar(V1, 4.8, -74.1, 60.0)
        sse = [await asyncio.wait_for(cola.get(), timeout=1) for _ in range(2)]

    assert [m["velocidad_kmh"] for m in sse] == [120.0, 60.0]
    assert sistema.velocidad.total == 1
    assert sistema.estadisticas.resumen().lecturas_recibidas == 2


async def test_la_ingesta_no_falla_aunque_un_observador_este_roto():
    vehiculos = FakeVehiculoConocidoRepository()
    await vehiculos.registrar(VehiculoConocido(id=V1, placa="ABC123"))
    repo = FakeTelemetriaRepository()
    sujeto = NotificadorTelemetria()
    sujeto.adjuntar(Roto())
    ingesta = IngestarTelemetria(repo, vehiculos, sujeto)

    telemetria = await ingesta.ejecutar(V1, 4.7, -74.0, 50.0)

    assert telemetria.velocidad_kmh == 50.0
