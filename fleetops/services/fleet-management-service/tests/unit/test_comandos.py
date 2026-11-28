import pytest

from app.application.comandos.comandos import (
    Comando,
    ComandoAsignarConductor,
    ComandoDesasignarConductor,
    InvocadorOperaciones,
    ReceptorAsignaciones,
)
from app.application.mediador.mediador_flota import crear_mediador_flota
from app.application.use_cases.asignacion_use_cases import (
    AsignarConductorAVehiculo,
    DesasignarConductorDeVehiculo,
)
from app.application.use_cases.vehiculo_use_cases import ActualizarVehiculo
from app.domain.entities import (
    Conductor,
    EstadoConductor,
    EstadoVehiculo,
    TipoVehiculo,
    Vehiculo,
)
from app.domain.exceptions import (
    ConductorNoDisponible,
    OperacionNoReversible,
    SinOperacionesParaDeshacer,
    VehiculoNoEncontrado,
)
from tests.unit.fakes import (
    FakeConductorRepository,
    FakeEventPublisher,
    FakeVehiculoRepository,
)


class Entorno:
    def __init__(self):
        self.vehiculos = FakeVehiculoRepository()
        self.conductores = FakeConductorRepository()
        self.publicador = FakeEventPublisher()
        self.invocador = InvocadorOperaciones()
        self.receptor = ReceptorAsignaciones(
            self.vehiculos,
            AsignarConductorAVehiculo(self.vehiculos, self.conductores, self.publicador),
            DesasignarConductorDeVehiculo(self.vehiculos, self.conductores, self.publicador),
        )

    async def vehiculo(self, placa="ABC123") -> Vehiculo:
        return await self.vehiculos.crear(
            Vehiculo(placa=placa, tipo=TipoVehiculo.CAMION, capacidad_kg=1000)
        )

    async def conductor(self, licencia="L1") -> Conductor:
        return await self.conductores.crear(Conductor(nombre="Ana", licencia=licencia))


@pytest.fixture
def e():
    return Entorno()


def test_el_comando_abstracto_no_se_puede_instanciar():
    with pytest.raises(TypeError):
        Comando(None)  # type: ignore[abstract, arg-type]


async def test_ejecutar_un_comando_hace_el_trabajo_y_lo_registra(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()

    resultado = await e.invocador.ejecutar(
        ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor
    )

    assert resultado.conductor_id == conductor.id
    assert e.invocador.pendientes_de_deshacer == 1
    [registro] = e.invocador.historial()
    assert registro.tipo == "ASIGNAR_CONDUCTOR" and registro.deshecha is False
    assert str(conductor.id) in registro.descripcion


async def test_deshacer_una_asignacion_libera_al_conductor(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)

    registro, resultado = await e.invocador.deshacer_ultima(e.receptor)

    assert registro.deshecha is True
    assert (resultado.conductor_id, resultado.estado) == (None, EstadoVehiculo.DISPONIBLE)
    assert conductor.estado == EstadoConductor.DISPONIBLE
    assert e.invocador.pendientes_de_deshacer == 0
    assert e.invocador.historial()[0].deshecha is True  # sigue en el historial, marcada


async def test_deshacer_una_liberacion_vuelve_a_asignar_al_mismo_conductor(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.receptor.asignar(vehiculo.id, conductor.id)
    await e.invocador.ejecutar(ComandoDesasignarConductor(vehiculo.id), e.receptor)
    assert vehiculo.conductor_id is None

    _, resultado = await e.invocador.deshacer_ultima(e.receptor)

    assert resultado.conductor_id == conductor.id
    assert resultado.estado == EstadoVehiculo.EN_RUTA


async def test_deshacer_va_en_orden_inverso_como_una_pila(e):
    v1, v2 = await e.vehiculo("AAA111"), await e.vehiculo("BBB222")
    c1, c2 = await e.conductor("L1"), await e.conductor("L2")
    await e.invocador.ejecutar(ComandoAsignarConductor(v1.id, c1.id), e.receptor)
    await e.invocador.ejecutar(ComandoAsignarConductor(v2.id, c2.id), e.receptor)

    await e.invocador.deshacer_ultima(e.receptor)  # deshace la de v2
    assert (v1.conductor_id, v2.conductor_id) == (c1.id, None)
    await e.invocador.deshacer_ultima(e.receptor)  # luego la de v1
    assert (v1.conductor_id, v2.conductor_id) == (None, None)


async def test_sin_operaciones_no_hay_nada_que_deshacer(e):
    with pytest.raises(SinOperacionesParaDeshacer):
        await e.invocador.deshacer_ultima(e.receptor)


async def test_repetir_una_asignacion_existente_no_se_registra(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)

    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)

    assert len(e.invocador.historial()) == 1


async def test_liberar_un_vehiculo_sin_conductor_no_se_registra(e):
    vehiculo = await e.vehiculo()

    await e.invocador.ejecutar(ComandoDesasignarConductor(vehiculo.id), e.receptor)

    assert e.invocador.historial() == []


async def test_un_comando_que_falla_no_se_registra(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)
    otro = await e.vehiculo("OTRO99")

    with pytest.raises(ConductorNoDisponible):  # el conductor ya esta ocupado
        await e.invocador.ejecutar(ComandoAsignarConductor(otro.id, conductor.id), e.receptor)

    assert len(e.invocador.historial()) == 1


async def test_no_se_puede_deshacer_si_el_vehiculo_ya_cambio_de_conductor(e):
    vehiculo, ana, beto = await e.vehiculo(), await e.conductor("L1"), await e.conductor("L2")
    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, ana.id), e.receptor)
    await e.receptor.desasignar(vehiculo.id)  # fuera del invocador
    await e.receptor.asignar(vehiculo.id, beto.id)

    with pytest.raises(OperacionNoReversible):
        await e.invocador.deshacer_ultima(e.receptor)

    # ya no se puede deshacer nunca: se descarta de la pila y queda marcada en el historial
    assert e.invocador.pendientes_de_deshacer == 0
    assert e.invocador.historial()[0].reversible is False


async def test_no_se_puede_deshacer_una_liberacion_si_el_conductor_ya_no_esta_disponible(e):
    vehiculo, otro = await e.vehiculo("AAA111"), await e.vehiculo("BBB222")
    conductor = await e.conductor()
    await e.receptor.asignar(vehiculo.id, conductor.id)
    await e.invocador.ejecutar(ComandoDesasignarConductor(vehiculo.id), e.receptor)
    await e.receptor.asignar(otro.id, conductor.id)  # el conductor fue a otro vehiculo

    with pytest.raises(ConductorNoDisponible):
        await e.invocador.deshacer_ultima(e.receptor)

    assert e.invocador.pendientes_de_deshacer == 1


async def test_cooperacion_con_el_mediator_y_el_state_deshacer_tras_un_mantenimiento(e):
    """El mediador ya libero al conductor cuando el vehiculo paso a mantenimiento: deshacer
    la asignacion original ya no tiene sentido y se rechaza en vez de dejar datos raros."""
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)
    _, gestor_v, _ = crear_mediador_flota(e.vehiculos, e.conductores, e.publicador)
    await ActualizarVehiculo(e.vehiculos, e.publicador, gestor_v).ejecutar(
        vehiculo.id, estado=EstadoVehiculo.MANTENIMIENTO
    )

    with pytest.raises(OperacionNoReversible):
        await e.invocador.deshacer_ultima(e.receptor)

    assert vehiculo.estado == EstadoVehiculo.MANTENIMIENTO  # no se toco


async def test_el_historial_es_acotado(e):
    invocador = InvocadorOperaciones(capacidad=3)
    conductor = await e.conductor()
    vehiculo = await e.vehiculo()
    for _ in range(5):
        await invocador.ejecutar(ComandoAsignarConductor(vehiculo.id, conductor.id), e.receptor)
        await invocador.ejecutar(ComandoDesasignarConductor(vehiculo.id), e.receptor)

    assert len(invocador.historial()) == 3
    assert invocador.pendientes_de_deshacer == 3


async def test_el_receptor_valida_que_el_vehiculo_exista(e):
    from uuid import uuid4

    with pytest.raises(VehiculoNoEncontrado):
        await e.receptor.conductor_actual(uuid4())


async def test_una_operacion_irreversible_no_bloquea_las_anteriores(e):
    v1, v2 = await e.vehiculo("AAA111"), await e.vehiculo("BBB222")
    c1, c2, c3 = await e.conductor("L1"), await e.conductor("L2"), await e.conductor("L3")
    await e.invocador.ejecutar(ComandoAsignarConductor(v1.id, c1.id), e.receptor)
    await e.invocador.ejecutar(ComandoAsignarConductor(v2.id, c2.id), e.receptor)
    await e.receptor.desasignar(v2.id)  # fuera del invocador: la ultima ya no es reversible
    await e.receptor.asignar(v2.id, c3.id)

    with pytest.raises(OperacionNoReversible):
        await e.invocador.deshacer_ultima(e.receptor)
    registro, resultado = await e.invocador.deshacer_ultima(e.receptor)  # la anterior si se puede

    assert registro.vehiculo_id == v1.id and registro.deshecha is True
    assert resultado.conductor_id is None
    assert [r.reversible for r in e.invocador.historial()] == [False, True]


async def test_si_el_vehiculo_fue_eliminado_la_operacion_se_descarta_y_no_bloquea(e):
    v1, v2 = await e.vehiculo("AAA111"), await e.vehiculo("BBB222")
    c1, c2 = await e.conductor("L1"), await e.conductor("L2")
    await e.invocador.ejecutar(ComandoAsignarConductor(v1.id, c1.id), e.receptor)
    await e.invocador.ejecutar(ComandoAsignarConductor(v2.id, c2.id), e.receptor)
    await e.vehiculos.eliminar(v2.id)

    with pytest.raises(OperacionNoReversible) as error:
        await e.invocador.deshacer_ultima(e.receptor)
    registro, _ = await e.invocador.deshacer_ultima(e.receptor)

    assert "ya no existen" in error.value.mensaje
    assert registro.vehiculo_id == v1.id


async def test_si_el_conductor_fue_eliminado_no_se_puede_deshacer_la_liberacion(e):
    vehiculo, conductor = await e.vehiculo(), await e.conductor()
    await e.receptor.asignar(vehiculo.id, conductor.id)
    await e.invocador.ejecutar(ComandoDesasignarConductor(vehiculo.id), e.receptor)
    await e.conductores.eliminar(conductor.id)

    with pytest.raises(OperacionNoReversible):
        await e.invocador.deshacer_ultima(e.receptor)

    assert e.invocador.pendientes_de_deshacer == 0
