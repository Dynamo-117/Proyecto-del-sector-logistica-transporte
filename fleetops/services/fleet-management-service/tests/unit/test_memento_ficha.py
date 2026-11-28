from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.use_cases.ficha_use_cases import ListarHistorialFicha, RestaurarFichaTecnica
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo
from app.domain.entities import EstadoVehiculo, TipoVehiculo, Vehiculo
from app.domain.exceptions import SinHistorial, VehiculoNoEncontrado
from app.domain.memento_vehiculo import FichaTecnicaMemento
from tests.unit.fakes import FakeEventPublisher, FakeVehiculoRepository


@pytest.fixture
def entorno():
    return FakeVehiculoRepository(), FakeEventPublisher(), HistorialFichaTecnica()


async def _vehiculo(repo) -> Vehiculo:
    return await repo.crear(Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000))


def test_el_originador_crea_un_memento_con_su_ficha_tecnica():
    vehiculo = Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)

    memento = vehiculo.crear_memento("antes de editar")

    assert (memento.vehiculo_id, memento.tipo, memento.capacidad_kg) == (
        vehiculo.id,
        TipoVehiculo.CAMION,
        1000,
    )
    assert memento.motivo == "antes de editar"


def test_el_memento_es_inmutable():
    memento = Vehiculo("A", TipoVehiculo.MOTO, 50).crear_memento("x")

    with pytest.raises(FrozenInstanceError):
        memento.capacidad_kg = 9999  # type: ignore[misc]


def test_el_originador_se_restaura_desde_el_memento():
    vehiculo = Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    memento = vehiculo.crear_memento("x")
    vehiculo.tipo, vehiculo.capacidad_kg = TipoVehiculo.MOTO, 80

    vehiculo.restaurar(memento)

    assert (vehiculo.tipo, vehiculo.capacidad_kg) == (TipoVehiculo.CAMION, 1000)


def test_restaurar_no_toca_el_estado_ni_el_conductor():
    vehiculo = Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    memento = vehiculo.crear_memento("x")
    conductor = uuid4()
    vehiculo.asignar_conductor(conductor)
    vehiculo.capacidad_kg = 5

    vehiculo.restaurar(memento)

    assert vehiculo.capacidad_kg == 1000
    assert (vehiculo.estado, vehiculo.conductor_id) == (EstadoVehiculo.EN_RUTA, conductor)


def test_un_memento_de_otro_vehiculo_se_rechaza():
    uno = Vehiculo(placa="A1", tipo=TipoVehiculo.CAMION, capacidad_kg=1)
    otro = Vehiculo(placa="B2", tipo=TipoVehiculo.CAMION, capacidad_kg=1)

    with pytest.raises(ValueError):
        uno.restaurar(otro.crear_memento("x"))


def test_el_cuidador_guarda_en_orden_y_entrega_el_mas_reciente_primero():
    cuidador, vehiculo_id = HistorialFichaTecnica(), uuid4()
    for capacidad in (100, 200, 300):
        cuidador.guardar(FichaTecnicaMemento.crear(vehiculo_id, TipoVehiculo.VAN, capacidad, "m"))

    assert [m.capacidad_kg for m in cuidador.listar(vehiculo_id)] == [300, 200, 100]
    assert cuidador.retirar_ultimo(vehiculo_id).capacidad_kg == 300  # type: ignore[union-attr]
    assert [m.capacidad_kg for m in cuidador.listar(vehiculo_id)] == [200, 100]


def test_el_cuidador_separa_los_vehiculos_y_tolera_los_desconocidos():
    cuidador, a, b = HistorialFichaTecnica(), uuid4(), uuid4()
    cuidador.guardar(FichaTecnicaMemento.crear(a, TipoVehiculo.VAN, 1, "m"))

    assert len(cuidador.listar(a)) == 1
    assert cuidador.listar(b) == []
    assert cuidador.retirar_ultimo(b) is None


def test_el_cuidador_descarta_lo_mas_antiguo_al_llenarse():
    cuidador, vehiculo_id = HistorialFichaTecnica(capacidad_por_vehiculo=3), uuid4()
    for capacidad in range(1, 6):
        cuidador.guardar(FichaTecnicaMemento.crear(vehiculo_id, TipoVehiculo.VAN, capacidad, "m"))

    assert [m.capacidad_kg for m in cuidador.listar(vehiculo_id)] == [5, 4, 3]


async def test_editar_la_ficha_guarda_un_memento_con_los_valores_anteriores(entorno):
    repo, publicador, historial = entorno
    vehiculo = await _vehiculo(repo)

    await ActualizarVehiculo(repo, publicador, historial=historial).ejecutar(
        vehiculo.id, tipo=TipoVehiculo.FURGON, capacidad_kg=1500
    )

    [memento] = historial.listar(vehiculo.id)
    assert (memento.tipo, memento.capacidad_kg) == (TipoVehiculo.CAMION, 1000)
    assert (vehiculo.tipo, vehiculo.capacidad_kg) == (TipoVehiculo.FURGON, 1500)


async def test_cambiar_solo_el_estado_o_repetir_los_mismos_valores_no_guarda_memento(entorno):
    repo, publicador, historial = entorno
    vehiculo = await _vehiculo(repo)
    actualizar = ActualizarVehiculo(repo, publicador, historial=historial)

    await actualizar.ejecutar(vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO)
    await actualizar.ejecutar(vehiculo.id, capacidad_kg=1000, tipo=TipoVehiculo.CAMION)

    assert historial.listar(vehiculo.id) == []


async def test_restaurar_deshace_las_ediciones_de_una_en_una_y_publica_el_evento(entorno):
    repo, publicador, historial = entorno
    vehiculo = await _vehiculo(repo)
    actualizar = ActualizarVehiculo(repo, publicador, historial=historial)
    await actualizar.ejecutar(vehiculo.id, capacidad_kg=1500)
    await actualizar.ejecutar(vehiculo.id, capacidad_kg=2000, tipo=TipoVehiculo.VAN)
    publicador.eventos.clear()
    restaurar = RestaurarFichaTecnica(repo, publicador, historial)

    await restaurar.ejecutar(vehiculo.id)
    assert (vehiculo.tipo, vehiculo.capacidad_kg) == (TipoVehiculo.CAMION, 1500)
    await restaurar.ejecutar(vehiculo.id)
    assert (vehiculo.tipo, vehiculo.capacidad_kg) == (TipoVehiculo.CAMION, 1000)

    assert [clave for clave, _ in publicador.eventos] == ["vehiculo.actualizado"] * 2
    assert publicador.eventos[-1][1]["capacidad_kg"] == 1000
    assert historial.listar(vehiculo.id) == []


async def test_restaurar_sin_historial_da_409_de_dominio(entorno):
    repo, publicador, historial = entorno
    vehiculo = await _vehiculo(repo)

    with pytest.raises(SinHistorial):
        await RestaurarFichaTecnica(repo, publicador, historial).ejecutar(vehiculo.id)


async def test_listar_y_restaurar_validan_que_el_vehiculo_exista(entorno):
    repo, publicador, historial = entorno

    with pytest.raises(VehiculoNoEncontrado):
        await ListarHistorialFicha(repo, historial).ejecutar(uuid4())
    with pytest.raises(VehiculoNoEncontrado):
        await RestaurarFichaTecnica(repo, publicador, historial).ejecutar(uuid4())
