from uuid import uuid4


async def _lectura(client, vehiculo_id, km, horas):
    respuesta = await client.post(
        "/lecturas",
        json={"vehiculo_id": str(vehiculo_id), "kilometraje_km": km, "horas_motor": horas},
    )
    assert respuesta.status_code == 201


async def test_evaluar_regla_devuelve_resultado_arbol_y_regla_estandar(client, vehiculo_conocido):
    await _lectura(client, vehiculo_conocido, 8_500, 120)

    respuesta = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla",
        json={"expresion": "km_desde_servicio >= 8000 y horas_desde_servicio > 100"},
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["cumple"] is True
    assert cuerpo["expresion"] == "km_desde_servicio >= 8000 Y horas_desde_servicio > 100"
    assert cuerpo["variables"]["km_desde_servicio"] == 8_500
    assert cuerpo["arbol"]["nodo"] == "Y"
    assert [h["resultado"] for h in cuerpo["arbol"]["hijos"]] == [True, True]
    # la regla estandar del tipo (Flyweight aporta el nombre) todavia no se cumple
    assert cuerpo["regla_estandar"] == {
        "nombre": "Cambio de aceite",
        "cumple": False,
        "motivo": "Aun no: faltan 1500 km o 180 h para el umbral",
    }


async def test_evaluar_regla_no_genera_alertas(client, vehiculo_conocido):
    await _lectura(client, vehiculo_conocido, 500, 10)

    await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla", json={"expresion": "km >= 100"}
    )
    alertas = await client.get(f"/vehiculos/{vehiculo_conocido}/alertas")

    assert alertas.json() == []


async def test_evaluar_regla_con_otro_tipo_cambia_la_regla_estandar(client, vehiculo_conocido):
    await _lectura(client, vehiculo_conocido, 15_000, 100)

    respuesta = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla",
        json={"expresion": "km > 0", "tipo": "REVISION_GENERAL"},
    )

    assert respuesta.json()["regla_estandar"]["nombre"] == "Revision general"
    assert respuesta.json()["regla_estandar"]["cumple"] is False  # 15 000 < 20 000


async def test_regla_mal_escrita_devuelve_422_con_mensaje_claro(client, vehiculo_conocido):
    respuesta = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla", json={"expresion": "velocidad > 3"}
    )

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "EXPRESION_INVALIDA"
    assert "Variable desconocida" in respuesta.json()["mensaje"]


async def test_vehiculo_desconocido_devuelve_404(client):
    respuesta = await client.post(
        f"/vehiculos/{uuid4()}/evaluar-regla", json={"expresion": "km > 1"}
    )

    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "VEHICULO_DESCONOCIDO"


async def test_vehiculo_sin_lecturas_devuelve_404(client, vehiculo_conocido):
    respuesta = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla", json={"expresion": "km > 1"}
    )

    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "SIN_LECTURAS"


async def test_expresion_vacia_o_demasiado_larga_se_rechaza(client, vehiculo_conocido):
    vacia = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla", json={"expresion": ""}
    )
    larga = await client.post(
        f"/vehiculos/{vehiculo_conocido}/evaluar-regla", json={"expresion": "km > 1 " * 200}
    )

    assert vacia.status_code == 422
    assert larga.status_code == 422
