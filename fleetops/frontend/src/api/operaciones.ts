import { apiFetch } from "./client";
import type { OperacionesAsignacion, ResultadoDeshacer } from "../types";

export function listarOperaciones(): Promise<OperacionesAsignacion> {
  return apiFetch<OperacionesAsignacion>("/fleet/operaciones");
}

export function deshacerUltimaOperacion(): Promise<ResultadoDeshacer> {
  return apiFetch<ResultadoDeshacer>("/fleet/operaciones/deshacer", { method: "POST" });
}
