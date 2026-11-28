"""Prueba integral de FleetOps contra el sistema real (gateway :8080).

Recorre, a traves del gateway y con los 6 microservicios comunicandose por RabbitMQ, los 11 patrones
de comportamiento (semanas 12 a 15) y comprueba que los patrones anteriores siguen funcionando.
Crea un vehiculo y un conductor de prueba y los elimina al terminar.

Requisitos: el sistema levantado (ver scripts/iniciar_fleetops.ps1) y el paquete httpx
(esta en el entorno virtual de cualquier servicio).
Uso (desde la carpeta fleetops): services/fleet-management-service/.venv/Scripts/python.exe scripts/prueba_integral.py
"""

import asyncio
import json
import sys
import time
import uuid

import httpx

BASE = "http://localhost:8080"
SUF = uuid.uuid4().hex[:5].upper()
fallos: list[str] = []


def ok(condicion: bool, texto: str) -> None:
    print(("  OK  " if condicion else "  FALLA ") + texto)
    if not condicion:
        fallos.append(texto)


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:
        # ---------------- login
        r = await c.post("/fleet/auth/login", json={"email": "admin@fleetops.com", "password": "Admin123!"})
        admin = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = await c.post("/fleet/auth/login", json={"email": "operador@fleetops.com", "password": "Operador123!"})
        oper = {"Authorization": f"Bearer {r.json()['access_token']}"}
        ok(True, "login admin y operador")

        # ---------------- Chain of Responsibility (gateway)
        print("\n[Chain of Responsibility] cadena del gateway")
        ok((await c.get("/fleet/vehiculos")).status_code == 401, "sin token -> 401")
        ok((await c.get("/fleet/vehiculos", headers={"Authorization": "Bearer x"})).status_code == 401, "token falso -> 401")
        ok((await c.get("/health")).status_code == 200, "/health publico")
        fake = "11111111-1111-1111-1111-111111111111"
        ok((await c.patch(f"/fleet/vehiculos/{fake}", headers=oper, json={"estado": "INACTIVO"})).status_code == 403, "operador PATCH -> 403")
        ok((await c.post(f"/fleet/vehiculos/{fake}/restaurar", headers=oper)).status_code == 403, "operador restaurar -> 403")
        ok((await c.post("/fleet/operaciones/deshacer", headers=oper)).status_code in (200, 409), "operador puede usar deshacer (no 403)")

        # ---------------- datos
        v = (await c.post("/fleet/vehiculos", headers=admin, json={"placa": f"E2E{SUF}", "tipo": "CAMION", "capacidad_kg": 1000})).json()
        d = (await c.post("/fleet/conductores", headers=admin, json={"nombre": f"E2E {SUF}", "licencia": f"LIC-E2E-{SUF}"})).json()
        ruta_v = f"/fleet/vehiculos/{v['id']}"
        ok(v["transiciones_permitidas"] == ["INACTIVO", "MANTENIMIENTO"], "State: transiciones_permitidas en la respuesta")
        await asyncio.sleep(3)  # los demas servicios reciben vehiculo.creado por RabbitMQ

        # ---------------- Command
        print("\n[Command] operaciones con deshacer")
        r = await c.post(f"{ruta_v}/asignar-conductor", headers=oper, json={"conductor_id": d["id"]})
        ok(r.status_code == 200 and r.json()["estado"] == "EN_RUTA", "asignar conductor (operador)")
        ops = (await c.get("/fleet/operaciones", headers=oper)).json()
        ok(ops["operaciones"] and ops["operaciones"][0]["tipo"] == "ASIGNAR_CONDUCTOR", "la asignacion quedo en el historial")
        r = await c.post("/fleet/operaciones/deshacer", headers=oper)
        ok(r.status_code == 200 and r.json()["vehiculo"]["conductor_id"] is None, "deshacer libera al conductor")
        dd = (await c.get(f"/fleet/conductores/{d['id']}", headers=oper)).json()
        ok(dd["estado"] == "DISPONIBLE", "el conductor volvio a DISPONIBLE")
        r = await c.post("/fleet/operaciones/deshacer", headers=oper)
        ok(r.status_code in (200, 409), "deshacer de nuevo responde de forma controlada")

        # ---------------- State + Mediator + orden de eventos entre servicios
        print("\n[State + Mediator] y consistencia con route-optimization por eventos")
        await c.post(f"{ruta_v}/asignar-conductor", headers=oper, json={"conductor_id": d["id"]})
        r = await c.patch(ruta_v, headers=admin, json={"estado": "MANTENIMIENTO"})
        ok(r.status_code == 200 and r.json()["conductor_id"] is None, "vehiculo a MANTENIMIENTO -> sin conductor")
        dd = (await c.get(f"/fleet/conductores/{d['id']}", headers=oper)).json()
        ok(dd["estado"] == "DISPONIBLE", "Mediator: el conductor quedo libre")
        r = await c.patch(ruta_v, headers=admin, json={"estado": "EN_RUTA"})
        ok(r.status_code == 409 and r.json()["codigo"] == "TRANSICION_ESTADO_INVALIDA", "State: no se puede pasar a EN_RUTA a mano")
        await asyncio.sleep(3)  # eventos hacia route-optimization
        nodos = (await c.get("/routing/nodos", headers=oper)).json()
        por_nombre = {n["nombre"]: n for n in nodos}
        if "Tunja" in por_nombre and "Bucaramanga" in por_nombre:
            carga = {"origen_nodo_id": por_nombre["Tunja"]["id"], "destino_nodo_id": por_nombre["Bucaramanga"]["id"], "peso_kg": 900, "volumen_m3": 1}
            r = await c.post("/routing/cargas", headers=oper, json=carga)
            if r.status_code == 201:
                ok(r.json()["vehiculo_id"] != v["id"], "el vehiculo en MANTENIMIENTO no se elige para cargas (orden de eventos correcto)")
                print("      (se asigno a otro vehiculo de la flota: " + str(r.json().get("vehiculo_placa")) + ")")
            else:
                ok(r.json()["codigo"] == "SIN_VEHICULO_DISPONIBLE", "sin otro vehiculo disponible: 409 SIN_VEHICULO_DISPONIBLE (no usa el de mantenimiento)")
        else:
            print("      (omitido: faltan los nodos Tunja/Bucaramanga)")
        r = await c.patch(ruta_v, headers=admin, json={"estado": "DISPONIBLE"})
        ok(r.status_code == 200 and r.json()["estado"] == "DISPONIBLE", "reactivado a DISPONIBLE")

        # mediador desde el lado del conductor
        await c.post(f"{ruta_v}/asignar-conductor", headers=oper, json={"conductor_id": d["id"]})
        r = await c.patch(f"/fleet/conductores/{d['id']}", headers=admin, json={"estado": "INACTIVO"})
        ok(r.status_code == 200 and r.json()["estado"] == "INACTIVO", "conductor a INACTIVO")
        vv = (await c.get(ruta_v, headers=oper)).json()
        ok(vv["conductor_id"] is None and vv["estado"] == "DISPONIBLE", "Mediator: el vehiculo quedo libre")
        await c.patch(f"/fleet/conductores/{d['id']}", headers=admin, json={"estado": "DISPONIBLE"})

        # ---------------- Memento
        print("\n[Memento] ficha tecnica")
        await c.patch(ruta_v, headers=admin, json={"capacidad_kg": 1500})
        await c.patch(ruta_v, headers=admin, json={"tipo": "FURGON", "capacidad_kg": 2000})
        hist = (await c.get(f"{ruta_v}/historial", headers=oper)).json()
        ok([h["capacidad_kg"] for h in hist] == [1500, 1000], "historial con las dos versiones anteriores")
        r = await c.post(f"{ruta_v}/restaurar", headers=admin)
        ok(r.json()["capacidad_kg"] == 1500 and r.json()["tipo"] == "CAMION", "restaurar -> version anterior")
        r = await c.post(f"{ruta_v}/restaurar", headers=admin)
        ok(r.json()["capacidad_kg"] == 1000, "restaurar de nuevo -> ficha original")
        ok((await c.post(f"{ruta_v}/restaurar", headers=admin)).status_code == 409, "sin mas versiones -> 409")

        # ---------------- Observer (tracking)
        print("\n[Observer] tracking")
        pid = v["id"]
        antes = (await c.get("/tracking/estadisticas", headers=oper)).json()["lecturas_recibidas"]
        for velocidad in (60, 125, 130, 40):
            r = await c.post("/tracking/telemetria", headers=oper, json={"vehiculo_id": pid, "latitud": 4.7, "longitud": -74.0, "velocidad_kmh": velocidad})
            if r.status_code != 201:
                print("      telemetria:", r.status_code, r.text[:120])
        est = (await c.get("/tracking/estadisticas", headers=oper)).json()
        ok(est["lecturas_recibidas"] == antes + 4, f"estadisticas: +4 lecturas ({antes} -> {est['lecturas_recibidas']})")
        al = (await c.get("/tracking/alertas-velocidad?limit=5", headers=oper)).json()
        ok(any(a["vehiculo_id"] == pid and a["velocidad_kmh"] == 125 for a in al["alertas"]), "una alerta por episodio de exceso (125 km/h)")
        # SSE a traves del gateway sigue funcionando con el sujeto
        recibido = []

        async def escuchar():
            async with c.stream("GET", f"/tracking/vehiculos/{pid}/eventos", headers=oper, timeout=20) as s:
                async for linea in s.aiter_lines():
                    if linea.startswith("data:"):
                        recibido.append(json.loads(linea[5:]))
                        return

        tarea = asyncio.create_task(escuchar())
        await asyncio.sleep(1.5)
        await c.post("/tracking/telemetria", headers=oper, json={"vehiculo_id": pid, "latitud": 4.71, "longitud": -74.01, "velocidad_kmh": 77})
        try:
            await asyncio.wait_for(tarea, timeout=8)
        except TimeoutError:
            tarea.cancel()
        ok(bool(recibido) and recibido[0]["velocidad_kmh"] == 77, "el stream SSE (observador SSE) entrega la lectura por el gateway")

        # ---------------- Interpreter + Template Method
        print("\n[Interpreter + Template Method] mantenimiento")
        await c.post("/maintenance/lecturas", headers=oper, json={"vehiculo_id": pid, "kilometraje_km": 8500, "horas_motor": 120})
        r = await c.post(f"/maintenance/vehiculos/{pid}/evaluar-regla", headers=oper, json={"expresion": "km_desde_servicio >= 8000 y horas_desde_servicio > 100"})
        j = r.json()
        ok(r.status_code == 200 and j["cumple"] is True and j["arbol"]["nodo"] == "Y", "regla personalizada interpretada (SE CUMPLE)")
        ok(j["regla_estandar"]["nombre"] == "Cambio de aceite" and j["regla_estandar"]["cumple"] is False, "regla estandar evaluada con el mismo esqueleto (no cumple)")
        r = await c.post(f"/maintenance/vehiculos/{pid}/evaluar-regla", headers=oper, json={"expresion": "velocidad > 3"})
        ok(r.status_code == 422 and r.json()["codigo"] == "EXPRESION_INVALIDA", "regla mal escrita -> 422")
        al = (await c.get(f"/maintenance/vehiculos/{pid}/alertas", headers=oper)).json()
        ok(all(a["tipo"] in ("CAMBIO_ACEITE", "REVISION_GENERAL") for a in al) and len(al) == 0, "evaluar regla no genero alertas (8 500 km < umbrales)")

        # ---------------- Strategy + Iterator + Visitor (routing)
        print("\n[Strategy + Iterator + Visitor] routing")
        est = (await c.get("/routing/estrategias", headers=oper)).json()
        ok([e["clave"] for e in est["rutas"]] == ["distancia", "menos_tramos"], "estrategias disponibles")
        if "Tunja" in por_nombre and "Bucaramanga" in por_nombre and "Bogota" in por_nombre:
            ids = [por_nombre[n]["id"] for n in ("Bogota", "Tunja", "Bucaramanga")]
            r = await c.post("/routing/comparaciones", headers=oper, json={"origen_nodo_id": ids[0], "destino_nodo_id": ids[2]})
            ok(r.status_code == 200 and len(r.json()["resultados"]) == 2, "comparacion de estrategias")
            r = await c.post("/routing/planes", headers=oper, json={"paradas": ids})
            p = r.json()
            ok(r.status_code == 200 and len(p["hoja_de_ruta"]) == p["cantidad_tramos"], "plan: hoja de ruta (Iterator) con un paso por tramo")
            ok(p["hoja_de_ruta"][-1]["restante_km"] == 0 and p["estimacion"]["costo_combustible"] > 0, "plan: estimacion (Visitor) con costo")
            r = await c.post("/routing/planes?x=1", headers=oper, json={"paradas": ids, "criterio": "menos_tramos"})
            ok(r.status_code == 200 and r.json()["criterio"] == "menos_tramos", "plan con criterio menos_tramos")
        else:
            print("      (omitido: faltan nodos Bogota/Tunja/Bucaramanga)")

        # ---------------- patrones anteriores siguen funcionando
        print("\n[Patrones anteriores] siguen funcionando")
        r = await c.get("/resumen", headers=oper)
        ok(r.status_code == 200 and r.json()["llamadas_internas"] >= 3, "Facade: GET /resumen")
        r = await c.get("/fleet/eventos/estado", headers=oper)
        ok(r.status_code == 200 and r.json()["conectado"] is True, "Proxy: RabbitMQ conectado")
        r = await c.get("/fleet/reportes/vehiculos?formato=csv", headers=oper)
        ok(r.status_code == 200 and "placa" in r.text.lower(), "Bridge: reporte CSV de vehiculos")
        r = await c.get(f"/maintenance/vehiculos/{pid}/alertas", headers=oper)
        ok(r.status_code == 200, "Flyweight: alertas con tipo_info")

        # ---------------- Mediator: eliminaciones coordinadas
        print(chr(10) + "[Mediator] eliminar con relacion activa")
        v2 = (await c.post("/fleet/vehiculos", headers=admin, json={"placa": f"EL1{SUF}", "tipo": "VAN", "capacidad_kg": 500})).json()
        d2 = (await c.post("/fleet/conductores", headers=admin, json={"nombre": f"E2E2 {SUF}", "licencia": f"LIC-E2E2-{SUF}"})).json()
        await c.post(f"/fleet/vehiculos/{v2['id']}/asignar-conductor", headers=oper, json={"conductor_id": d2["id"]})
        ok((await c.delete(f"/fleet/vehiculos/{v2['id']}", headers=admin)).status_code == 204, "eliminar un vehiculo que tiene conductor")
        dd = (await c.get(f"/fleet/conductores/{d2['id']}", headers=oper)).json()
        ok(dd["estado"] == "DISPONIBLE", "el conductor no queda ASIGNADO para siempre")
        v3 = (await c.post("/fleet/vehiculos", headers=admin, json={"placa": f"EL2{SUF}", "tipo": "VAN", "capacidad_kg": 500})).json()
        await c.post(f"/fleet/vehiculos/{v3['id']}/asignar-conductor", headers=oper, json={"conductor_id": d2["id"]})
        ok((await c.delete(f"/fleet/conductores/{d2['id']}", headers=admin)).status_code == 204, "eliminar un conductor que tiene vehiculo")
        vv = (await c.get(f"/fleet/vehiculos/{v3['id']}", headers=oper)).json()
        ok(vv["estado"] == "DISPONIBLE" and vv["conductor_id"] is None, "el vehiculo no queda EN_RUTA sin conductor")
        await c.delete(f"/fleet/vehiculos/{v3['id']}", headers=admin)

        # ---------------- limpieza
        await c.delete(ruta_v, headers=admin)
        await c.delete(f"/fleet/conductores/{d['id']}", headers=admin)

    print("\nRESULTADO:", "TODO OK" if not fallos else f"{len(fallos)} FALLA(S): {fallos}")
    sys.exit(1 if fallos else 0)


asyncio.run(main())
