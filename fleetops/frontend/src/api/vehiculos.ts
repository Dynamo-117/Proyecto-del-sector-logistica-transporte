import { apiFetch } from "./client";
import type { EstadoVehiculo, FichaHistorial, TipoVehiculo, Vehiculo } from "../types";

export function listarVehiculos(): Promise<Vehiculo[]> {
  return apiFetch<Vehiculo[]>("/fleet/vehiculos");
}

export interface VehiculoCreatePayload {
  placa: string;
  tipo: TipoVehiculo;
  capacidad_kg: number;
}

export function crearVehiculo(payload: VehiculoCreatePayload): Promise<Vehiculo> {
  return apiFetch<Vehiculo>("/fleet/vehiculos", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function eliminarVehiculo(id: string): Promise<void> {
  return apiFetch<void>(`/fleet/vehiculos/${id}`, { method: "DELETE" });
}

export function asignarConductor(vehiculoId: string, conductorId: string): Promise<Vehiculo> {
  return apiFetch<Vehiculo>(`/fleet/vehiculos/${vehiculoId}/asignar-conductor`, {
    method: "POST",
    body: JSON.stringify({ conductor_id: conductorId }),
  });
}

export function desasignarConductor(vehiculoId: string): Promise<Vehiculo> {
  return apiFetch<Vehiculo>(`/fleet/vehiculos/${vehiculoId}/desasignar-conductor`, {
    method: "POST",
  });
}

export interface VehiculoUpdatePayload {
  tipo?: TipoVehiculo;
  capacidad_kg?: number;
  estado?: EstadoVehiculo;
}

export function actualizarVehiculo(id: string, payload: VehiculoUpdatePayload): Promise<Vehiculo> {
  return apiFetch<Vehiculo>(`/fleet/vehiculos/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listarHistorialFicha(id: string): Promise<FichaHistorial[]> {
  return apiFetch<FichaHistorial[]>(`/fleet/vehiculos/${id}/historial`);
}

export function restaurarFicha(id: string): Promise<Vehiculo> {
  return apiFetch<Vehiculo>(`/fleet/vehiculos/${id}/restaurar`, { method: "POST" });
}
