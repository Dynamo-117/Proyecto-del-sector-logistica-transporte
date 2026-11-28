import type { PlanRuta } from "../types";

function horasYMinutos(horas: number): string {
  const total = Math.round(horas * 60);
  return `${Math.floor(total / 60)} h ${String(total % 60).padStart(2, "0")} min`;
}

function moneda(valor: number): string {
  return valor.toLocaleString("es-CO", {
    style: "currency",
    currency: "COP",
    maximumFractionDigits: 0,
  });
}

/**
 * Lo que se obtiene del itinerario ademas de su arbol:
 *  - hoja de ruta paso a paso, armada recorriendo los tramos con un Iterator
 *  - estimacion de tiempo y combustible, calculada con un Visitor
 */
export function DetallePlan({ plan }: { plan: PlanRuta }) {
  const { estimacion } = plan;
  return (
    <>
      <p className="subtitulo">
        Estrategia de ruta: <strong>{plan.criterio === "menos_tramos" ? "menos tramos" : "menor distancia"}</strong>
        {" · "}arbol de {plan.profundidad_arbol} niveles
        {plan.tramo_mas_largo &&
          ` · tramo mas largo: ${plan.tramo_mas_largo.origen} -> ${plan.tramo_mas_largo.destino} (${plan.tramo_mas_largo.distancia_km} km)`}
      </p>

      <h3>Hoja de ruta paso a paso</h3>
      <table className="tabla">
        <thead>
          <tr>
            <th>#</th>
            <th>Tramo</th>
            <th>Distancia</th>
            <th>Recorrido</th>
            <th>Falta</th>
          </tr>
        </thead>
        <tbody>
          {plan.hoja_de_ruta.map((paso) => (
            <tr key={paso.orden}>
              <td>{paso.orden}</td>
              <td>
                {paso.origen} -&gt; {paso.destino}
              </td>
              <td>{paso.distancia_km} km</td>
              <td>{paso.acumulado_km} km</td>
              <td>{paso.restante_km} km</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Estimacion de tiempo y combustible</h3>
      <p className="subtitulo">
        Valores de referencia: {estimacion.velocidad_kmh} km/h, {estimacion.consumo_l_100km} L/100
        km, {moneda(estimacion.precio_litro)} por litro.
      </p>
      <table className="tabla">
        <thead>
          <tr>
            <th>Trayecto</th>
            <th>Distancia</th>
            <th>Tiempo</th>
            <th>Combustible</th>
            <th>Costo</th>
          </tr>
        </thead>
        <tbody>
          {estimacion.por_trayecto.map((t) => (
            <tr key={t.nombre}>
              <td>{t.nombre}</td>
              <td>{t.distancia_km} km</td>
              <td>{horasYMinutos(t.tiempo_horas)}</td>
              <td>{t.combustible_litros.toFixed(1)} L</td>
              <td>{moneda(t.costo)}</td>
            </tr>
          ))}
          <tr className="fila-total">
            <td>
              <strong>Total</strong>
            </td>
            <td>
              <strong>{plan.distancia_km} km</strong>
            </td>
            <td>
              <strong>{horasYMinutos(estimacion.tiempo_horas)}</strong>
            </td>
            <td>
              <strong>{estimacion.combustible_litros.toFixed(1)} L</strong>
            </td>
            <td>
              <strong>{moneda(estimacion.costo_combustible)}</strong>
            </td>
          </tr>
        </tbody>
      </table>
    </>
  );
}
