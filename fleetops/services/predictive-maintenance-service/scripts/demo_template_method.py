"""Demostracion del patron TEMPLATE METHOD en predictive-maintenance-service.

Toda regla de mantenimiento se evalua con el mismo esqueleto
(ReglaMantenimiento.evaluar):

    1. calcular las variables del vehiculo    (fijo, igual para todas)
    2. decidir si la regla se cumple          (cada subclase lo hace a su manera)
    3. explicar el resultado                  (gancho opcional con valor por defecto)

El script evalua el mismo vehiculo con la regla estandar (por umbrales fijos),
con una regla personalizada (Interpreter) y con una regla nueva definida aqui en
tres lineas, para ver que las tres comparten el esqueleto y solo cambian su paso.
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/predictive-maintenance-service, con el entorno virtual activo):
    python -m scripts.demo_template_method
"""

from app.domain.entities import TipoAlerta
from app.domain.reglas_mantenimiento import (
    ContextoEvaluacion,
    ReglaMantenimiento,
    ReglaPorExpresion,
    ReglaPorUmbral,
)


class ReglaCadaCienHoras(ReglaMantenimiento):
    """Una regla nueva: solo implementa el paso obligatorio (_cumple)."""

    nombre = "Cada 100 horas de motor"

    def _cumple(self, variables: dict[str, float]) -> bool:
        return variables["horas_desde_servicio"] >= 100


def mostrar(regla: ReglaMantenimiento, contexto: ContextoEvaluacion) -> None:
    resultado = regla.evaluar(contexto)
    marca = "CUMPLE   " if resultado.cumple else "no cumple"
    print(f"   {regla.nombre:<38} {marca}  {resultado.motivo}")


def main() -> None:
    contexto = ContextoEvaluacion(
        kilometraje_km=38_500, horas_motor=910, km_base=30_000, horas_base=695
    )
    print("PATRON TEMPLATE METHOD -- predictive-maintenance-service\n")
    print("Vehiculo: 38 500 km y 910 h; ultimo servicio a los 30 000 km y 695 h")
    print("(desgaste desde el servicio: 8 500 km y 215 h)\n")

    print("1) Tres reglas, el mismo esqueleto evaluar():\n")
    mostrar(ReglaPorUmbral(TipoAlerta.CAMBIO_ACEITE), contexto)
    mostrar(ReglaPorUmbral(TipoAlerta.REVISION_GENERAL), contexto)
    mostrar(ReglaPorExpresion("km_desde_servicio >= 8000 Y horas_desde_servicio > 200"), contexto)
    mostrar(ReglaCadaCienHoras(), contexto)

    print("\n2) Los pasos se ejecutan siempre en el mismo orden (lo garantiza el esqueleto):\n")
    pasos: list[str] = []

    class ReglaConTraza(ReglaCadaCienHoras):
        def _variables(self, contexto: ContextoEvaluacion) -> dict[str, float]:
            pasos.append("1. calcular variables  (fijo)")
            return super()._variables(contexto)

        def _cumple(self, variables: dict[str, float]) -> bool:
            pasos.append("2. decidir si cumple   (subclase)")
            return super()._cumple(variables)

        def _motivo(self, variables: dict[str, float], cumple: bool) -> str:
            pasos.append("3. explicar resultado  (gancho)")
            return super()._motivo(variables, cumple)

    ReglaConTraza().evaluar(contexto)
    for paso in pasos:
        print(f"   {paso}")

    print("\n3) La clase abstracta no se puede usar sola:")
    try:
        ReglaMantenimiento()  # type: ignore[abstract]
    except TypeError as error:
        print(f"   TypeError: {error}")

    print(
        "\nRESULTADO: el orden de los pasos esta fijo en un lugar; cada regla escribe solo lo suyo."
    )


if __name__ == "__main__":
    main()
