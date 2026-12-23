"""Uses a real server, because the limits are about connections, not requests."""

import asyncio
import contextlib

import pytest
import uvicorn

from gwhipper.api import connections
from gwhipper.api.connections import LimitedConnection

START = b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n"
WHOLE = START + b"\r\nhello"


async def app(scope, receive, send):
    if scope["type"] != "http":
        return
    while (await receive()).get("more_body"):
        pass
    head = [(b"content-length", b"2")]
    await send({"type": "http.response.start", "status": 200, "headers": head})
    if scope["path"] == "/live":
        await asyncio.sleep(1)  # longer than anyone may take to ask for something
    await send({"type": "http.response.body", "body": b"ok"})


@pytest.fixture(autouse=True)
def short(monkeypatch):
    monkeypatch.setattr(connections, "_SECONDS_TO_ASK", 0.4)
    monkeypatch.setattr(connections, "_MOST_PER_ADDRESS", 5)


@contextlib.asynccontextmanager
async def running():
    config = uvicorn.Config(
        app, port=0, http=LimitedConnection, lifespan="off", log_level="critical"
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    opened = []

    async def connect():
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        opened.append(writer)
        return reader, writer

    yield connect
    for writer in opened:
        writer.close()
    server.should_exit = True
    await task


async def is_closed(reader, seconds=1.0):
    """Does the server end the connection within this time?"""
    try:
        async with asyncio.timeout(seconds):
            await reader.read()
        return True
    except ConnectionError:
        return True
    except TimeoutError:
        return False


@pytest.mark.parametrize("sent", [b"", b"GET / HT", START, START + b"\r\nhel"])
def test_a_request_that_never_ends_is_dropped(sent):
    async def scenario():
        async with running() as connect:
            reader, writer = await connect()
            writer.write(sent)
            assert await is_closed(reader)

    asyncio.run(scenario())


def test_sending_a_little_at_a_time_gains_no_time():
    async def scenario():
        async with running() as connect:
            reader, writer = await connect()
            writer.write(WHOLE)  # also after a request that was fine
            assert (await reader.read(1000)).startswith(b"HTTP/1.1 200")
            ended = asyncio.create_task(is_closed(reader))
            for letter in b"GET / HTTP/1.1":
                writer.write(bytes([letter]))
                await asyncio.sleep(0.1)
                if ended.done():
                    break
            assert ended.done() and await ended

    asyncio.run(scenario())


def test_a_long_answer_is_never_cut_off():
    async def scenario():
        async with running() as connect:
            reader, writer = await connect()
            writer.write(b"GET /live HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            assert (await reader.read()).endswith(b"ok")

    asyncio.run(scenario())


def test_one_address_cant_open_connections_without_end(monkeypatch):
    monkeypatch.setattr(connections, "_SECONDS_TO_ASK", 30)

    async def scenario():
        async with running() as connect:
            opened = [await connect() for _ in range(5)]
            assert await is_closed((await connect())[0])
            assert not await is_closed(opened[0][0], 0.1)
            opened[0][1].close()  # makes room for another
            await asyncio.sleep(0.1)
            reader, writer = await connect()
            writer.write(WHOLE)
            assert (await reader.read(1000)).startswith(b"HTTP/1.1 200")

    asyncio.run(scenario())
