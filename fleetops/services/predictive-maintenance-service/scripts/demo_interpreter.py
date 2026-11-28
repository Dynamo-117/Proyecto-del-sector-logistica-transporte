"""Demostracion del patron INTERPRETER en predictive-maintenance-service.

El taller puede escribir sus propias reglas de mantenimiento en un pequeno
lenguaje, sin tocar el codigo del sistema:

    km_desde_servicio >= 8000 Y horas_desde_servicio > 200

El script muestra como el texto de una regla se convierte en un arbol de
expresiones (terminales: numeros y variables; no terminales: comparaciones y
conectores), como se interpreta nodo por nodo contra los datos de un vehiculo
y como se rechazan las reglas mal escritas.
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/predictive-maintenance-service, con el entorno virtual activo):
    python -m scripts.demo_interpreter
"""

from typing import Any

from app.domain.exceptions import ExpresionInvalida
from app.domain.interprete import AnalizadorExpresiones
from app.domain.reglas_mantenimiento import VARIABLES_REGLA

VEHICULO = {
    "km": 38_500.0,
    "horas": 910.0,
    "km_desde_servicio": 8_500.0,
    "horas_desde_servicio": 215.0,
}


def imprimir_arbol(nodo: dict[str, Any], nivel: int = 0) -> None:
    resultado = nodo["resultado"]
    valor = ("SI" if resultado else "NO") if isinstance(resultado, bool) else f"{resultado:g}"
    print(f"   {'   ' * nivel}{nodo['nodo']:<{34 - 3 * nivel}} = {valor}")
    for hijo in nodo["hijos"]:
        imprimir_arbol(hijo, nivel + 1)


def main() -> None:
    analizador = AnalizadorExpresiones(VARIABLES_REGLA)
    print("PATRON INTERPRETER -- predictive-maintenance-service\n")
    print("Datos del vehiculo:", ", ".join(f"{k}={v:g}" for k, v in VEHICULO.items()), "\n")

    regla = "km_desde_servicio >= 8000 y (horas_desde_servicio > 300 o km > 30000)"
    print(f"1) Regla escrita por el taller:\n   {regla}\n")
    arbol = analizador.analizar(regla)
    print(f"   Texto normalizado: {arbol}\n")
    print("2) Arbol de expresiones interpretado nodo por nodo (resultado de cada uno):\n")
    imprimir_arbol(arbol.describir(VEHICULO))

    print("\n3) Varias reglas contra el mismo vehiculo:\n")
    for texto in (
        "km_desde_servicio >= 10000",
        "km_desde_servicio >= 0.8 * 10000",
        "NO (horas_desde_servicio < 100)",
        "horas > 1000 O km > 50000",
    ):
        cumple = analizador.analizar(texto).interpretar(VEHICULO)
        print(f"   {texto:<42} -> {'SE CUMPLE' if cumple else 'no se cumple'}")

    print("\n4) Reglas mal escritas: el error dice que paso y donde\n")
    for texto in ("km_desde_servicio >=", "velocidad > 100", "km > 3)", "km + 3", "km @ 3"):
        try:
            analizador.analizar(texto)
        except ExpresionInvalida as error:
            print(f"   {texto:<22} -> {error.mensaje}")

    print(
        "\nRESULTADO: el lenguaje de reglas se interpreta con un arbol de expresiones; agregar un"
    )
    print("operador nuevo es agregar una clase, sin tocar las demas.")


if __name__ == "__main__":
    main()
