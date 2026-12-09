"""Check MCP authentication and tool registration without real credentials."""
import asyncio
import os
from secrets import token_urlsafe
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import MCPAuthMiddleware, mcp


def main():
    site = FastAPI()

    @site.get('/probe')
    def probe():
        return {'ok': True}

    api = TestClient(MCPAuthMiddleware(site))
    key = token_urlsafe(32)
    with patch.dict(os.environ, {'MCP_API_KEY': ''}):
        assert api.get('/probe', headers={'x-api-key': key}).status_code == 401
    with patch.dict(os.environ, {'MCP_API_KEY': key}):
        assert api.get('/probe').status_code == 401
        assert api.get('/probe', headers={'x-api-key': 'invalid'}).status_code == 401
        assert api.get('/probe', params={'api_key': key}).status_code == 401
        assert api.get('/probe', headers={'x-api-key': key}).status_code == 200
        assert api.get('/probe', headers={'Authorization': 'Bearer ' + key}).status_code == 200
    registered = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert {'predict_crop_yield', 'get_district_ndvi', 'get_bangla_advisory'} <= registered
    print('PASS: MCP headers, fail-closed behavior, and registered tools')


if __name__ == '__main__':
    main()
