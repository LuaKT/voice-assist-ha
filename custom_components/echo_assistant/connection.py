"""One connection to a Dot, through its settings page.

The Dot has a certificate of its own making. Its fingerprint is noted when
pairing, and any other device at that address is turned away afterwards.
"""

import asyncio
import hashlib
import json
import ssl
from contextlib import suppress
from ipaddress import IPv4Address, ip_network
from typing import Any

from .const import LINE, VERSION

OPEN = 10


class Unreachable(Exception):
    """No Dot answers at this address."""


class WrongDot(Exception):
    """Another device answers at this address."""


class Refused(Exception):
    """The Dot said no. The reason is `key`, `code` or `version`."""


def _context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols(["http/1.1"])
    return context


class Connection:
    """Lines of JSON both ways."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader = reader
        self._writer = writer
        certificate = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
        self.pin = hashlib.sha256(certificate).hexdigest()

    @classmethod
    async def open(cls, host: str, port: int, pin: str | None = None) -> "Connection":
        """Connect as far as voice on the Dot, which waits for a greeting."""
        try:
            async with asyncio.timeout(OPEN):
                reader, writer = await asyncio.open_connection(
                    host, port, ssl=_context(), limit=2 * LINE
                )
        except (OSError, TimeoutError) as error:
            raise Unreachable from error
        self = cls(reader, writer)
        try:
            if pin is not None and self.pin != pin:
                raise WrongDot
            async with asyncio.timeout(OPEN):
                await self._join()
        except (OSError, TimeoutError, EOFError, ValueError, asyncio.LimitOverrunError) as error:
            await self.close()
            raise Unreachable from error
        except BaseException:
            await self.close()
            raise
        return self

    async def _join(self) -> None:
        # The Dot answers only to its address, not to a name for it.
        address, port = self._writer.get_extra_info("peername")[:2]
        host = f"{address}:{port}"
        self._writer.write(
            f"POST /api/home/link HTTP/1.1\r\nHost: {host}\r\nOrigin: https://{host}\r\n"
            "X-Echo-Control: setup\r\nContent-Length: 0\r\n\r\n".encode()
        )
        await self._writer.drain()
        head = await self._reader.readuntil(b"\r\n\r\n")
        if head.split(maxsplit=2)[1] != b"200":
            raise ValueError("no link")

    async def greet(self, message: dict[str, Any]) -> dict[str, Any]:
        """Send the first line and return the answer."""
        await self.send(json.dumps(message))
        async with asyncio.timeout(OPEN):
            reply = await self.receive()
        if reply.get("type") == "refused":
            raise Refused(reply.get("reason"))
        return reply

    async def pair(self, code: str, name: str) -> dict[str, Any]:
        return await self.greet({"type": "pair", "code": code, "name": name})

    async def hello(self, key: str, name: str) -> dict[str, Any]:
        return await self.greet({"type": "hello", "key": key, "name": name, "version": VERSION})

    async def send(self, *lines: str) -> None:
        for line in lines:
            self._writer.write(line.encode() + b"\n")
        await self._writer.drain()

    async def receive(self) -> dict[str, Any]:
        line = await self._reader.readuntil(b"\n")
        message = json.loads(line)
        if not isinstance(message, dict):
            raise ValueError("not a message")
        return message

    async def close(self) -> None:
        self._writer.close()
        with suppress(OSError, TimeoutError):
            async with asyncio.timeout(2):
                await self._writer.wait_closed()


async def find(host: str, port: int, pin: str) -> str | None:
    """Look for a Dot that got a new address from the router.

    Only among its old neighbours, and only the paired one counts.
    """
    try:
        old = IPv4Address(host)
    except ValueError:
        return None
    if not old.is_private:
        return None
    slots = asyncio.Semaphore(64)

    async def test(address: str) -> str | None:
        async with slots:
            with suppress(OSError, TimeoutError):
                async with asyncio.timeout(2):
                    reader, writer = await asyncio.open_connection(address, port, ssl=_context())
                here = Connection(reader, writer)
                await here.close()
                return address if here.pin == pin else None
        return None

    neighbours = ip_network(f"{old}/24", strict=False).hosts()
    found = await asyncio.gather(*(test(str(a)) for a in neighbours if a != old))
    return next((a for a in found if a), None)
