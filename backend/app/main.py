import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from .api import router
from .collector import Collector
from .config import Settings, get_settings
from .store import Store

logger = logging.getLogger(__name__)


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

    # Endereço efetivo: banco (configurado pela API) tem prioridade sobre env.
    device_address = settings.ble_device_address
    device_enabled = True
    if store is not None:
        device_cfg = store.get_device()
        device_address = device_cfg["ble_address"] or device_address
        device_enabled = bool(device_cfg["enabled"])

    def _sink(session) -> None:
        current = app.state.store
        if current is None:
            return
        tz_name = current.get_profile()["timezone"] or settings.timezone_default
        current.insert_session(
            session, timezone_name=tz_name, device_address=device_address
        )

    collector = Collector(
        address=device_address,
        timeout_s=settings.session_timeout_s,
        dedup_window_s=settings.dedup_window_s,
        # Modo teste explícito nunca escaneia de verdade.
        enabled=not settings.test_mode and device_enabled,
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
