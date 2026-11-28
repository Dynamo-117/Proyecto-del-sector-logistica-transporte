import { apiFetch } from "./client";
import type {
  ComparacionRutas,
  Conexion,
  EstrategiasDisponibles,
  Nodo,
  PlanRuta,
  RutaOptimizada,
} from "../types";

export function listarNodos(): Promise<Nodo[]> {
  return apiFetch<Nodo[]>("/routing/nodos");
}

export interface NodoCreatePayload {
  nombre: string;
  latitud: number;
  longitud: number;
}

export function crearNodo(payload: NodoCreatePayload): Promise<Nodo> {
  return apiFetch<Nodo>("/routing/nodos", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function crearConexion(
  nodoOrigenId: string,
  nodoDestinoId: string,
  distanciaKm: number,
): Promise<Conexion> {
  return apiFetch<Conexion>(`/routing/nodos/${nodoOrigenId}/conexiones`, {
    method: "POST",
    body: JSON.stringify({ nodo_destino_id: nodoDestinoId, distancia_km: distanciaKm }),
  });
}

export interface SolicitudCargaPayload {
  origen_nodo_id: string;
  destino_nodo_id: string;
  peso_kg: number;
  volumen_m3: number;
}

export interface EstrategiasElegidas {
  criterioRuta?: string;
  estrategiaVehiculo?: string;
}

export function solicitarAsignacion(
  payload: SolicitudCargaPayload,
  estrategias: EstrategiasElegidas = {},
): Promise<RutaOptimizada> {
  const parametros = new URLSearchParams();
  if (estrategias.criterioRuta) parametros.set("criterio_ruta", estrategias.criterioRuta);
  if (estrategias.estrategiaVehiculo) {
    parametros.set("estrategia_vehiculo", estrategias.estrategiaVehiculo);
  }
  const consulta = parametros.toString() ? `?${parametros.toString()}` : "";
  return apiFetch<RutaOptimizada>(`/routing/cargas${consulta}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listarRutas(): Promise<RutaOptimizada[]> {
  return apiFetch<RutaOptimizada[]>("/routing/rutas");
}

export function planificarRuta(paradas: string[], criterio = "distancia"): Promise<PlanRuta> {
  return apiFetch<PlanRuta>("/routing/planes", {
    method: "POST",
    body: JSON.stringify({ paradas, criterio }),
  });
}

export function listarEstrategias(): Promise<EstrategiasDisponibles> {
  return apiFetch<EstrategiasDisponibles>("/routing/estrategias");
}

export function compararEstrategias(
  origenNodoId: string,
  destinoNodoId: string,
): Promise<ComparacionRutas> {
  return apiFetch<ComparacionRutas>("/routing/comparaciones", {
    method: "POST",
    body: JSON.stringify({ origen_nodo_id: origenNodoId, destino_nodo_id: destinoNodoId }),
  });
}
