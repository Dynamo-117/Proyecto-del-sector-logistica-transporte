from uuid import uuid4

import pytest

from app.application.use_cases.regla_use_cases import EvaluarReglaPersonalizada
from app.domain.entities import (
    EstadoMantenimiento,
    LecturaOdometro,
    TipoAlerta,
    VehiculoConocido,
    evaluar_tipos_a_alertar,
)
from app.domain.exceptions import ExpresionInvalida, SinLecturas, VehiculoDesconocido
from app.domain.reglas_mantenimiento import (
    ContextoEvaluacion,
    ReglaMantenimiento,
    ReglaPorExpresion,
    ReglaPorUmbral,
)
from tests.unit.fakes import (
    FakeEstadoMantenimientoRepository,
    FakeLecturaOdometroRepository,
    FakeVehiculoConocidoRepository,
)


def test_el_metodo_plantilla_ejecuta_los_pasos_en_orden():
    pasos: list[str] = []

    class ReglaEspia(ReglaMantenimiento):
        nombre = "espia"

        def _variables(self, contexto):
            pasos.append("variables")
            return super()._variables(contexto)

        def _cumple(self, variables):
            pasos.append("cumple")
            return True

        def _motivo(self, variables, cumple):
            pasos.append("motivo")
            return "ok"

    ReglaEspia().evaluar(ContextoEvaluacion(100, 10))

    assert pasos == ["variables", "cumple", "motivo"]


def test_una_subclase_solo_con_el_paso_obligatorio_usa_el_motivo_por_defecto():
    class ReglaSiempre(ReglaMantenimiento):
        nombre = "siempre"

        def _cumple(self, variables):
            return True

    resultado = ReglaSiempre().evaluar(ContextoEvaluacion(1, 1))

    assert resultado.cumple is True
    assert resultado.motivo == "La regla se cumple"


def test_no_se_puede_instanciar_la_clase_abstracta():
    with pytest.raises(TypeError):
        ReglaMantenimiento()  # type: ignore[abstract]


def test_las_variables_se_calculan_igual_para_todas_las_reglas():
    contexto = ContextoEvaluacion(
        kilometraje_km=15_000, horas_motor=420, km_base=5_000, horas_base=100
    )

    por_umbral = ReglaPorUmbral(TipoAlerta.CAMBIO_ACEITE).evaluar(contexto).variables
    por_expresion = ReglaPorExpresion("km > 0").evaluar(contexto).variables

    assert por_umbral == por_expresion
    assert por_umbral == {
        "km": 15_000,
        "horas": 420,
        "km_desde_servicio": 10_000,
        "horas_desde_servicio": 320,
    }


def test_regla_por_umbral_cumple_por_kilometros_o_por_horas():
    regla = ReglaPorUmbral(TipoAlerta.CAMBIO_ACEITE)  # 10 000 km o 300 h

    assert regla.evaluar(ContextoEvaluacion(10_000, 0)).cumple
    assert regla.evaluar(ContextoEvaluacion(0, 300)).cumple
    assert not regla.evaluar(ContextoEvaluacion(9_999, 299)).cumple


def test_regla_por_umbral_explica_cuanto_falta():
    resultado = ReglaPorUmbral(TipoAlerta.CAMBIO_ACEITE).evaluar(ContextoEvaluacion(7_500, 100))

    assert "faltan 2500 km" in resultado.motivo
    assert "200 h" in resultado.motivo


def test_regla_por_expresion_decide_interpretando_el_arbol():
    regla = ReglaPorExpresion("km_desde_servicio >= 8000 Y horas_desde_servicio > 100")

    assert regla.evaluar(ContextoEvaluacion(9_000, 150)).cumple
    assert not regla.evaluar(ContextoEvaluacion(9_000, 50)).cumple
    assert "km_desde_servicio >= 8000" in regla.evaluar(ContextoEvaluacion(9_000, 150)).motivo


def test_regla_por_expresion_mal_escrita_falla_al_crearse():
    with pytest.raises(ExpresionInvalida):
        ReglaPorExpresion("km >>> 3")


def test_evaluar_tipos_a_alertar_sigue_dando_lo_mismo_que_antes_de_la_refactorizacion():
    vehiculo = uuid4()
    estados = {
        TipoAlerta.CAMBIO_ACEITE: EstadoMantenimiento(vehiculo, TipoAlerta.CAMBIO_ACEITE, 20_000, 0)
    }

    # aceite: 25 000 - 20 000 = 5 000 km (no alcanza); revision: 25 000 km >= 20 000 (alerta)
    assert evaluar_tipos_a_alertar(25_000, 100, estados) == [TipoAlerta.REVISION_GENERAL]
    assert evaluar_tipos_a_alertar(500, 10, {}) == []
    assert evaluar_tipos_a_alertar(25_000, 700, {}) == list(TipoAlerta)


@pytest.fixture
def repos():
    return (
        FakeVehiculoConocidoRepository(),
        FakeLecturaOdometroRepository(),
        FakeEstadoMantenimientoRepository(),
    )


async def _vehiculo_con_lectura(repos, km: float, horas: float):
    vehiculos, lecturas, _ = repos
    vehiculo = await vehiculos.registrar_o_actualizar(VehiculoConocido(id=uuid4(), placa="AAA111"))
    await lecturas.guardar(
        LecturaOdometro(vehiculo_id=vehiculo.id, kilometraje_km=km, horas_motor=horas)
    )
    return vehiculo


async def test_caso_de_uso_compara_la_regla_personalizada_con_la_estandar(repos):
    vehiculo = await _vehiculo_con_lectura(repos, 8_500, 120)

    evaluacion = await EvaluarReglaPersonalizada(*repos).ejecutar(
        vehiculo.id, "km_desde_servicio >= 8000"
    )

    assert evaluacion.resultado.cumple is True  # la personalizada se anticipa...
    assert evaluacion.regla_estandar.cumple is False  # ...a la estandar (10 000 km)
    assert evaluacion.expresion == "km_desde_servicio >= 8000"
    assert evaluacion.arbol["nodo"] == ">="


async def test_caso_de_uso_usa_la_marca_del_ultimo_servicio_del_tipo_elegido(repos):
    _, _, estados = repos
    vehiculo = await _vehiculo_con_lectura(repos, 12_000, 100)
    await estados.actualizar_base(vehiculo.id, TipoAlerta.CAMBIO_ACEITE, 11_000, 90)

    evaluacion = await EvaluarReglaPersonalizada(*repos).ejecutar(
        vehiculo.id,
        "km_desde_servicio == 1000 Y horas_desde_servicio == 10",
        TipoAlerta.CAMBIO_ACEITE,
    )

    assert evaluacion.resultado.cumple is True


async def test_caso_de_uso_vehiculo_desconocido(repos):
    with pytest.raises(VehiculoDesconocido):
        await EvaluarReglaPersonalizada(*repos).ejecutar(uuid4(), "km > 1")


async def test_caso_de_uso_vehiculo_sin_lecturas(repos):
    vehiculos, _, _ = repos
    vehiculo = await vehiculos.registrar_o_actualizar(VehiculoConocido(id=uuid4(), placa="BBB222"))

    with pytest.raises(SinLecturas):
        await EvaluarReglaPersonalizada(*repos).ejecutar(vehiculo.id, "km > 1")


async def test_caso_de_uso_regla_invalida_se_rechaza_antes_de_consultar(repos):
    with pytest.raises(ExpresionInvalida):
        await EvaluarReglaPersonalizada(*repos).ejecutar(uuid4(), "esto no es una regla")
