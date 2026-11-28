from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.ports.repositories import (
    EstadoMantenimientoRepository,
    LecturaOdometroRepository,
    VehiculoConocidoRepository,
)
from app.domain.entities import TipoAlerta
from app.domain.exceptions import SinLecturas, VehiculoDesconocido
from app.domain.reglas_mantenimiento import (
    ContextoEvaluacion,
    ReglaPorExpresion,
    ReglaPorUmbral,
    ResultadoRegla,
)


@dataclass(frozen=True)
class EvaluacionRegla:
    expresion: str
    resultado: ResultadoRegla
    arbol: dict[str, Any]
    tipo: TipoAlerta
    regla_estandar: ResultadoRegla


class EvaluarReglaPersonalizada:
    """Evalua una regla escrita por el usuario (Interpreter) contra la ultima
    lectura de un vehiculo, y la compara con la regla estandar del tipo de
    mantenimiento elegido. Ambas pasan por el mismo esqueleto (Template Method).
    No genera alertas: solo informa que pasaria."""

    def __init__(
        self,
        vehiculo_repo: VehiculoConocidoRepository,
        lectura_repo: LecturaOdometroRepository,
        estado_repo: EstadoMantenimientoRepository,
    ):
        self._vehiculo_repo = vehiculo_repo
        self._lectura_repo = lectura_repo
        self._estado_repo = estado_repo

    async def ejecutar(
        self, vehiculo_id: UUID, expresion: str, tipo: TipoAlerta = TipoAlerta.CAMBIO_ACEITE
    ) -> EvaluacionRegla:
        regla = ReglaPorExpresion(expresion)  # falla temprano si la regla esta mal escrita

        if not await self._vehiculo_repo.existe(vehiculo_id):
            raise VehiculoDesconocido(
                f"Vehiculo '{vehiculo_id}' no esta registrado en predictive-maintenance-service"
            )
        lectura = await self._lectura_repo.obtener_mas_reciente(vehiculo_id)
        if lectura is None:
            raise SinLecturas(f"El vehiculo '{vehiculo_id}' aun no tiene lecturas de odometro")

        estados = await self._estado_repo.obtener_todos(vehiculo_id)
        estado = estados.get(tipo)
        contexto = ContextoEvaluacion(
            kilometraje_km=lectura.kilometraje_km,
            horas_motor=lectura.horas_motor,
            km_base=estado.km_base if estado else 0.0,
            horas_base=estado.horas_base if estado else 0.0,
        )

        resultado = regla.evaluar(contexto)
        return EvaluacionRegla(
            expresion=str(regla.expresion),
            resultado=resultado,
            arbol=regla.expresion.describir(resultado.variables),
            tipo=tipo,
            regla_estandar=ReglaPorUmbral(tipo).evaluar(contexto),
        )
