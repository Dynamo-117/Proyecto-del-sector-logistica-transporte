import pytest

from app.domain.exceptions import ExpresionInvalida
from app.domain.interprete import AnalizadorExpresiones, Comparacion, Numero, Variable, Y

VARIABLES = ("km", "horas", "km_desde_servicio", "horas_desde_servicio")
CONTEXTO = {
    "km": 9_000.0,
    "horas": 250.0,
    "km_desde_servicio": 8_000.0,
    "horas_desde_servicio": 180.0,
}


def evaluar(texto: str, contexto=CONTEXTO) -> bool:
    return bool(AnalizadorExpresiones(VARIABLES).analizar(texto).interpretar(contexto))


def test_expresiones_terminales_se_interpretan_solas():
    assert Numero(5).interpretar({}) == 5
    assert Variable("km").interpretar({"km": 12}) == 12


def test_comparacion_simple():
    assert evaluar("km_desde_servicio >= 8000") is True
    assert evaluar("km_desde_servicio > 8000") is False
    assert evaluar("horas < 300") is True
    assert evaluar("km == 9000") is True
    assert evaluar("km != 9000") is False
    assert evaluar("km = 9000") is True  # '=' equivale a '=='


def test_conectores_y_o_no():
    assert evaluar("km_desde_servicio >= 8000 Y horas_desde_servicio > 150") is True
    assert evaluar("km_desde_servicio >= 8000 Y horas_desde_servicio > 500") is False
    assert evaluar("km_desde_servicio > 9999 O horas > 200") is True
    assert evaluar("NO km > 9999") is True
    assert evaluar("NO (km > 100)") is False


def test_los_conectores_tambien_se_escriben_en_ingles_y_con_simbolos():
    assert evaluar("km > 100 AND horas > 100") is True
    assert evaluar("km > 99999 OR horas > 100") is True
    assert evaluar("NOT km > 99999") is True
    assert evaluar("km > 100 && horas > 100") is True
    assert evaluar("km > 99999 || horas > 100") is True
    assert evaluar("!(km > 99999)") is True


def test_precedencia_y_antes_que_o():
    # a O b Y c  =  a O (b Y c)
    assert evaluar("km > 0 O km > 99999 Y horas > 99999") is True
    assert evaluar("(km > 0 O km > 99999) Y horas > 99999") is False


def test_aritmetica_y_parentesis():
    assert evaluar("km_desde_servicio >= 0.8 * 10000") is True  # 8000 >= 8000
    assert evaluar("km - km_desde_servicio == 1000") is True
    assert evaluar("(km + 1000) / 2 == 5000") is True
    assert evaluar("km > -5") is True


def test_numeros_con_separadores_y_coma_decimal():
    assert evaluar("km >= 9_000") is True
    assert evaluar("horas > 249,5") is True


def test_las_variables_no_distinguen_mayusculas():
    assert evaluar("KM >= 9000 y HORAS > 200") is True


def test_el_arbol_se_imprime_normalizado():
    expresion = AnalizadorExpresiones(VARIABLES).analizar("km>=1000   y(horas>5 o km<3)")
    assert str(expresion) == "km >= 1000 Y (horas > 5 O km < 3)"


def test_el_texto_normalizado_vuelve_a_dar_el_mismo_resultado():
    original = "km > 100 Y (horas > 99999 O NO km_desde_servicio < 10)"
    normalizado = str(AnalizadorExpresiones(VARIABLES).analizar(original))
    assert evaluar(normalizado) == evaluar(original)


def test_el_arbol_tiene_la_estructura_del_texto():
    arbol = AnalizadorExpresiones(VARIABLES).analizar("km > 1 Y horas > 2")
    assert isinstance(arbol, Y)
    izquierda, derecha = arbol.hijos()
    assert isinstance(izquierda, Comparacion) and isinstance(derecha, Comparacion)


def test_describir_da_el_resultado_de_cada_nodo():
    arbol = AnalizadorExpresiones(VARIABLES).analizar("km >= 9000 Y horas > 300")
    descripcion = arbol.describir(CONTEXTO)

    assert descripcion["nodo"] == "Y"
    assert descripcion["resultado"] is False
    assert [h["resultado"] for h in descripcion["hijos"]] == [True, False]
    assert descripcion["hijos"][0]["hijos"][0]["nodo"] == "km"
    assert descripcion["hijos"][0]["hijos"][0]["resultado"] == 9_000


@pytest.mark.parametrize(
    ("texto", "fragmento"),
    [
        ("", "vacia"),
        ("km >=", "falta un valor"),
        ("km >= 8000 Y", "falta un valor"),
        ("velocidad > 10", "Variable desconocida 'velocidad'"),
        ("km >= 8000 horas > 3", "Sobra"),
        ("(km > 3", "Falta cerrar el parentesis"),
        ("km > 3)", "Sobra ')'"),
        ("km @ 3", "Caracter no valido '@'"),
        ("km + 3", "debe ser una condicion"),
        ("km Y horas", "se esperaba una condicion"),
        ("(km > 3) > 2", "se esperaba un numero"),
        ("NO km", "se esperaba una condicion"),
        ("km > Y", "Se esperaba un valor"),
    ],
)
def test_las_reglas_mal_escritas_dan_un_error_claro(texto, fragmento):
    with pytest.raises(ExpresionInvalida) as error:
        AnalizadorExpresiones(VARIABLES).analizar(texto)
    assert fragmento in error.value.mensaje


def test_el_error_de_variable_desconocida_lista_las_disponibles():
    with pytest.raises(ExpresionInvalida) as error:
        AnalizadorExpresiones(VARIABLES).analizar("combustible > 3")
    assert "km_desde_servicio" in error.value.mensaje


def test_division_entre_cero_es_un_error_de_dominio():
    arbol = AnalizadorExpresiones(VARIABLES).analizar("km / (horas - 250) > 1")
    with pytest.raises(ExpresionInvalida):
        arbol.interpretar(CONTEXTO)


def test_una_regla_demasiado_anidada_se_rechaza_sin_romper_el_servicio():
    texto = "(" * 60 + "km > 1" + ")" * 60
    with pytest.raises(ExpresionInvalida) as error:
        AnalizadorExpresiones(VARIABLES).analizar(texto)
    assert "anidada" in error.value.mensaje
