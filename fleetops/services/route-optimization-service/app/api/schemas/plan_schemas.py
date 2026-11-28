from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PlanRutaRequest(BaseModel):
    paradas: list[UUID] = Field(..., min_length=2, description="Nodos a visitar, en orden")
    criterio: str = Field(
        default="distancia",
        description="Estrategia de ruta entre paradas: distancia | menos_tramos",
    )
    velocidad_kmh: float = Field(default=60.0, gt=0, le=200, description="Velocidad media")
    consumo_l_100km: float = Field(default=28.0, gt=0, le=200, description="Consumo (L/100 km)")
    precio_litro: float = Field(
        default=2800.0, ge=0, description="Precio del combustible por litro"
    )


class ComponentePlanResponse(BaseModel):
    tipo: Literal["tramo", "trayecto"]
    nombre: str
    distancia_km: float
    cantidad_tramos: int
    hijos: list[ComponentePlanResponse] = []


class PasoHojaRutaResponse(BaseModel):
    orden: int
    trayecto: str
    origen: str
    destino: str
    distancia_km: float
    acumulado_km: float
    restante_km: float


class EstimacionTrayectoResponse(BaseModel):
    nombre: str
    distancia_km: float
    tiempo_horas: float
    combustible_litros: float
    costo: float


class EstimacionResponse(BaseModel):
    velocidad_kmh: float
    consumo_l_100km: float
    precio_litro: float
    tiempo_horas: float
    combustible_litros: float
    costo_combustible: float
    por_trayecto: list[EstimacionTrayectoResponse]


class TramoDestacadoResponse(BaseModel):
    origen: str
    destino: str
    distancia_km: float


class PlanRutaResponse(BaseModel):
    criterio: str
    distancia_km: float
    cantidad_tramos: int
    profundidad_arbol: int
    paradas: list[str]
    nodos: list[UUID]
    estructura: ComponentePlanResponse
    hoja_de_ruta: list[PasoHojaRutaResponse]
    estimacion: EstimacionResponse
    tramo_mas_largo: TramoDestacadoResponse | None


class ComparacionRequest(BaseModel):
    origen_nodo_id: UUID
    destino_nodo_id: UUID


class ResultadoEstrategiaResponse(BaseModel):
    clave: str
    titulo: str
    descripcion: str
    distancia_km: float
    cantidad_tramos: int
    recorrido: list[str]
    mas_corta: bool
    menos_tramos: bool


class ComparacionResponse(BaseModel):
    origen: str
    destino: str
    resultados: list[ResultadoEstrategiaResponse]


class EstrategiaInfoResponse(BaseModel):
    clave: str
    titulo: str
    descripcion: str


class EstrategiasDisponiblesResponse(BaseModel):
    rutas: list[EstrategiaInfoResponse]
    vehiculos: list[EstrategiaInfoResponse]
