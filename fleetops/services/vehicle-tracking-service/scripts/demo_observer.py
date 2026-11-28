"""Demostracion del patron OBSERVER en vehicle-tracking-service.

Cada vez que llega una lectura de telemetria, varias cosas distintas quieren
enterarse: el stream en vivo (SSE) para el mapa, un vigilante de velocidad y las
estadisticas de la flota. Si el caso de uso de ingesta las llamara una por una,
tendria que conocerlas todas. Con Observer, la ingesta solo le avisa a UN sujeto
y el sujeto avisa a quienes esten suscritos.

El script simula una flota enviando lecturas, muestra que cada observador reacciona
a lo suyo, agrega y retira observadores sobre la marcha y comprueba que un
observador roto no afecta a los demas.
No requiere base de datos ni que los servicios esten corriendo.

Uso (desde services/vehicle-tracking-service, con el entorno virtual activo):
    python -m scripts.demo_observer
"""

import asyncio
import logging
from datetime import UTC, datetime
from uuid import uuid4

import structlog

from app.application.observer.observadores import crear_sistema_notificacion
from app.application.observer.observer import EventoTelemetria, ObservadorTelemetria
from app.infrastructure.realtime.in_memory_broadcaster import InMemoryBroadcaster

# El sujeto anota en el log al observador que falla; aqui se silencia para no mezclarlo.
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))

CAMION, FURGON = uuid4(), uuid4()
PLACAS = {CAMION: "TRK001", FURGON: "VAN002"}


def lectura(vehiculo_id, velocidad):
    return {
        "vehiculo_id": str(vehiculo_id),
        "latitud": 4.71,
        "longitud": -74.07,
        "velocidad_kmh": velocidad,
        "estado_movimiento": "EN_MOVIMIENTO" if velocidad >= 1 else "DETENIDO",
        "timestamp": datetime.now(UTC).isoformat(),
    }


class ObservadorRoto(ObservadorTelemetria):
    async def actualizar(self, evento: EventoTelemetria) -> None:
        raise RuntimeError("este observador siempre falla")


class ObservadorRegistro(ObservadorTelemetria):
    """Un observador nuevo, escrito aqui mismo: no hizo falta tocar nada."""

    def __init__(self) -> None:
        self.lineas: list[str] = []

    async def actualizar(self, evento: EventoTelemetria) -> None:
        self.lineas.append(f"{PLACAS[evento.vehiculo_id]} a {evento.velocidad_kmh:.0f} km/h")


async def main() -> None:
    sistema = crear_sistema_notificacion(InMemoryBroadcaster())
    sujeto = sistema.notificador
    print("PATRON OBSERVER -- vehicle-tracking-service\n")
    print(f"Sujeto con {len(sujeto.observadores)} observadores: SSE, velocidad y estadisticas")
    print(f"(limite de velocidad: {sistema.velocidad.limite_kmh:.0f} km/h)\n")

    print("1) Llegan lecturas; el sujeto avisa a todos y cada uno hace lo suyo\n")
    secuencia = [
        (CAMION, 60),
        (FURGON, 45),
        (CAMION, 120),
        (CAMION, 135),
        (FURGON, 0),
        (CAMION, 70),
    ]
    async with sujeto.suscribirse(CAMION) as cola_camion:
        for vehiculo, velocidad in secuencia:
            await sujeto.publicar(vehiculo, lectura(vehiculo, velocidad))
            print(f"   lectura: {PLACAS[vehiculo]} a {velocidad:>3} km/h")
        sse = []
        while not cola_camion.empty():
            sse.append(cola_camion.get_nowait()["velocidad_kmh"])

    print(f"\n   Observador SSE        -> el mapa del camion TRK001 recibio: {sse}")
    alertas = sistema.velocidad.recientes()
    print(f"   Observador velocidad  -> {len(alertas)} alerta(s):", end=" ")
    print(
        ", ".join(
            f"{PLACAS[a.vehiculo_id]} a {a.velocidad_kmh:.0f} km/h (limite {a.limite_kmh:.0f})"
            for a in alertas
        )
    )
    resumen = sistema.estadisticas.resumen()
    print(
        f"   Observador estadistica -> {resumen.lecturas_recibidas} lecturas de "
        f"{resumen.vehiculos_reportando} vehiculos; hoy {resumen.en_movimiento} en movimiento "
        f"y {resumen.detenidos} detenido"
    )

    print(
        "\n2) Se adjunta un observador nuevo sobre la marcha (sin tocar el sujeto ni la ingesta)\n"
    )
    registro = ObservadorRegistro()
    sujeto.adjuntar(registro)
    await sujeto.publicar(FURGON, lectura(FURGON, 52))
    await sujeto.publicar(CAMION, lectura(CAMION, 88))
    print(f"   el observador nuevo anoto: {registro.lineas}")
    sujeto.retirar(registro)
    await sujeto.publicar(CAMION, lectura(CAMION, 90))
    print(f"   retirado, ya no se entera:  {len(registro.lineas)} anotaciones (siguen siendo 2)")

    print("\n3) Un observador roto no afecta a los demas\n")
    sujeto.adjuntar(ObservadorRoto())
    antes = sistema.estadisticas.resumen().lecturas_recibidas
    await sujeto.publicar(CAMION, lectura(CAMION, 65))
    despues = sistema.estadisticas.resumen().lecturas_recibidas
    print(f"   con un observador roto, las estadisticas siguieron: {antes} -> {despues} lecturas")

    print("\nRESULTADO: la ingesta solo conoce al sujeto; los observadores se suman o quitan.")


if __name__ == "__main__":
    asyncio.run(main())
