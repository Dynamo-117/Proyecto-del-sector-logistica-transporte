from uuid import uuid4

import pytest_asyncio


async def _vehiculo(client, placa="PAT001", tipo="CAMION", capacidad=1000):
    respuesta = await client.post(
        "/vehiculos", json={"placa": placa, "tipo": tipo, "capacidad_kg": capacidad}
    )
    assert respuesta.status_code == 201
    return respuesta.json()


async def _conductor(client, licencia="LIC-PAT1"):
    respuesta = await client.post("/conductores", json={"nombre": "Ana", "licencia": licencia})
    assert respuesta.status_code == 201
    return respuesta.json()


async def _asignar(client, vehiculo, conductor):
    respuesta = await client.post(
        f"/vehiculos/{vehiculo['id']}/asignar-conductor", json={"conductor_id": conductor["id"]}
    )
    assert respuesta.status_code == 200
    return respuesta.json()


@pytest_asyncio.fixture
async def en_ruta(client):
    """Un vehiculo EN_RUTA con su conductor ASIGNADO."""
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await _asignar(client, vehiculo, conductor)
    return vehiculo, conductor


# ----------------------------------------------------------------------------- State
async def test_la_respuesta_indica_a_que_estados_se_puede_pasar(client):
    vehiculo = await _vehiculo(client)

    assert vehiculo["transiciones_permitidas"] == ["INACTIVO", "MANTENIMIENTO"]
    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert actual["transiciones_permitidas"] == ["INACTIVO", "MANTENIMIENTO"]


async def test_patch_con_una_transicion_invalida_devuelve_409_y_no_cambia_nada(client):
    vehiculo = await _vehiculo(client)
    await client.patch(f"/vehiculos/{vehiculo['id']}", json={"estado": "INACTIVO"})

    respuesta = await client.patch(
        f"/vehiculos/{vehiculo['id']}", json={"estado": "MANTENIMIENTO", "capacidad_kg": 9999}
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "TRANSICION_ESTADO_INVALIDA"
    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert (actual["estado"], actual["capacidad_kg"]) == ("INACTIVO", 1000)


async def test_no_se_puede_poner_un_vehiculo_en_ruta_a_mano(client):
    vehiculo = await _vehiculo(client)

    respuesta = await client.patch(f"/vehiculos/{vehiculo['id']}", json={"estado": "EN_RUTA"})

    assert respuesta.status_code == 409
    assert "DISPONIBLE" in respuesta.json()["mensaje"]


async def test_asignar_a_un_vehiculo_en_mantenimiento_devuelve_409(client):
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await client.patch(f"/vehiculos/{vehiculo['id']}", json={"estado": "MANTENIMIENTO"})

    respuesta = await client.post(
        f"/vehiculos/{vehiculo['id']}/asignar-conductor", json={"conductor_id": conductor["id"]}
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "VEHICULO_NO_DISPONIBLE"


# -------------------------------------------------------------------------- Mediator
async def test_vehiculo_en_ruta_que_pasa_a_mantenimiento_libera_a_su_conductor(
    client, en_ruta, fake_publisher
):
    vehiculo, conductor = en_ruta
    fake_publisher.eventos.clear()

    respuesta = await client.patch(f"/vehiculos/{vehiculo['id']}", json={"estado": "MANTENIMIENTO"})

    assert respuesta.status_code == 200
    assert respuesta.json()["conductor_id"] is None
    assert (await client.get(f"/conductores/{conductor['id']}")).json()["estado"] == "DISPONIBLE"
    assert [clave for clave, _ in fake_publisher.eventos] == [
        "vehiculo.conductor_desasignado",
        "vehiculo.actualizado",
    ]


async def test_conductor_que_pasa_a_inactivo_libera_su_vehiculo(client, en_ruta, fake_publisher):
    vehiculo, conductor = en_ruta
    fake_publisher.eventos.clear()

    respuesta = await client.patch(f"/conductores/{conductor['id']}", json={"estado": "INACTIVO"})

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "INACTIVO"
    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert (actual["estado"], actual["conductor_id"]) == ("DISPONIBLE", None)
    assert [clave for clave, _ in fake_publisher.eventos] == ["vehiculo.conductor_desasignado"]


async def test_cambiar_el_nombre_de_un_conductor_asignado_no_toca_el_vehiculo(client, en_ruta):
    vehiculo, conductor = en_ruta

    await client.patch(f"/conductores/{conductor['id']}", json={"nombre": "Ana Maria"})

    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert (actual["estado"], actual["conductor_id"]) == ("EN_RUTA", conductor["id"])


# --------------------------------------------------------------------------- Memento
async def test_editar_la_ficha_guarda_versiones_y_restaurar_las_deshace(client, fake_publisher):
    vehiculo = await _vehiculo(client)
    ruta = f"/vehiculos/{vehiculo['id']}"
    await client.patch(ruta, json={"capacidad_kg": 1500})
    await client.patch(ruta, json={"tipo": "FURGON", "capacidad_kg": 2000})

    historial = (await client.get(f"{ruta}/historial")).json()
    assert [(h["tipo"], h["capacidad_kg"]) for h in historial] == [
        ("CAMION", 1500),
        ("CAMION", 1000),
    ]
    assert historial[0]["motivo"]

    fake_publisher.eventos.clear()
    primero = await client.post(f"{ruta}/restaurar")
    assert primero.status_code == 200
    assert (primero.json()["tipo"], primero.json()["capacidad_kg"]) == ("CAMION", 1500)
    segundo = await client.post(f"{ruta}/restaurar")
    assert (segundo.json()["tipo"], segundo.json()["capacidad_kg"]) == ("CAMION", 1000)
    assert [clave for clave, _ in fake_publisher.eventos] == ["vehiculo.actualizado"] * 2
    assert (await client.get(f"{ruta}/historial")).json() == []


async def test_restaurar_sin_versiones_devuelve_409(client):
    vehiculo = await _vehiculo(client)

    respuesta = await client.post(f"/vehiculos/{vehiculo['id']}/restaurar")

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "SIN_HISTORIAL"


async def test_historial_y_restaurar_de_un_vehiculo_inexistente_devuelven_404(client):
    inexistente = uuid4()

    assert (await client.get(f"/vehiculos/{inexistente}/historial")).status_code == 404
    assert (await client.post(f"/vehiculos/{inexistente}/restaurar")).status_code == 404


async def test_restaurar_no_toca_el_estado_ni_el_conductor(client, en_ruta):
    vehiculo, conductor = en_ruta
    ruta = f"/vehiculos/{vehiculo['id']}"
    await client.patch(ruta, json={"capacidad_kg": 3000})

    restaurado = (await client.post(f"{ruta}/restaurar")).json()

    assert restaurado["capacidad_kg"] == 1000
    assert (restaurado["estado"], restaurado["conductor_id"]) == ("EN_RUTA", conductor["id"])


# ---------------------------------------------------------------------------- Command
async def test_las_asignaciones_quedan_en_el_historial_de_operaciones(client):
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await _asignar(client, vehiculo, conductor)
    await client.post(f"/vehiculos/{vehiculo['id']}/desasignar-conductor")

    cuerpo = (await client.get("/operaciones")).json()

    assert cuerpo["pendientes_de_deshacer"] == 2
    assert [o["tipo"] for o in cuerpo["operaciones"]] == [
        "DESASIGNAR_CONDUCTOR",
        "ASIGNAR_CONDUCTOR",
    ]
    assert all(o["vehiculo_id"] == vehiculo["id"] for o in cuerpo["operaciones"])
    assert all(o["deshecha"] is False for o in cuerpo["operaciones"])


async def test_deshacer_la_ultima_asignacion_libera_al_conductor(client):
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await _asignar(client, vehiculo, conductor)

    respuesta = await client.post("/operaciones/deshacer")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["operacion"]["deshecha"] is True
    assert cuerpo["vehiculo"]["conductor_id"] is None
    assert cuerpo["vehiculo"]["estado"] == "DISPONIBLE"
    assert (await client.get(f"/conductores/{conductor['id']}")).json()["estado"] == "DISPONIBLE"
    assert (await client.get("/operaciones")).json()["pendientes_de_deshacer"] == 0


async def test_deshacer_una_liberacion_vuelve_a_asignar(client):
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await _asignar(client, vehiculo, conductor)
    await client.post(f"/vehiculos/{vehiculo['id']}/desasignar-conductor")

    respuesta = await client.post("/operaciones/deshacer")

    assert respuesta.json()["vehiculo"]["conductor_id"] == conductor["id"]
    assert respuesta.json()["vehiculo"]["estado"] == "EN_RUTA"


async def test_deshacer_sin_operaciones_devuelve_409(client):
    respuesta = await client.post("/operaciones/deshacer")

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "SIN_OPERACIONES_PARA_DESHACER"


async def test_repetir_una_asignacion_no_agrega_otra_operacion(client):
    vehiculo, conductor = await _vehiculo(client), await _conductor(client)
    await _asignar(client, vehiculo, conductor)
    await _asignar(client, vehiculo, conductor)  # idempotente

    assert len((await client.get("/operaciones")).json()["operaciones"]) == 1


# ------------------------------------------------------------- los cuatro, trabajando juntos
async def test_deshacer_tras_un_mantenimiento_es_rechazado_porque_el_mediador_ya_libero(
    client, en_ruta
):
    vehiculo, _ = en_ruta
    await client.patch(f"/vehiculos/{vehiculo['id']}", json={"estado": "MANTENIMIENTO"})

    respuesta = await client.post("/operaciones/deshacer")

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "OPERACION_NO_REVERSIBLE"
    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert actual["estado"] == "MANTENIMIENTO"


async def test_ciclo_completo_asignar_mantenimiento_reactivar_y_reasignar(client, en_ruta):
    vehiculo, conductor = en_ruta
    ruta = f"/vehiculos/{vehiculo['id']}"

    await client.patch(ruta, json={"estado": "MANTENIMIENTO"})  # State + Mediator
    await client.patch(ruta, json={"capacidad_kg": 1800})  # Memento guarda 1000
    await client.patch(ruta, json={"estado": "DISPONIBLE"})  # State: vuelve a la operacion
    reasignado = await _asignar(client, vehiculo, conductor)  # Command

    assert reasignado["estado"] == "EN_RUTA" and reasignado["capacidad_kg"] == 1800
    restaurado = (await client.post(f"{ruta}/restaurar")).json()  # Memento
    assert restaurado["capacidad_kg"] == 1000
    assert restaurado["estado"] == "EN_RUTA"  # el memento no tocó la operacion
    assert len((await client.get("/operaciones")).json()["operaciones"]) == 2


async def test_deshacer_cuando_el_vehiculo_fue_eliminado_no_bloquea_las_operaciones_anteriores(
    client,
):
    v1, c1 = await _vehiculo(client, "ELI001"), await _conductor(client, "LIC-ELI1")
    v2, c2 = await _vehiculo(client, "ELI002"), await _conductor(client, "LIC-ELI2")
    await _asignar(client, v1, c1)
    await _asignar(client, v2, c2)
    await client.delete(f"/vehiculos/{v2['id']}")

    primero = await client.post("/operaciones/deshacer")
    segundo = await client.post("/operaciones/deshacer")

    assert primero.status_code == 409
    assert primero.json()["codigo"] == "OPERACION_NO_REVERSIBLE"
    assert segundo.status_code == 200  # la asignacion anterior si se pudo deshacer
    assert segundo.json()["vehiculo"]["id"] == v1["id"]
    operaciones = (await client.get("/operaciones")).json()["operaciones"]
    assert [o["reversible"] for o in operaciones] == [False, True]


async def test_eliminar_un_vehiculo_con_conductor_libera_al_conductor(
    client, en_ruta, fake_publisher
):
    vehiculo, conductor = en_ruta
    fake_publisher.eventos.clear()

    respuesta = await client.delete(f"/vehiculos/{vehiculo['id']}")

    assert respuesta.status_code == 204
    assert (await client.get(f"/conductores/{conductor['id']}")).json()["estado"] == "DISPONIBLE"
    assert [clave for clave, _ in fake_publisher.eventos] == [
        "vehiculo.conductor_desasignado",
        "vehiculo.actualizado",
    ]


async def test_eliminar_un_conductor_con_vehiculo_libera_el_vehiculo(client, en_ruta):
    vehiculo, conductor = en_ruta

    respuesta = await client.delete(f"/conductores/{conductor['id']}")

    assert respuesta.status_code == 204
    actual = (await client.get(f"/vehiculos/{vehiculo['id']}")).json()
    assert (actual["estado"], actual["conductor_id"]) == ("DISPONIBLE", None)
