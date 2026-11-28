import { useState, type FormEvent } from "react";
import { ApiRequestError } from "../api/client";
import { evaluarRegla } from "../api/maintenance";
import type { EvaluacionRegla, NodoArbolRegla, TipoAlerta } from "../types";

const EJEMPLO = "km_desde_servicio >= 8000 Y horas_desde_servicio > 200";

function valorLegible(resultado: number | boolean): string {
  if (typeof resultado === "boolean") return resultado ? "SI" : "NO";
  return Number.isInteger(resultado) ? String(resultado) : resultado.toFixed(2);
}

function ArbolRegla({ nodo }: { nodo: NodoArbolRegla }) {
  return (
    <li>
      <span className="arbol-regla__nodo">{nodo.nodo}</span>
      <span
        className={`badge ${
          typeof nodo.resultado === "boolean"
            ? nodo.resultado
              ? "badge--disponible"
              : "badge--inactivo"
            : "badge--en_ruta"
        }`}
      >
        {valorLegible(nodo.resultado)}
      </span>
      {nodo.hijos.length > 0 && (
        <ul>
          {nodo.hijos.map((hijo, i) => (
            <ArbolRegla key={`${hijo.nodo}-${i}`} nodo={hijo} />
          ))}
        </ul>
      )}
    </li>
  );
}

/**
 * Reglas de mantenimiento escritas por el taller. El texto se interpreta como un arbol de
 * expresiones (patron Interpreter) y se compara con la regla estandar, que se evalua con el
 * mismo esqueleto (patron Template Method).
 */
export function PanelReglas({ vehiculoId }: { vehiculoId: string }) {
  const [expresion, setExpresion] = useState(EJEMPLO);
  const [tipo, setTipo] = useState<TipoAlerta>("CAMBIO_ACEITE");
  const [resultado, setResultado] = useState<EvaluacionRegla | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function handleEvaluar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      setResultado(await evaluarRegla(vehiculoId, expresion, tipo));
    } catch (err) {
      setResultado(null);
      setError(err instanceof ApiRequestError ? err.message : "No se pudo evaluar la regla");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="tarjeta">
      <h2>Reglas personalizadas</h2>
      <p className="subtitulo">
        Variables: <code>km</code>, <code>horas</code>, <code>km_desde_servicio</code>,{" "}
        <code>horas_desde_servicio</code>. Conectores: Y, O, NO. Comparadores: &gt;=, &lt;=, &gt;,
        &lt;, ==, !=. Se evalua contra la ultima lectura del vehiculo y no genera alertas.
      </p>
      <form className="formulario-regla" onSubmit={handleEvaluar}>
        <label>
          Regla
          <textarea
            value={expresion}
            onChange={(e) => setExpresion(e.target.value)}
            rows={2}
            maxLength={500}
            required
          />
        </label>
        <label>
          Contar desde el ultimo servicio de
          <select value={tipo} onChange={(e) => setTipo(e.target.value as TipoAlerta)}>
            <option value="CAMBIO_ACEITE">Cambio de aceite</option>
            <option value="REVISION_GENERAL">Revision general</option>
          </select>
        </label>
        <button type="submit" disabled={enviando}>
          Evaluar regla
        </button>
      </form>

      {error && <p className="mensaje-error">{error}</p>}

      {resultado && (
        <div className="resultado-regla">
          <p>
            <span className={`badge ${resultado.cumple ? "badge--disponible" : "badge--inactivo"}`}>
              {resultado.cumple ? "SE CUMPLE" : "NO SE CUMPLE"}
            </span>{" "}
            <code>{resultado.expresion}</code>
          </p>
          <p className="subtitulo">{resultado.motivo}</p>

          <div className="resultado-regla__columnas">
            <div>
              <h3>Arbol de la regla (cada nodo con su resultado)</h3>
              <ul className="arbol-regla">
                <ArbolRegla nodo={resultado.arbol} />
              </ul>
            </div>
            <div>
              <h3>Datos del vehiculo</h3>
              <table className="tabla">
                <tbody>
                  {Object.entries(resultado.variables).map(([nombre, valor]) => (
                    <tr key={nombre}>
                      <td>
                        <code>{nombre}</code>
                      </td>
                      <td>{valor}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Regla estandar: {resultado.regla_estandar.nombre}</h3>
              <p>
                <span
                  className={`badge ${
                    resultado.regla_estandar.cumple ? "badge--disponible" : "badge--inactivo"
                  }`}
                >
                  {resultado.regla_estandar.cumple ? "SE CUMPLE" : "NO SE CUMPLE"}
                </span>{" "}
                {resultado.regla_estandar.motivo}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
