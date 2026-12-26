import asyncio
import unittest

import httpx

from app.config import settings
from app.main import app


class HealthEndpointTests(unittest.TestCase):
    def test_health_endpoint_returns_expected_application_status(self) -> None:
        async def get_health_response() -> httpx.Response:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                return await client.get("/health")

        response = asyncio.run(get_health_response())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "healthy", "application": settings.app_name},
        )

    def test_vite_origin_passes_browser_preflight_for_chat(self) -> None:
        async def get_preflight_response() -> httpx.Response:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                return await client.options(
                    "/api/chat",
                    headers={
                        "Origin": "http://localhost:5173",
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "content-type",
                    },
                )

        response = asyncio.run(get_preflight_response())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "http://localhost:5173",
        )


if __name__ == "__main__":
    unittest.main()
