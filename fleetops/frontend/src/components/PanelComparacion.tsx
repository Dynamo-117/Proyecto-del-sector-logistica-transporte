import { useState, type FormEvent } from "react";
import { ApiRequestError } from "../api/client";
import { compararEstrategias } from "../api/routing";
import type { ComparacionRutas, Nodo } from "../types";

/** Compara las estrategias de ruta disponibles entre dos nodos (patron Strategy). */
export function PanelComparacion({ nodos }: { nodos: Nodo[] }) {
  const [origen, setOrigen] = useState("");
  const [destino, setDestino] = useState("");
  const [comparacion, setComparacion] = useState<ComparacionRutas | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function handleComparar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      setComparacion(await compararEstrategias(origen, destino));
    } catch (err) {
      setComparacion(null);
      setError(err instanceof ApiRequestError ? err.message : "No se pudo comparar las estrategias");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="tarjeta">
      <h2>Comparar estrategias de ruta</h2>
      <p className="subtitulo">
        La misma ruta calculada con cada estrategia, lado a lado: menos kilometros frente a menos
        tramos.
      </p>
      <form className="formulario-inline" onSubmit={handleComparar}>
        <label>
          Origen
          <select value={origen} onChange={(e) => setOrigen(e.target.value)} required>
            <option value="">Selecciona</option>
            {nodos.map((n) => (
              <option key={n.id} value={n.id}>
                {n.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Destino
          <select value={destino} onChange={(e) => setDestino(e.target.value)} required>
            <option value="">Selecciona</option>
            {nodos.map((n) => (
              <option key={n.id} value={n.id}>
                {n.nombre}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={enviando || nodos.length < 2}>
          Comparar
        </button>
      </form>

      {error && <p className="mensaje-error">{error}</p>}

      {comparacion && (
        <table className="tabla">
          <thead>
            <tr>
              <th>Estrategia</th>
              <th>Distancia</th>
              <th>Tramos</th>
              <th>Recorrido</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {comparacion.resultados.map((r) => (
              <tr key={r.clave}>
                <td>
                  <strong>{r.titulo}</strong>
                  <br />
                  <span className="subtitulo">{r.descripcion}</span>
                </td>
                <td>{r.distancia_km} km</td>
                <td>{r.cantidad_tramos}</td>
                <td>{r.recorrido.join(" -> ")}</td>
                <td>
                  {r.mas_corta && <span className="badge badge--disponible">Menos km</span>}{" "}
                  {r.menos_tramos && <span className="badge badge--en_ruta">Menos tramos</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
