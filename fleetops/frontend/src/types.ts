export type Rol = "ADMINISTRADOR" | "OPERADOR";

export interface Usuario {
  id: string;
  email: string;
  rol: Rol;
  activo: boolean;
}

export type TipoVehiculo = "CAMION" | "FURGON" | "MOTO" | "VAN";
export type EstadoVehiculo = "DISPONIBLE" | "EN_RUTA" | "MANTENIMIENTO" | "INACTIVO";
export type EstadoConductor = "DISPONIBLE" | "ASIGNADO" | "INACTIVO";

export interface Vehiculo {
  id: string;
  placa: string;
  tipo: TipoVehiculo;
  capacidad_kg: number;
  estado: EstadoVehiculo;
  conductor_id: string | null;
  transiciones_permitidas?: EstadoVehiculo[];
  creado_en: string;
  actualizado_en: string;
}

export interface Conductor {
  id: string;
  nombre: string;
  licencia: string;
  estado: EstadoConductor;
  creado_en: string;
  actualizado_en: string;
}

// --- vehicle-tracking-service ---

export type EstadoMovimiento = "EN_MOVIMIENTO" | "DETENIDO";

export interface Telemetria {
  id: string;
  vehiculo_id: string;
  latitud: number;
  longitud: number;
  velocidad_kmh: number;
  timestamp: string;
}

export interface EstadoActual extends Telemetria {
  estado_movimiento: EstadoMovimiento;
}

export interface EventoTelemetria {
  vehiculo_id: string;
  latitud: number;
  longitud: number;
  velocidad_kmh: number;
  estado_movimiento: EstadoMovimiento;
  timestamp: string;
}

// --- route-optimization-service ---

export type EstadoRuta = "ACTIVA" | "COMPLETADA";

export interface Nodo {
  id: string;
  nombre: string;
  latitud: number;
  longitud: number;
}

export interface Conexion {
  id: string;
  nodo_origen_id: string;
  nodo_destino_id: string;
  distancia_km: number;
}

export interface RutaOptimizada {
  id: string;
  carga_id: string;
  vehiculo_id: string;
  vehiculo_placa: string | null;
  nodos: string[];
  distancia_km: number;
  estado: EstadoRuta;
  creado_en: string;
  criterio_ruta?: string | null;
  estrategia_vehiculo?: string | null;
}

// --- predictive-maintenance-service ---

export type TipoAlerta = "CAMBIO_ACEITE" | "REVISION_GENERAL";
export type EstadoAlerta = "ACTIVA" | "RESUELTA";

export interface TipoMantenimientoInfo {
  nombre: string;
  descripcion: string;
  recomendacion: string;
  prioridad: "BAJA" | "MEDIA" | "ALTA";
  intervalo_km: number;
  intervalo_horas: number;
}

export interface AlertaMantenimiento {
  id: string;
  vehiculo_id: string;
  tipo: TipoAlerta;
  tipo_info: TipoMantenimientoInfo;
  estado: EstadoAlerta;
  kilometraje_km: number;
  horas_motor: number;
  generada_en: string;
  resuelta_en: string | null;
}

export interface IngestaConAlertas {
  kilometraje_km: number;
  horas_motor: number;
  alertas_generadas: AlertaMantenimiento[];
}

// --- navigation-integration-service ---

export interface Coordenada {
  latitud: number;
  longitud: number;
}

export interface RutaCalculada {
  origen: Coordenada;
  destino: Coordenada;
  distancia_km: number;
  duracion_min: number;
  puntos: Coordenada[];
}

// --- route-optimization-service: plan con paradas (Composite) ---

export interface ComponentePlan {
  tipo: "tramo" | "trayecto";
  nombre: string;
  distancia_km: number;
  cantidad_tramos: number;
  hijos: ComponentePlan[];
}

export interface PasoHojaRuta {
  orden: number;
  trayecto: string;
  origen: string;
  destino: string;
  distancia_km: number;
  acumulado_km: number;
  restante_km: number;
}

export interface EstimacionTrayecto {
  nombre: string;
  distancia_km: number;
  tiempo_horas: number;
  combustible_litros: number;
  costo: number;
}

export interface EstimacionViaje {
  velocidad_kmh: number;
  consumo_l_100km: number;
  precio_litro: number;
  tiempo_horas: number;
  combustible_litros: number;
  costo_combustible: number;
  por_trayecto: EstimacionTrayecto[];
}

export interface PlanRuta {
  criterio: string;
  distancia_km: number;
  cantidad_tramos: number;
  profundidad_arbol: number;
  paradas: string[];
  nodos: string[];
  estructura: ComponentePlan;
  // Iterator: hoja de ruta paso a paso
  hoja_de_ruta: PasoHojaRuta[];
  // Visitor: estimacion de tiempo y combustible, y el tramo mas largo
  estimacion: EstimacionViaje;
  tramo_mas_largo: { origen: string; destino: string; distancia_km: number } | null;
}

// --- route-optimization-service: estrategias (Strategy) ---

export interface Estrategia {
  clave: string;
  titulo: string;
  descripcion: string;
}

export interface EstrategiasDisponibles {
  rutas: Estrategia[];
  vehiculos: Estrategia[];
}

export interface ResultadoEstrategia {
  clave: string;
  titulo: string;
  descripcion: string;
  distancia_km: number;
  cantidad_tramos: number;
  recorrido: string[];
  mas_corta: boolean;
  menos_tramos: boolean;
}

export interface ComparacionRutas {
  origen: string;
  destino: string;
  resultados: ResultadoEstrategia[];
}

// --- fleet-management-service: ficha tecnica (Memento) y operaciones (Command) ---

export interface FichaHistorial {
  tipo: TipoVehiculo;
  capacidad_kg: number;
  motivo: string;
  guardado_en: string;
}

export interface OperacionAsignacion {
  id: string;
  tipo: "ASIGNAR_CONDUCTOR" | "DESASIGNAR_CONDUCTOR";
  descripcion: string;
  vehiculo_id: string;
  conductor_id: string | null;
  ejecutada_en: string;
  deshecha: boolean;
  reversible: boolean;
}

export interface OperacionesAsignacion {
  pendientes_de_deshacer: number;
  operaciones: OperacionAsignacion[];
}

export interface ResultadoDeshacer {
  operacion: OperacionAsignacion;
  vehiculo: Vehiculo;
}

// --- vehicle-tracking-service: observadores (Observer) ---

export interface AlertaVelocidad {
  vehiculo_id: string;
  velocidad_kmh: number;
  limite_kmh: number;
  latitud: number;
  longitud: number;
  timestamp: string;
}

export interface AlertasVelocidad {
  limite_kmh: number;
  total: number;
  vehiculos_en_exceso: number;
  alertas: AlertaVelocidad[];
}

export interface EstadisticasTelemetria {
  lecturas_recibidas: number;
  vehiculos_reportando: number;
  en_movimiento: number;
  detenidos: number;
}

// --- predictive-maintenance-service: reglas personalizadas (Interpreter + Template Method) ---

export interface NodoArbolRegla {
  nodo: string;
  resultado: number | boolean;
  hijos: NodoArbolRegla[];
}

export interface EvaluacionRegla {
  expresion: string;
  cumple: boolean;
  motivo: string;
  variables: Record<string, number>;
  arbol: NodoArbolRegla;
  regla_estandar: { nombre: string; cumple: boolean; motivo: string };
}

// --- api-gateway: resumen operativo (Facade) ---

export interface ResumenOperativo {
  flota: {
    disponible: boolean;
    total_vehiculos: number;
    vehiculos_por_estado: Record<string, number>;
    total_conductores: number;
    conductores_disponibles: number;
  };
  rutas: { disponible: boolean; rutas_activas: number; distancia_total_km: number };
  mantenimiento: { disponible: boolean; alertas_activas: number; vehiculos_con_alertas: number };
  tracking: { disponible: boolean; en_movimiento: number; detenidos: number; sin_telemetria: number };
  llamadas_internas: number;
  generado_en: string;
}

// --- fleet-management-service: estado de la mensajeria (Proxy) ---

export interface EstadoEventos {
  conectado: boolean;
  pendientes: number;
  publicados: number;
  descartados: number;
}
