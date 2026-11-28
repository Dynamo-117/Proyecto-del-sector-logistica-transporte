import { useCallback, useEffect, useState } from "react";
import { ApiRequestError } from "../api/client";
import { deshacerUltimaOperacion, listarOperaciones } from "../api/operaciones";
import type { Conductor, OperacionesAsignacion, Vehiculo } from "../types";

interface Props {
  vehiculos: Vehiculo[];
  conductores: Conductor[];
  /** Cambia cada vez que la pagina hace una asignacion, para recargar el historial. */
  refrescarCon: number;
  onDeshecho: () => Promise<void> | void;
}

/** Historial de operaciones de asignacion con "Deshacer" (patron Command). */
export function PanelOperaciones({ vehiculos, conductores, refrescarCon, onDeshecho }: Props) {
  const [datos, setDatos] = useState<OperacionesAsignacion | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const cargar = useCallback(async () => {
    try {
      setDatos(await listarOperaciones());
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "No se pudo cargar el historial");
    }
  }, []);

  useEffect(() => {
    cargar();
  }, [cargar, refrescarCon]);

  const placa = (id: string) => vehiculos.find((v) => v.id === id)?.placa ?? id.slice(0, 8);
  const conductor = (id: string | null) =>
    id ? (conductores.find((c) => c.id === id)?.nombre ?? id.slice(0, 8)) : "-";

  async function handleDeshacer() {
    setEnviando(true);
    setError(null);
    setMensaje(null);
    try {
      const resultado = await deshacerUltimaOperacion();
      setMensaje(`Operacion deshecha: ${resultado.operacion.tipo} del vehiculo ${placa(resultado.operacion.vehiculo_id)}.`);
      await onDeshecho();
      await cargar();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "No se pudo deshacer la operacion");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="tarjeta">
      <div className="pagina__encabezado">
        <h2>Historial de operaciones</h2>
        <button
          className="boton-secundario"
          onClick={handleDeshacer}
          disabled={enviando || !datos || datos.pendientes_de_deshacer === 0}
        >
          Deshacer ultima operacion
        </button>
      </div>
      <p className="subtitulo">
        Cada asignacion o liberacion queda registrada como un comando que se puede deshacer
        ({datos?.pendientes_de_deshacer ?? 0} pendiente(s) de deshacer). El historial vive en la
        memoria del servicio.
      </p>

      {mensaje && <p className="mensaje-exito">{mensaje}</p>}
      {error && <p className="mensaje-error">{error}</p>}

      <table className="tabla">
        <thead>
          <tr>
            <th>Operacion</th>
            <th>Vehiculo</th>
            <th>Conductor</th>
            <th>Hora</th>
            <th>Estado</th>
          </tr>
        </thead>
        <tbody>
          {datos?.operaciones.map((op) => (
            <tr key={op.id}>
              <td>{op.tipo === "ASIGNAR_CONDUCTOR" ? "Asignar conductor" : "Liberar vehiculo"}</td>
              <td>{placa(op.vehiculo_id)}</td>
              <td>{conductor(op.conductor_id)}</td>
              <td>{new Date(op.ejecutada_en).toLocaleTimeString()}</td>
              <td>
                <span
                  className={`badge ${
                    op.deshecha || !op.reversible ? "badge--inactivo" : "badge--disponible"
                  }`}
                >
                  {op.deshecha ? "DESHECHA" : op.reversible ? "VIGENTE" : "NO REVERSIBLE"}
                </span>
              </td>
            </tr>
          ))}
          {(datos?.operaciones.length ?? 0) === 0 && (
            <tr>
              <td colSpan={5}>Todavia no hay operaciones registradas.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
