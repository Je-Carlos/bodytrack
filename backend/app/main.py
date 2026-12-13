import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from .api import router
from .collector import Collector, DeviceRoute
from .config import Settings, get_settings
from .store import Store

logger = logging.getLogger(__name__)


def _initial_routes(store: Store, settings: Settings) -> list[DeviceRoute]:
    routes = [
        DeviceRoute(
            address=r["address"],
            profile_id=r["profile_id"],
            device_id=r["device_id"],
            protocol=r["protocol"],
            service_uuid=r["service_uuid"],
        )
        for r in store.list_device_routes()
    ]
    if routes or not settings.ble_device_address:
        return routes
    # Legado Fase 2: endereço só por env, sem dispositivo no banco. Persiste
    # como a balança do primeiro admin para o roteamento por dono valer já.
    admin = next((u for u in store.list_users() if u["role"] == "admin"), None)
    if admin is None:
        return routes
    profile_id = store.ensure_profile(admin["id"])
    device = store.create_device(
        profile_id, ble_address=settings.ble_device_address, enabled=True
    )
    return [
        DeviceRoute(
            address=device["ble_address"],
            profile_id=profile_id,
            device_id=device["id"],
            protocol=device["protocol"],
            service_uuid=device["service_uuid"],
        )
    ]


def routes_from_store(store: Store) -> list[DeviceRoute]:
    return [
        DeviceRoute(
            address=r["address"],
            profile_id=r["profile_id"],
            device_id=r["device_id"],
            protocol=r["protocol"],
            service_uuid=r["service_uuid"],
        )
        for r in store.list_device_routes()
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    store: Store | None = Store(
        settings.db_path,
        default_timezone=settings.timezone_default,
        enable_wu_experimental=settings.enable_wu_experimental,
    )
    try:
        store.migrate()
    except Exception:
        logger.exception("falha ao migrar o banco; endpoints de dados retornam 503")
        store = None
    app.state.store = store

    routes: list[DeviceRoute] = []
    if store is not None:
        try:
            routes = _initial_routes(store, settings)
        except Exception:
            logger.exception("falha ao carregar rotas de dispositivos")

    def _sink(session, route: DeviceRoute) -> None:
        current = app.state.store
        if current is None:
            return
        profile = current.get_profile_by_id(route.profile_id)
        tz_name = (profile or {}).get("timezone") or settings.timezone_default
        current.insert_session(
            session,
            profile_id=route.profile_id,
            device_id=route.device_id,
            timezone_name=tz_name,
        )

    collector = Collector(
        routes=routes,
        timeout_s=settings.session_timeout_s,
        dedup_window_s=settings.dedup_window_s,
        # Modo teste explícito nunca escaneia de verdade.
        enabled=not settings.test_mode,
        on_session=_sink,
    )
    app.state.collector = collector
    await collector.start()
    try:
        yield
    finally:
        await collector.stop()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="BodyTrack", version=settings.version, lifespan=lifespan)
    app.state.settings = settings
    app.include_router(router, prefix="/api/v1")
    app.state.collector = None
    app.state.store = None
    # Build do frontend na mesma origem (FastAPI >= 0.138). Rotas de baixa
    # prioridade: nunca interceptam /api. Sem dist, a API segue viva e só
    # a UI retorna 404 — rode `npm run build` antes de subir em produção.
    static_dir = Path(settings.static_dir)
    if static_dir.is_dir():
        app.frontend("/", directory=str(static_dir), fallback="index.html")
    return app


app = create_app()
