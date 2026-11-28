from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.domain.entities import UMBRALES_MANTENIMIENTO, TipoAlerta
from app.domain.interprete import AnalizadorExpresiones, Expresion

VARIABLES_REGLA = ("km", "horas", "km_desde_servicio", "horas_desde_servicio")


@dataclass(frozen=True)
class ContextoEvaluacion:
    """Los datos de un vehiculo contra los que se evalua una regla: su ultima
    lectura de odometro y la marca (km/horas) del ultimo mantenimiento."""

    kilometraje_km: float
    horas_motor: float
    km_base: float = 0.0
    horas_base: float = 0.0


@dataclass(frozen=True)
class ResultadoRegla:
    cumple: bool
    motivo: str
    variables: dict[str, float]


class ReglaMantenimiento(ABC):
    # === PATRON GOF: TEMPLATE METHOD (Clase abstracta) -- inicia aqui ===
    """La Clase abstracta: define el ESQUELETO fijo para evaluar una regla de
    mantenimiento (evaluar) y deja a las subclases los pasos que cambian:

        1. calcular las variables del vehiculo     -> fijo, igual para todas
        2. decidir si la regla se cumple (_cumple) -> paso OBLIGATORIO de cada subclase
        3. explicar el resultado (_motivo)         -> gancho opcional (hook) con valor por defecto

    Las subclases no pueden alterar el orden de los pasos: solo rellenan los suyos.
    """

    nombre: str

    def evaluar(self, contexto: ContextoEvaluacion) -> ResultadoRegla:
        """El Metodo plantilla."""
        variables = self._variables(contexto)
        cumple = self._cumple(variables)
        motivo = self._motivo(variables, cumple)
        return ResultadoRegla(cumple=cumple, motivo=motivo, variables=variables)

    def _variables(self, contexto: ContextoEvaluacion) -> dict[str, float]:
        return {
            "km": contexto.kilometraje_km,
            "horas": contexto.horas_motor,
            "km_desde_servicio": contexto.kilometraje_km - contexto.km_base,
            "horas_desde_servicio": contexto.horas_motor - contexto.horas_base,
        }

    @abstractmethod
    def _cumple(self, variables: dict[str, float]) -> bool: ...

    def _motivo(self, variables: dict[str, float], cumple: bool) -> str:
        return "La regla se cumple" if cumple else "La regla no se cumple"

    # === PATRON GOF: TEMPLATE METHOD (Clase abstracta) -- termina aqui ===


class ReglaPorUmbral(ReglaMantenimiento):
    # === PATRON GOF: TEMPLATE METHOD (Clase concreta) -- inicia aqui ===
    """Clase concreta 1: la regla estandar del sistema. Se cumple cuando el
    desgaste desde el ultimo servicio alcanza el intervalo en km O en horas del
    tipo de mantenimiento (los umbrales fijos de UMBRALES_MANTENIMIENTO)."""

    def __init__(self, tipo: TipoAlerta):
        self._tipo = tipo
        self._umbral = UMBRALES_MANTENIMIENTO[tipo]
        self.nombre = f"Umbral estandar de {tipo.value}"

    def _cumple(self, variables: dict[str, float]) -> bool:
        return (
            variables["km_desde_servicio"] >= self._umbral.intervalo_km
            or variables["horas_desde_servicio"] >= self._umbral.intervalo_horas
        )

    def _motivo(self, variables: dict[str, float], cumple: bool) -> str:
        km = variables["km_desde_servicio"]
        horas = variables["horas_desde_servicio"]
        if cumple:
            return (
                f"Se alcanzo el intervalo: {km:g} km (limite {self._umbral.intervalo_km:g}) "
                f"o {horas:g} h (limite {self._umbral.intervalo_horas:g})"
            )
        faltan_km = max(self._umbral.intervalo_km - km, 0)
        faltan_horas = max(self._umbral.intervalo_horas - horas, 0)
        return f"Aun no: faltan {faltan_km:g} km o {faltan_horas:g} h para el umbral"


class ReglaPorExpresion(ReglaMantenimiento):
    """Clase concreta 2: una regla escrita por el usuario en el lenguaje de
    reglas (ver interprete.py). Reutiliza el mismo esqueleto: solo cambia como
    se decide si se cumple (interpretando el arbol de la expresion)."""

    def __init__(self, texto: str):
        self._expresion: Expresion = AnalizadorExpresiones(VARIABLES_REGLA).analizar(texto)
        self.nombre = "Regla personalizada"

    @property
    def expresion(self) -> Expresion:
        return self._expresion

    def _cumple(self, variables: dict[str, float]) -> bool:
        return bool(self._expresion.interpretar(variables))

    def _motivo(self, variables: dict[str, float], cumple: bool) -> str:
        estado = "se cumple" if cumple else "no se cumple"
        return f"La regla {estado}: {self._expresion}"

    # === PATRON GOF: TEMPLATE METHOD (Clase concreta) -- termina aqui ===
