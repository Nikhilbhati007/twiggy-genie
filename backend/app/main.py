from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.commerce import router as commerce_router
from app.config import settings
from app.db.session import SessionLocal, get_db, init_db
from app.mcp.server import build_mcp_http_app, create_mcp_server


def create_app(session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    active_factory = session_factory or SessionLocal
    mcp_server = create_mcp_server(active_factory)
    mcp_app = build_mcp_http_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if session_factory is None:
            init_db()
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(title="Twiggy Genie API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if session_factory is not None:
        def _override_get_db():
            db = active_factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db

    app.include_router(auth_router)
    app.include_router(commerce_router)
    app.include_router(chat_router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    # Mount Streamable HTTP MCP server at /mcp
    app.mount("/", mcp_app)
    app.state.mcp_server = mcp_server
    app.state.session_factory = active_factory
    return app


app = create_app()
