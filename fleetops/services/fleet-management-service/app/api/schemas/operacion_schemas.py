from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.api.schemas.vehiculo_schemas import VehiculoResponse
from app.domain.entities import TipoVehiculo


class FichaHistorialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tipo: TipoVehiculo
    capacidad_kg: float
    motivo: str
    guardado_en: datetime


class OperacionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tipo: str
    descripcion: str
    vehiculo_id: UUID
    conductor_id: UUID | None
    ejecutada_en: datetime
    deshecha: bool
    reversible: bool


class OperacionesResponse(BaseModel):
    pendientes_de_deshacer: int
    operaciones: list[OperacionResponse]


class DeshacerResponse(BaseModel):
    operacion: OperacionResponse
    vehiculo: VehiculoResponse
