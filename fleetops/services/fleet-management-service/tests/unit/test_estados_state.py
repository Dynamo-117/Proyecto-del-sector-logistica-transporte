from uuid import uuid4

import pytest

from app.application.use_cases.asignacion_use_cases import AsignarConductorAVehiculo
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo
from app.domain.entities import Conductor, EstadoVehiculo, TipoVehiculo, Vehiculo
from app.domain.estados_vehiculo import (
    Disponible,
    EnMantenimiento,
    EnRuta,
    EstadoVehiculoState,
    Inactivo,
    estado_para,
)
from app.domain.exceptions import TransicionEstadoInvalida, VehiculoNoDisponible
from tests.unit.fakes import (
    FakeConductorRepository,
    FakeEventPublisher,
    FakeVehiculoRepository,
)


def _vehiculo(estado=EstadoVehiculo.DISPONIBLE) -> Vehiculo:
    return Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000, estado=estado)


def test_el_estado_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        EstadoVehiculoState()  # type: ignore[abstract]


@pytest.mark.parametrize(
    ("estado", "clase"),
    [
        (EstadoVehiculo.DISPONIBLE, Disponible),
        (EstadoVehiculo.EN_RUTA, EnRuta),
        (EstadoVehiculo.MANTENIMIENTO, EnMantenimiento),
        (EstadoVehiculo.INACTIVO, Inactivo),
    ],
)
def test_cada_valor_del_enum_tiene_su_objeto_de_estado(estado, clase):
    assert isinstance(estado_para(estado), clase)
    assert estado_para(estado).estado == estado
    assert estado_para(estado).descripcion


def test_el_vehiculo_delega_su_comportamiento_en_el_estado_actual():
    vehiculo = _vehiculo()
    assert isinstance(vehiculo.comportamiento, Disponible)

    vehiculo.asignar_conductor(uuid4())

    assert vehiculo.estado == EstadoVehiculo.EN_RUTA
    assert isinstance(vehiculo.comportamiento, EnRuta)  # el objeto de estado cambio con el estado


def test_transiciones_permitidas_desde_cada_estado():
    assert _vehiculo(EstadoVehiculo.DISPONIBLE).transiciones_permitidas == [
        EstadoVehiculo.INACTIVO,
        EstadoVehiculo.MANTENIMIENTO,
    ]
    assert _vehiculo(EstadoVehiculo.EN_RUTA).transiciones_permitidas == [
        EstadoVehiculo.DISPONIBLE,
        EstadoVehiculo.INACTIVO,
        EstadoVehiculo.MANTENIMIENTO,
    ]
    assert _vehiculo(EstadoVehiculo.MANTENIMIENTO).transiciones_permitidas == [
        EstadoVehiculo.DISPONIBLE,
        EstadoVehiculo.INACTIVO,
    ]
    assert _vehiculo(EstadoVehiculo.INACTIVO).transiciones_permitidas == [EstadoVehiculo.DISPONIBLE]


@pytest.mark.parametrize(
    ("desde", "hasta"),
    [
        (EstadoVehiculo.DISPONIBLE, EstadoVehiculo.MANTENIMIENTO),
        (EstadoVehiculo.DISPONIBLE, EstadoVehiculo.INACTIVO),
        (EstadoVehiculo.MANTENIMIENTO, EstadoVehiculo.DISPONIBLE),
        (EstadoVehiculo.INACTIVO, EstadoVehiculo.DISPONIBLE),
        (EstadoVehiculo.EN_RUTA, EstadoVehiculo.MANTENIMIENTO),
    ],
)
def test_cambios_de_estado_permitidos(desde, hasta):
    vehiculo = _vehiculo(desde)

    vehiculo.cambiar_estado(hasta)

    assert vehiculo.estado == hasta


@pytest.mark.parametrize(
    ("desde", "hasta"),
    [
        (EstadoVehiculo.DISPONIBLE, EstadoVehiculo.EN_RUTA),  # solo se llega asignando conductor
        (EstadoVehiculo.INACTIVO, EstadoVehiculo.MANTENIMIENTO),
        (EstadoVehiculo.INACTIVO, EstadoVehiculo.EN_RUTA),
        (EstadoVehiculo.MANTENIMIENTO, EstadoVehiculo.EN_RUTA),
    ],
)
def test_cambios_de_estado_no_permitidos(desde, hasta):
    vehiculo = _vehiculo(desde)

    with pytest.raises(TransicionEstadoInvalida) as error:
        vehiculo.cambiar_estado(hasta)

    assert vehiculo.estado == desde  # no cambio nada
    assert desde.value in error.value.mensaje and hasta.value in error.value.mensaje


def test_pasar_al_mismo_estado_no_hace_nada_ni_falla():
    vehiculo = _vehiculo(EstadoVehiculo.INACTIVO)

    vehiculo.cambiar_estado(EstadoVehiculo.INACTIVO)

    assert vehiculo.estado == EstadoVehiculo.INACTIVO


def test_salir_de_en_ruta_libera_el_conductor_del_vehiculo():
    vehiculo = _vehiculo()
    vehiculo.asignar_conductor(uuid4())
    assert vehiculo.conductor_id is not None

    vehiculo.cambiar_estado(EstadoVehiculo.MANTENIMIENTO)

    assert vehiculo.conductor_id is None


@pytest.mark.parametrize(
    "estado", [EstadoVehiculo.EN_RUTA, EstadoVehiculo.MANTENIMIENTO, EstadoVehiculo.INACTIVO]
)
def test_solo_un_vehiculo_disponible_admite_conductor(estado):
    vehiculo = _vehiculo(estado)

    with pytest.raises(VehiculoNoDisponible):
        vehiculo.asignar_conductor(uuid4())


def test_desasignar_desde_en_ruta_deja_el_vehiculo_disponible():
    vehiculo = _vehiculo()
    vehiculo.asignar_conductor(uuid4())

    vehiculo.desasignar_conductor()

    assert (vehiculo.estado, vehiculo.conductor_id) == (EstadoVehiculo.DISPONIBLE, None)


def test_desasignar_en_mantenimiento_quita_el_conductor_pero_no_cambia_el_estado():
    vehiculo = _vehiculo(EstadoVehiculo.MANTENIMIENTO)
    vehiculo.conductor_id = uuid4()  # dato heredado inconsistente

    vehiculo.desasignar_conductor()

    assert (vehiculo.estado, vehiculo.conductor_id) == (EstadoVehiculo.MANTENIMIENTO, None)


async def test_el_caso_de_uso_rechaza_una_transicion_invalida_sin_modificar_nada():
    repo, publicador = FakeVehiculoRepository(), FakeEventPublisher()
    vehiculo = await repo.crear(_vehiculo(EstadoVehiculo.INACTIVO))

    with pytest.raises(TransicionEstadoInvalida):
        await ActualizarVehiculo(repo, publicador).ejecutar(
            vehiculo.id, estado=EstadoVehiculo.EN_RUTA, capacidad_kg=5000
        )

    assert vehiculo.capacidad_kg == 1000  # la capacidad tampoco se toco
    assert publicador.eventos == []  # y no se publico ningun evento


async def test_asignar_conductor_sigue_dando_el_mismo_error_de_dominio_en_cada_estado():
    vehiculos, conductores, publicador = (
        FakeVehiculoRepository(),
        FakeConductorRepository(),
        FakeEventPublisher(),
    )
    conductor = await conductores.crear(Conductor(nombre="Ana", licencia="L1"))
    vehiculo = await vehiculos.crear(_vehiculo(EstadoVehiculo.MANTENIMIENTO))

    with pytest.raises(VehiculoNoDisponible):
        await AsignarConductorAVehiculo(vehiculos, conductores, publicador).ejecutar(
            vehiculo.id, conductor.id
        )
