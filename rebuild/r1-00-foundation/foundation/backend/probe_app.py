"""An in-memory FastAPI process probe, not the Yanshi production API."""
from fastapi import FastAPI
from foundation.backend.probe_policy import require_synthetic


def create_probe_app(mode: str = 'synthetic') -> FastAPI:
    require_synthetic(mode)
    app = FastAPI(title='R1-00 synthetic probe', docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/__probe__/health')
    def health():
        return {'environment': 'synthetic', 'process': 'available', 'dependency_readiness': 'not_assessed'}
    return app
