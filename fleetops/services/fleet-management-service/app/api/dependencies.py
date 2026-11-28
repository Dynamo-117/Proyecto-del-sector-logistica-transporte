from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.comandos.comandos import InvocadorOperaciones, ReceptorAsignaciones
from app.application.mediador.mediador_flota import (
    GestorConductores,
    GestorVehiculos,
    crear_mediador_flota,
)
from app.application.memento.historial_ficha import HistorialFichaTecnica
from app.application.ports.events import EventPublisher
from app.application.ports.repositories import (
    ConductorRepository,
    UsuarioRepository,
    VehiculoRepository,
)
from app.application.use_cases.asignacion_use_cases import (
    AsignarConductorAVehiculo,
    DesasignarConductorDeVehiculo,
)
from app.application.use_cases.auth_use_cases import AutenticarUsuario, ObtenerUsuarioAutenticado
from app.application.use_cases.conductor_use_cases import (
    ActualizarConductor,
    CrearConductor,
    EliminarConductor,
    ListarConductores,
    ObtenerConductor,
)
from app.application.use_cases.ficha_use_cases import ListarHistorialFicha, RestaurarFichaTecnica
from app.application.use_cases.vehiculo_use_cases import (
    ActualizarVehiculo,
    CrearVehiculo,
    EliminarVehiculo,
    ListarVehiculos,
    ObtenerVehiculo,
)
from app.core.config import get_settings
from app.infrastructure.db.repositorio_factory import (
    RepositorioFactory,
    SqlAlchemyRepositorioFactory,
)
from app.infrastructure.db.session import get_db_session
from app.infrastructure.security.jwt_token_service import JWTTokenService
from app.infrastructure.security.password_hasher import BcryptPasswordHasher

DbSession = Annotated[AsyncSession, Depends(get_db_session)]


def get_event_publisher(request: Request) -> EventPublisher:
    return request.app.state.event_publisher


Publisher = Annotated[EventPublisher, Depends(get_event_publisher)]


def get_repositorio_factory() -> RepositorioFactory:
    return SqlAlchemyRepositorioFactory()


RepositorioFactoryDep = Annotated[RepositorioFactory, Depends(get_repositorio_factory)]


def get_vehiculo_repo(session: DbSession, factory: RepositorioFactoryDep) -> VehiculoRepository:
    return factory.crear_vehiculo_repo(session)


def get_conductor_repo(session: DbSession, factory: RepositorioFactoryDep) -> ConductorRepository:
    return factory.crear_conductor_repo(session)


VehiculoRepo = Annotated[VehiculoRepository, Depends(get_vehiculo_repo)]
ConductorRepo = Annotated[ConductorRepository, Depends(get_conductor_repo)]


def get_crear_vehiculo(repo: VehiculoRepo, publisher: Publisher) -> CrearVehiculo:
    return CrearVehiculo(repo, publisher)


def get_obtener_vehiculo(repo: VehiculoRepo) -> ObtenerVehiculo:
    return ObtenerVehiculo(repo)


def get_listar_vehiculos(repo: VehiculoRepo) -> ListarVehiculos:
    return ListarVehiculos(repo)


def get_historial_fichas(request: Request) -> HistorialFichaTecnica:
    """El cuidador del Memento; se crea la primera vez que se necesita."""
    if not hasattr(request.app.state, "historial_fichas"):
        request.app.state.historial_fichas = HistorialFichaTecnica()
    return request.app.state.historial_fichas


HistorialFichas = Annotated[HistorialFichaTecnica, Depends(get_historial_fichas)]


def get_invocador(request: Request) -> InvocadorOperaciones:
    """El invocador del Command; se crea la primera vez que se necesita."""
    if not hasattr(request.app.state, "invocador_operaciones"):
        request.app.state.invocador_operaciones = InvocadorOperaciones()
    return request.app.state.invocador_operaciones


Invocador = Annotated[InvocadorOperaciones, Depends(get_invocador)]


def get_gestores(
    vehiculo_repo: VehiculoRepo, conductor_repo: ConductorRepo, publisher: Publisher
) -> tuple[GestorVehiculos, GestorConductores]:
    """Los dos colegas del Mediator, ya conectados al mediador."""
    _, vehiculos, conductores = crear_mediador_flota(vehiculo_repo, conductor_repo, publisher)
    return vehiculos, conductores


Gestores = Annotated[tuple[GestorVehiculos, GestorConductores], Depends(get_gestores)]


def get_actualizar_vehiculo(
    repo: VehiculoRepo, publisher: Publisher, gestores: Gestores, historial: HistorialFichas
) -> ActualizarVehiculo:
    return ActualizarVehiculo(repo, publisher, gestores[0], historial)


def get_eliminar_vehiculo(
    repo: VehiculoRepo, publisher: Publisher, gestores: Gestores, historial: HistorialFichas
) -> EliminarVehiculo:
    return EliminarVehiculo(repo, publisher, gestores[0], historial)


def get_crear_conductor(repo: ConductorRepo) -> CrearConductor:
    return CrearConductor(repo)


def get_obtener_conductor(repo: ConductorRepo) -> ObtenerConductor:
    return ObtenerConductor(repo)


def get_listar_conductores(repo: ConductorRepo) -> ListarConductores:
    return ListarConductores(repo)


def get_actualizar_conductor(repo: ConductorRepo, gestores: Gestores) -> ActualizarConductor:
    return ActualizarConductor(repo, gestores[1])


def get_eliminar_conductor(repo: ConductorRepo, gestores: Gestores) -> EliminarConductor:
    return EliminarConductor(repo, gestores[1])


def get_asignar_conductor(
    vehiculo_repo: VehiculoRepo, conductor_repo: ConductorRepo, publisher: Publisher
) -> AsignarConductorAVehiculo:
    return AsignarConductorAVehiculo(vehiculo_repo, conductor_repo, publisher)


def get_desasignar_conductor(
    vehiculo_repo: VehiculoRepo, conductor_repo: ConductorRepo, publisher: Publisher
) -> DesasignarConductorDeVehiculo:
    return DesasignarConductorDeVehiculo(vehiculo_repo, conductor_repo, publisher)


def get_listar_historial_ficha(
    repo: VehiculoRepo, historial: HistorialFichas
) -> ListarHistorialFicha:
    return ListarHistorialFicha(repo, historial)


def get_restaurar_ficha(
    repo: VehiculoRepo, publisher: Publisher, historial: HistorialFichas
) -> RestaurarFichaTecnica:
    return RestaurarFichaTecnica(repo, publisher, historial)


def get_receptor_asignaciones(
    vehiculo_repo: VehiculoRepo, conductor_repo: ConductorRepo, publisher: Publisher
) -> ReceptorAsignaciones:
    return ReceptorAsignaciones(
        vehiculo_repo,
        AsignarConductorAVehiculo(vehiculo_repo, conductor_repo, publisher),
        DesasignarConductorDeVehiculo(vehiculo_repo, conductor_repo, publisher),
    )


def get_usuario_repo(session: DbSession, factory: RepositorioFactoryDep) -> UsuarioRepository:
    return factory.crear_usuario_repo(session)


UsuarioRepo = Annotated[UsuarioRepository, Depends(get_usuario_repo)]


def get_password_hasher() -> BcryptPasswordHasher:
    return BcryptPasswordHasher()


PasswordHasherDep = Annotated[BcryptPasswordHasher, Depends(get_password_hasher)]


def get_token_service() -> JWTTokenService:
    settings = get_settings()
    return JWTTokenService(
        settings.jwt_secret_key, settings.jwt_algorithm, settings.jwt_expire_minutos
    )


TokenServiceDep = Annotated[JWTTokenService, Depends(get_token_service)]


def get_autenticar_usuario(
    repo: UsuarioRepo, hasher: PasswordHasherDep, tokens: TokenServiceDep
) -> AutenticarUsuario:
    return AutenticarUsuario(repo, hasher, tokens)


def get_obtener_usuario_autenticado(
    repo: UsuarioRepo, tokens: TokenServiceDep
) -> ObtenerUsuarioAutenticado:
    return ObtenerUsuarioAutenticado(repo, tokens)
