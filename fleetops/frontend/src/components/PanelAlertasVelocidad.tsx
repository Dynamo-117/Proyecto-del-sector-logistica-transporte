import { useEffect, useState } from "react";
import { ApiRequestError } from "../api/client";
import { obtenerAlertasVelocidad, obtenerEstadisticas } from "../api/tracking";
import type { AlertasVelocidad, EstadisticasTelemetria, Vehiculo } from "../types";

interface Props {
  vehiculos: Vehiculo[];
}

const INTERVALO_MS = 4000;

/**
 * Lo que producen los observadores del servicio de tracking (patron Observer): cada lectura de
 * telemetria que llega la reciben a la vez el vigilante de velocidad y las estadisticas.
 */
export function PanelAlertasVelocidad({ vehiculos }: Props) {
  const [alertas, setAlertas] = useState<AlertasVelocidad | null>(null);
  const [estadisticas, setEstadisticas] = useState<EstadisticasTelemetria | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let activo = true;
    async function cargar() {
      try {
        const [a, e] = await Promise.all([obtenerAlertasVelocidad(10), obtenerEstadisticas()]);
        if (!activo) return;
        setAlertas(a);
        setEstadisticas(e);
        setError(null);
      } catch (err) {
        if (activo) {
          setError(err instanceof ApiRequestError ? err.message : "No se pudieron cargar las alertas");
        }
      }
    }
    cargar();
    const temporizador = window.setInterval(cargar, INTERVALO_MS);
    return () => {
      activo = false;
      window.clearInterval(temporizador);
    };
  }, []);

  const placa = (id: string) => vehiculos.find((v) => v.id === id)?.placa ?? id.slice(0, 8);

  return (
    <div className="tarjeta">
      <h2>Observadores de telemetria</h2>
      <p className="subtitulo">
        Cada lectura nueva se reparte a varios observadores a la vez. Se actualiza solo cada pocos
        segundos y vive en la memoria del servicio.
      </p>
      {error && <p className="mensaje-error">{error}</p>}

      {estadisticas && (
        <div className="indicadores">
          <div className="indicador">
            <strong>{estadisticas.lecturas_recibidas}</strong>
            <span>lecturas recibidas</span>
          </div>
          <div className="indicador">
            <strong>{estadisticas.vehiculos_reportando}</strong>
            <span>vehiculos reportando</span>
          </div>
          <div className="indicador">
            <strong>{estadisticas.en_movimiento}</strong>
            <span>en movimiento</span>
          </div>
          <div className="indicador">
            <strong>{estadisticas.detenidos}</strong>
            <span>detenidos</span>
          </div>
        </div>
      )}

      <h3>
        Alertas de exceso de velocidad
        {alertas && ` (limite ${alertas.limite_kmh} km/h, ${alertas.total} registradas)`}
      </h3>
      <table className="tabla">
        <thead>
          <tr>
            <th>Vehiculo</th>
            <th>Velocidad</th>
            <th>Limite</th>
            <th>Posicion</th>
            <th>Hora</th>
          </tr>
        </thead>
        <tbody>
          {alertas?.alertas.map((a) => (
            <tr key={`${a.vehiculo_id}-${a.timestamp}`}>
              <td>{placa(a.vehiculo_id)}</td>
              <td>
                <span className="badge badge--mantenimiento">{a.velocidad_kmh} km/h</span>
              </td>
              <td>{a.limite_kmh} km/h</td>
              <td>
                {a.latitud.toFixed(4)}, {a.longitud.toFixed(4)}
              </td>
              <td>{new Date(a.timestamp).toLocaleTimeString()}</td>
            </tr>
          ))}
          {(alertas?.alertas.length ?? 0) === 0 && (
            <tr>
              <td colSpan={5}>Ningun vehiculo ha superado el limite de velocidad.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
