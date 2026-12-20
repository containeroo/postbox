"""Start an isolated image and check the packaged authenticated MCP entry point."""

import secrets
import subprocess
import sys
import tomllib
from pathlib import Path

CHECK = """
import json, os, time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

assert os.getuid() == 10001
base = 'http://127.0.0.1:8000'
for attempt in range(40):
    try:
        with urlopen(base + '/healthz', timeout=0.5) as response:
            assert json.load(response) == {'status': 'ok'}
        break
    except OSError:
        time.sleep(0.25)
else:
    raise RuntimeError('The container did not become healthy')
headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}

def rpc(method, params):
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    return json.load(urlopen(Request(base + '/mcp', body, headers), timeout=3))['result']

try:
    rpc('tools/list', {})
except HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError('The MCP endpoint accepted an unauthenticated request')

headers['Authorization'] = 'Bearer ' + os.environ['MCP_AUTH_TOKEN']
info = rpc('initialize', {
    'protocolVersion': '2025-11-25', 'capabilities': {},
    'clientInfo': {'name': 'Postbox image smoke', 'version': '1'},
})
assert info['serverInfo']['name'] == 'Postbox'
assert info['serverInfo']['version'] == os.environ['POSTBOX_SMOKE_VERSION']
headers['MCP-Protocol-Version'] = info['protocolVersion']
tools = {tool['name']: tool for tool in rpc('tools/list', {})['tools']}
assert 'send_email' not in tools
uri = tools['download_pdf_attachment']['_meta']['ui']['resourceUri']
view = rpc('resources/read', {'uri': uri})['contents'][0]
assert view['mimeType'] == 'text/html;profile=mcp-app'
assert 'Download original PDF' in view['text']
"""


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()


def main(image: str, version: str) -> None:
    token = secrets.token_hex(32)
    container = docker(
        "run",
        "--detach",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--env=MCP_READ_ONLY=true",
        f"--env=POSTBOX_SMOKE_VERSION={version}",
        f"--env=MCP_AUTH_TOKEN={token}",
        "--env=IMAP_HOST=127.0.0.1",
        "--env=IMAP_USERNAME=synthetic@example.test",
        "--env=IMAP_PASSWORD=synthetic-test-password",
        "--env=MAIL_ADDRESS=synthetic@example.test",
        image,
    )
    try:
        docker("exec", container, "python", "-c", CHECK)
        print("Packaged MCP authentication, read-only tools, and PDF view passed.")
    except Exception:
        print(docker("logs", container), file=sys.stderr)
        raise
    finally:
        docker("rm", "--force", container)


if __name__ == "__main__":
    with Path("pyproject.toml").open("rb") as config:
        main(sys.argv[1], tomllib.load(config)["project"]["version"])
