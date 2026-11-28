from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.entities import TipoAlerta


class EvaluarReglaRequest(BaseModel):
    expresion: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description=(
            "Regla en el lenguaje de reglas. Variables: km, horas, km_desde_servicio, "
            "horas_desde_servicio. Ejemplo: km_desde_servicio >= 8000 Y horas_desde_servicio > 200"
        ),
    )
    tipo: TipoAlerta = Field(
        default=TipoAlerta.CAMBIO_ACEITE,
        description="Tipo de mantenimiento cuya ultima marca se usa para km/horas_desde_servicio",
    )


class NodoArbolResponse(BaseModel):
    nodo: str
    resultado: float | bool
    hijos: list[NodoArbolResponse] = []


class ReglaEstandarResponse(BaseModel):
    nombre: str
    cumple: bool
    motivo: str


class EvaluacionReglaResponse(BaseModel):
    expresion: str
    cumple: bool
    motivo: str
    variables: dict[str, float]
    arbol: NodoArbolResponse
    regla_estandar: ReglaEstandarResponse
