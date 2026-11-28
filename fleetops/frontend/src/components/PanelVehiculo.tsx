import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiRequestError } from "../api/client";
import {
  actualizarVehiculo,
  listarHistorialFicha,
  restaurarFicha,
} from "../api/vehiculos";
import type { EstadoVehiculo, FichaHistorial, TipoVehiculo, Vehiculo } from "../types";

const TIPOS: TipoVehiculo[] = ["CAMION", "FURGON", "MOTO", "VAN"];

interface Props {
  vehiculo: Vehiculo;
  esAdministrador: boolean;
  onCambio: () => Promise<void> | void;
  onCerrar: () => void;
}

/**
 * Gestion de un vehiculo:
 *  - Estado operativo (patron State): solo ofrece los estados a los que el estado actual permite pasar.
 *  - Ficha tecnica (patron Memento): cada edicion guarda la version anterior y se puede restaurar.
 */
export function PanelVehiculo({ vehiculo, esAdministrador, onCambio, onCerrar }: Props) {
  const [estadoNuevo, setEstadoNuevo] = useState<EstadoVehiculo | "">("");
  const [tipo, setTipo] = useState<TipoVehiculo>(vehiculo.tipo);
  const [capacidad, setCapacidad] = useState(String(vehiculo.capacidad_kg));
  const [historial, setHistorial] = useState<FichaHistorial[]>([]);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const cargarHistorial = useCallback(async () => {
    try {
      setHistorial(await listarHistorialFicha(vehiculo.id));
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "No se pudo cargar el historial");
    }
  }, [vehiculo.id]);

  useEffect(() => {
    setTipo(vehiculo.tipo);
    setCapacidad(String(vehiculo.capacidad_kg));
    setEstadoNuevo("");
    setMensaje(null);
    setError(null);
    cargarHistorial();
  }, [vehiculo.id, vehiculo.tipo, vehiculo.capacidad_kg, cargarHistorial]);

  async function ejecutar(accion: () => Promise<unknown>, exito: string, falla: string) {
    setEnviando(true);
    setError(null);
    setMensaje(null);
    try {
      await accion();
      setMensaje(exito);
      await onCambio();
      await cargarHistorial();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : falla);
    } finally {
      setEnviando(false);
    }
  }

  function handleCambiarEstado() {
    if (!estadoNuevo) return;
    ejecutar(
      () => actualizarVehiculo(vehiculo.id, { estado: estadoNuevo }),
      `Estado cambiado a ${estadoNuevo}.`,
      "No se pudo cambiar el estado",
    ).then(() => setEstadoNuevo(""));
  }

  function handleGuardarFicha(evento: FormEvent) {
    evento.preventDefault();
    ejecutar(
      () => actualizarVehiculo(vehiculo.id, { tipo, capacidad_kg: Number(capacidad) }),
      "Ficha tecnica actualizada; la version anterior quedo guardada.",
      "No se pudo actualizar la ficha tecnica",
    );
  }

  function handleRestaurar() {
    ejecutar(
      () => restaurarFicha(vehiculo.id),
      "Ficha tecnica restaurada a la version anterior.",
      "No se pudo restaurar la ficha tecnica",
    );
  }

  const transiciones = vehiculo.transiciones_permitidas ?? [];

  return (
    <div className="tarjeta panel-vehiculo">
      <div className="pagina__encabezado">
        <h2>Gestionar vehiculo {vehiculo.placa}</h2>
        <button className="boton-secundario" onClick={onCerrar}>
          Cerrar
        </button>
      </div>
      {!esAdministrador && (
        <p className="subtitulo">Solo el ADMINISTRADOR puede cambiar el estado o la ficha tecnica.</p>
      )}

      <h3>Estado operativo</h3>
      <p className="subtitulo">
        Estado actual: <span className={`badge badge--${vehiculo.estado.toLowerCase()}`}>{vehiculo.estado}</span>
        {" · "}
        {transiciones.length > 0
          ? `puede pasar a: ${transiciones.join(", ")}`
          : "no admite cambios manuales"}
      </p>
      <div className="formulario-inline">
        <label>
          Nuevo estado
          <select
            value={estadoNuevo}
            onChange={(e) => setEstadoNuevo(e.target.value as EstadoVehiculo | "")}
            disabled={!esAdministrador || transiciones.length === 0}
          >
            <option value="">Selecciona</option>
            {transiciones.map((estado) => (
              <option key={estado} value={estado}>
                {estado}
              </option>
            ))}
          </select>
        </label>
        <button onClick={handleCambiarEstado} disabled={enviando || !estadoNuevo || !esAdministrador}>
          Cambiar estado
        </button>
      </div>

      <h3>Ficha tecnica</h3>
      <form className="formulario-inline" onSubmit={handleGuardarFicha}>
        <label>
          Tipo
          <select
            value={tipo}
            onChange={(e) => setTipo(e.target.value as TipoVehiculo)}
            disabled={!esAdministrador}
          >
            {TIPOS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Capacidad (kg)
          <input
            type="number"
            min="1"
            step="0.1"
            value={capacidad}
            onChange={(e) => setCapacidad(e.target.value)}
            disabled={!esAdministrador}
            required
          />
        </label>
        <button type="submit" disabled={enviando || !esAdministrador}>
          Guardar ficha
        </button>
        <button
          type="button"
          className="boton-secundario"
          onClick={handleRestaurar}
          disabled={enviando || !esAdministrador || historial.length === 0}
        >
          Restaurar version anterior
        </button>
      </form>

      <table className="tabla">
        <thead>
          <tr>
            <th>Version anterior</th>
            <th>Tipo</th>
            <th>Capacidad (kg)</th>
            <th>Guardada</th>
          </tr>
        </thead>
        <tbody>
          {historial.map((version, i) => (
            <tr key={version.guardado_en}>
              <td>{i === 0 ? "Mas reciente" : `Anterior ${i + 1}`}</td>
              <td>{version.tipo}</td>
              <td>{version.capacidad_kg}</td>
              <td>{new Date(version.guardado_en).toLocaleString()}</td>
            </tr>
          ))}
          {historial.length === 0 && (
            <tr>
              <td colSpan={4}>Todavia no hay versiones anteriores de la ficha tecnica.</td>
            </tr>
          )}
        </tbody>
      </table>

      {mensaje && <p className="mensaje-exito">{mensaje}</p>}
      {error && <p className="mensaje-error">{error}</p>}
    </div>
  );
}
