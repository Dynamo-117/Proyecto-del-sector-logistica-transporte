import pytest

from app.application.mediador.mediador_flota import (
    ColegaFlota,
    GestorConductores,
    GestorVehiculos,
    MediadorFlota,
    MediadorOperacionesFlota,
    crear_mediador_flota,
)
from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.use_cases.asignacion_use_cases import AsignarConductorAVehiculo
from app.application.use_cases.conductor_use_cases import ActualizarConductor, EliminarConductor
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo, EliminarVehiculo
from app.domain.entities import (
    Conductor,
    EstadoConductor,
    EstadoVehiculo,
    TipoVehiculo,
    Vehiculo,
)
from tests.unit.fakes import (
    FakeConductorRepository,
    FakeEventPublisher,
    FakeVehiculoRepository,
)


@pytest.fixture
def entorno():
    vehiculos, conductores, publicador = (
        FakeVehiculoRepository(),
        FakeConductorRepository(),
        FakeEventPublisher(),
    )
    mediador, gestor_v, gestor_c = crear_mediador_flota(vehiculos, conductores, publicador)
    return vehiculos, conductores, publicador, mediador, gestor_v, gestor_c


async def _en_ruta(vehiculos, conductores, publicador):
    """Un vehiculo EN_RUTA con su conductor ASIGNADO (via el caso de uso real)."""
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
    )
    conductor = await conductores.crear(Conductor(nombre="Ana", licencia="L1"))
    await AsignarConductorAVehiculo(vehiculos, conductores, publicador).ejecutar(
        vehiculo.id, conductor.id
    )
    publicador.eventos.clear()
    return vehiculo, conductor


def test_el_mediador_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        MediadorFlota()  # type: ignore[abstract]


def test_los_colegas_se_conectan_al_mediador_y_no_entre_si(entorno):
    _, _, _, mediador, gestor_v, gestor_c = entorno

    assert isinstance(mediador, MediadorOperacionesFlota)
    assert gestor_v._mediador is mediador and gestor_c._mediador is mediador
    # ninguno guarda una referencia al otro
    assert not any(isinstance(v, ColegaFlota) for v in vars(gestor_v).values())
    assert not any(isinstance(v, ColegaFlota) for v in vars(gestor_c).values())


async def test_un_colega_sin_mediador_no_falla():
    gestor = GestorConductores(FakeConductorRepository())

    await gestor.cambio_estado(Conductor(nombre="Ana", licencia="L1"))  # no hay a quien avisar


async def test_vehiculo_que_sale_de_ruta_libera_a_su_conductor(entorno):
    vehiculos, conductores, publicador, *_, gestor_v, _ = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)
    actualizar = ActualizarVehiculo(vehiculos, publicador, gestor_v)

    await actualizar.ejecutar(vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO)

    assert vehiculo.estado == EstadoVehiculo.MANTENIMIENTO
    assert vehiculo.conductor_id is None
    assert conductor.estado == EstadoConductor.DISPONIBLE  # <- lo hizo el mediador


async def test_el_evento_de_desasignacion_va_antes_que_el_de_actualizacion(entorno):
    """Los otros servicios leen 'conductor_desasignado' como "vehiculo DISPONIBLE"; si llegara
    despues de 'actualizado', pisaria el estado MANTENIMIENTO real."""
    vehiculos, conductores, publicador, *_, gestor_v, _ = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)

    await ActualizarVehiculo(vehiculos, publicador, gestor_v).ejecutar(
        vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO
    )

    assert [clave for clave, _ in publicador.eventos] == [
        "vehiculo.conductor_desasignado",
        "vehiculo.actualizado",
    ]
    assert publicador.eventos[0][1] == {
        "vehiculo_id": str(vehiculo.id),
        "conductor_id": str(conductor.id),
    }
    assert publicador.eventos[1][1]["estado"] == "MANTENIMIENTO"


async def test_vehiculo_que_no_estaba_en_ruta_no_dispara_al_mediador(entorno):
    vehiculos, _, publicador, *_, gestor_v, _ = entorno
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="XYZ987", tipo=TipoVehiculo.VAN, capacidad_kg=500)
    )

    await ActualizarVehiculo(vehiculos, publicador, gestor_v).ejecutar(
        vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO
    )

    assert [clave for clave, _ in publicador.eventos] == ["vehiculo.actualizado"]


@pytest.mark.parametrize("nuevo", [EstadoConductor.INACTIVO, EstadoConductor.DISPONIBLE])
async def test_conductor_que_deja_de_estar_asignado_libera_su_vehiculo(entorno, nuevo):
    vehiculos, conductores, publicador, *_, gestor_c = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)

    await ActualizarConductor(conductores, gestor_c).ejecutar(conductor.id, estado=nuevo)

    assert vehiculo.conductor_id is None
    assert vehiculo.estado == EstadoVehiculo.DISPONIBLE  # <- lo hizo el mediador
    assert conductor.estado == nuevo  # el conductor conserva el estado que se le pidio
    assert [clave for clave, _ in publicador.eventos] == ["vehiculo.conductor_desasignado"]


async def test_conductor_que_sigue_asignado_no_toca_el_vehiculo(entorno):
    vehiculos, conductores, publicador, *_, gestor_c = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)

    await ActualizarConductor(conductores, gestor_c).ejecutar(conductor.id, nombre="Ana Maria")

    assert vehiculo.conductor_id == conductor.id
    assert vehiculo.estado == EstadoVehiculo.EN_RUTA
    assert publicador.eventos == []


async def test_conductor_sin_vehiculo_que_pasa_a_inactivo_no_publica_nada(entorno):
    _, conductores, publicador, *_, gestor_c = entorno
    conductor = await conductores.crear(Conductor(nombre="Beto", licencia="L2"))

    await ActualizarConductor(conductores, gestor_c).ejecutar(
        conductor.id, estado=EstadoConductor.INACTIVO
    )

    assert publicador.eventos == []


async def test_sin_gestores_los_casos_de_uso_se_comportan_como_antes(entorno):
    vehiculos, conductores, publicador, *_ = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)

    await ActualizarConductor(conductores).ejecutar(conductor.id, estado=EstadoConductor.INACTIVO)

    assert vehiculo.conductor_id == conductor.id  # sin mediador nadie lo libero


async def test_los_gestores_hacen_su_trabajo_sin_mediador():
    vehiculos, conductores = FakeVehiculoRepository(), FakeConductorRepository()
    conductor = await conductores.crear(Conductor(nombre="Ana", licencia="L1"))
    conductor.marcar_asignado()
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="ABC123", tipo=TipoVehiculo.CAMION, capacidad_kg=1)
    )
    vehiculo.asignar_conductor(conductor.id)

    assert (await GestorVehiculos(vehiculos).liberar_asignado_a(conductor.id)).id == vehiculo.id
    assert (await GestorConductores(conductores).liberar(conductor.id)).estado == (
        EstadoConductor.DISPONIBLE
    )
    assert await GestorVehiculos(vehiculos).liberar_asignado_a(conductor.id) is None


async def test_eliminar_un_vehiculo_con_conductor_libera_al_conductor_y_marca_el_vehiculo_inactivo(
    entorno,
):
    vehiculos, conductores, publicador, *_, gestor_v, _ = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)
    historial = HistorialFichaTecnica()

    await EliminarVehiculo(vehiculos, publicador, gestor_v, historial).ejecutar(vehiculo.id)

    assert await vehiculos.obtener_por_id(vehiculo.id) is None
    assert conductor.estado == EstadoConductor.DISPONIBLE  # antes quedaba ASIGNADO para siempre
    # los otros servicios dejan de ofrecer el vehiculo (el estado final es INACTIVO)
    assert [clave for clave, _ in publicador.eventos] == [
        "vehiculo.conductor_desasignado",
        "vehiculo.actualizado",
    ]
    assert publicador.eventos[-1][1]["estado"] == "INACTIVO"


async def test_eliminar_un_vehiculo_sin_conductor_solo_lo_marca_inactivo(entorno):
    vehiculos, _, publicador, *_, gestor_v, _ = entorno
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="ZZZ999", tipo=TipoVehiculo.MOTO, capacidad_kg=80)
    )

    await EliminarVehiculo(vehiculos, publicador, gestor_v).ejecutar(vehiculo.id)

    assert [clave for clave, _ in publicador.eventos] == ["vehiculo.actualizado"]


async def test_eliminar_un_vehiculo_olvida_su_historial_de_ficha(entorno):
    vehiculos, _, publicador, *_ = entorno
    historial = HistorialFichaTecnica()
    vehiculo = await vehiculos.crear(
        Vehiculo(placa="HIS001", tipo=TipoVehiculo.VAN, capacidad_kg=500)
    )
    historial.guardar(vehiculo.crear_memento("x"))

    await EliminarVehiculo(vehiculos, publicador, historial=historial).ejecutar(vehiculo.id)

    assert historial.listar(vehiculo.id) == []


async def test_eliminar_un_conductor_con_vehiculo_libera_el_vehiculo(entorno):
    vehiculos, conductores, publicador, *_, gestor_c = entorno
    vehiculo, conductor = await _en_ruta(vehiculos, conductores, publicador)

    await EliminarConductor(conductores, gestor_c).ejecutar(conductor.id)

    assert await conductores.obtener_por_id(conductor.id) is None
    assert (vehiculo.estado, vehiculo.conductor_id) == (EstadoVehiculo.DISPONIBLE, None)
    assert [clave for clave, _ in publicador.eventos] == ["vehiculo.conductor_desasignado"]


async def test_eliminar_un_conductor_sin_vehiculo_no_publica_nada(entorno):
    _, conductores, publicador, *_, gestor_c = entorno
    conductor = await conductores.crear(Conductor(nombre="Beto", licencia="L9"))

    await EliminarConductor(conductores, gestor_c).ejecutar(conductor.id)

    assert publicador.eventos == []
