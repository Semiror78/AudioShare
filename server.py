"""
High-performance aiohttp WebSocket & HTTP WAV audio streaming server.
Features TCP_NODELAY, per-client drop-oldest bounded queues, 12-byte binary frame headers,
PING/PONG RTT latency telemetry, optional PIN protection, and synchronous error startup.
"""
import asyncio
import json
import os
import socket
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set

from aiohttp import WSMsgType, web

from audio_capture import CODEC_PCM16, CODEC_ULAW8, decode_ulaw
from i18n import get_web_translations
from version import __version__, get_resource_path

# 12-byte header: uint32 seq, uint32 sample_rate, uint8 channels, uint8 codec_id, uint16 reserved
FRAME_HEADER_STRUCT = struct.Struct("<IIBBH")


def _parse_user_agent(ua: str) -> str:
    """Convert an HTTP User-Agent string into a concise human-readable device label."""
    if not ua:
        return "Browser"
    u = ua.lower()

    if "iphone" in u:
        os_name = "iPhone"
    elif "ipad" in u:
        os_name = "iPad"
    elif "android" in u:
        os_name = "Android"
    elif "windows" in u:
        os_name = "Windows"
    elif "macintosh" in u or "mac os" in u:
        os_name = "macOS"
    elif "linux" in u:
        os_name = "Linux"
    else:
        os_name = "Device"

    if "edg/" in u or "edga/" in u or "edgios/" in u:
        browser = "Edge"
    elif "opr/" in u or "opera" in u:
        browser = "Opera"
    elif "firefox" in u or "fxios" in u:
        browser = "Firefox"
    elif "chrome" in u or "crios" in u:
        browser = "Chrome"
    elif "safari" in u:
        browser = "Safari"
    else:
        browser = "Browser"

    return f"{os_name} / {browser}"


class _ClientSession:
    """Per-WebSocket-client state with bounded queue so slow clients never stall others."""

    def __init__(self, ws: web.WebSocketResponse, ip: str, label: str):
        self.ws = ws
        self.ip = ip
        self.label = label
        self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=4)
        self.task: Optional[asyncio.Task[None]] = None
        self.bytes_sent_window = 0

    def enqueue(self, packet: bytes) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self.queue.put_nowait(packet)
        except asyncio.QueueFull:
            pass


class AudioStreamServer:
    """Async streaming server running in a dedicated background asyncio thread."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8080,
        language: str = "en",
        pin_enabled: bool = False,
        pin_code: str = "",
        device_name: str = "",
        on_clients_changed: Optional[Callable[[List[Dict[str, str]], float], None]] = None,
    ):
        self.host = host
        self.port = port
        self.language = language
        self.pin_enabled = bool(pin_enabled and pin_code)
        self.pin_code = str(pin_code or "")
        self.device_name = device_name
        self.muted = False
        self.on_clients_changed = on_clients_changed

        self.sample_rate = 48000
        self.channels = 2
        self.codec_id = CODEC_PCM16
        self._seq = 0

        self._sessions: Set[_ClientSession] = set()
        self._wav_listeners: Set[Dict[str, Any]] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._runner: Optional[web.AppRunner] = None
        self._stats_task: Optional[asyncio.Task[None]] = None
        self._thread: Optional[threading.Thread] = None
        self.running = False
        self._last_kbps = 0.0

        self._startup_event = threading.Event()
        self._startup_error: Optional[BaseException] = None

    def set_language(self, language: str) -> None:
        self.language = language
        self._schedule_meta_broadcast()

    def set_device_name(self, device_name: str) -> None:
        self.device_name = device_name
        self._schedule_meta_broadcast()

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self._schedule_meta_broadcast()

    def set_pin(self, enabled: bool, code: str) -> None:
        self.pin_enabled = bool(enabled and code)
        self.pin_code = str(code or "")

    def _schedule_meta_broadcast(self) -> None:
        if self.running and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._spawn_meta_broadcast)

    def _spawn_meta_broadcast(self) -> None:
        if self._loop and self._loop.is_running():
            asyncio.create_task(self._broadcast_meta())

    def _build_meta_dict(self) -> Dict[str, Any]:
        return {
            "type": "meta",
            "version": __version__,
            "language": self.language,
            "pinRequired": self.pin_enabled,
            "sampleRate": self.sample_rate,
            "channels": self.channels,
            "codec": self.codec_id,
            "deviceName": self.device_name,
            "muted": self.muted,
        }

    async def _broadcast_meta(self) -> None:
        payload = json.dumps(self._build_meta_dict())
        for session in list(self._sessions):
            try:
                if not session.ws.closed:
                    await session.ws.send_str(payload)
            except Exception:
                pass

    def _check_pin(self, candidate: Optional[str]) -> bool:
        if not self.pin_enabled:
            return True
        return str(candidate or "").strip() == self.pin_code

    async def index_handler(self, request: web.Request) -> web.StreamResponse:
        index_path = get_resource_path(os.path.join("web", "index.html"))
        if os.path.isfile(index_path):
            return web.FileResponse(
                index_path,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return web.Response(text="AudioShare Web UI missing web/index.html", status=404)

    async def api_info_handler(self, request: web.Request) -> web.Response:
        info = self._build_meta_dict()
        info.pop("type", None)
        return web.json_response(info, headers={"Cache-Control": "no-store"})

    async def api_i18n_handler(self, request: web.Request) -> web.Response:
        return web.json_response(get_web_translations(), headers={"Cache-Control": "no-store"})

    async def _ws_sender_loop(self, session: _ClientSession) -> None:
        try:
            while self.running and not session.ws.closed:
                packet = await session.queue.get()
                if session.ws.closed:
                    break
                await session.ws.send_bytes(packet)
                session.bytes_sent_window += len(packet)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def websocket_handler(self, request: web.Request) -> web.WebSocketResponse:
        # Disable Nagle algorithm for minimal WebSocket packet latency
        transport = request.transport
        sock = transport.get_extra_info("socket") if transport is not None else None
        if sock is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

        ws = web.WebSocketResponse(heartbeat=15.0, compress=False, max_msg_size=1024 * 1024)
        await ws.prepare(request)

        # Authenticate if PIN protection is active
        if self.pin_enabled:
            query_pin = request.query.get("pin")
            if query_pin is not None:
                if not self._check_pin(query_pin):
                    await ws.close(code=4001, message=b"Invalid PIN")
                    return ws
            else:
                authed = False
                try:
                    msg = await asyncio.wait_for(ws.receive(), timeout=15.0)
                    if msg.type == WSMsgType.TEXT:
                        data = json.loads(msg.data)
                        if data.get("type") == "auth" and self._check_pin(data.get("pin")):
                            authed = True
                except Exception:
                    authed = False
                if not authed:
                    await ws.close(code=4001, message=b"Invalid PIN")
                    return ws

        client_ip = request.remote or "unknown"
        label = _parse_user_agent(request.headers.get("User-Agent", ""))
        session = _ClientSession(ws, client_ip, label)
        self._sessions.add(session)
        session.task = asyncio.create_task(self._ws_sender_loop(session))
        self._report_clients()

        try:
            await ws.send_str(json.dumps(self._build_meta_dict()))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        if data.get("type") == "ping":
                            await ws.send_str(json.dumps({"type": "pong", "t": data.get("t", 0)}))
                    except Exception:
                        pass
                elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
        except Exception:
            pass
        finally:
            self._sessions.discard(session)
            if session.task and not session.task.done():
                session.task.cancel()
            self._report_clients()

        return ws

    async def stream_wav_handler(self, request: web.Request) -> web.StreamResponse:
        """Fallback chunked HTTP WAV stream for legacy browsers / media players."""
        if self.pin_enabled and not self._check_pin(request.query.get("pin")):
            return web.Response(status=401, text="Invalid PIN")

        transport = request.transport
        sock = transport.get_extra_info("socket") if transport is not None else None
        if sock is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

        sr = self.sample_rate
        ch = self.channels
        byte_rate = sr * ch * 2
        block_align = ch * 2

        response = web.StreamResponse(
            status=200,
            reason="OK",
            headers={
                "Content-Type": "audio/wav",
                "Cache-Control": "no-cache, no-store",
                "Connection": "keep-alive",
            },
        )
        await response.prepare(request)

        header = bytearray(b"RIFF")
        header.extend(struct.pack("<I", 0x7FFFFFFF))
        header.extend(b"WAVEfmt ")
        header.extend(struct.pack("<IHHIIHH", 16, 1, ch, sr, byte_rate, block_align, 16))
        header.extend(b"data")
        header.extend(struct.pack("<I", 0x7FFFFFFF - 36))
        await response.write(bytes(header))

        listener = {
            "queue": asyncio.Queue(maxsize=12),
            "ip": request.remote or "unknown",
            "label": _parse_user_agent(request.headers.get("User-Agent", "")) + " (WAV)",
            "bytes_sent_window": 0,
        }
        self._wav_listeners.add(listener)  # type: ignore[arg-type]
        self._report_clients()

        try:
            q: asyncio.Queue[bytes] = listener["queue"]  # type: ignore[assignment]
            while self.running:
                pcm_chunk = await q.get()
                await response.write(pcm_chunk)
                listener["bytes_sent_window"] = int(listener["bytes_sent_window"]) + len(pcm_chunk)
        except Exception:
            pass
        finally:
            self._wav_listeners.discard(listener)  # type: ignore[arg-type]
            self._report_clients()

        return response

    def _collect_clients_summary(self) -> List[Dict[str, str]]:
        items: List[Dict[str, str]] = []
        for s in self._sessions:
            items.append({"ip": s.ip, "label": s.label})
        for w in self._wav_listeners:
            items.append({"ip": str(w["ip"]), "label": str(w["label"])})
        return items

    def _report_clients(self, kbps: Optional[float] = None) -> None:
        if kbps is not None:
            self._last_kbps = kbps
        if self.on_clients_changed:
            try:
                self.on_clients_changed(self._collect_clients_summary(), self._last_kbps)
            except Exception:
                pass

    async def _stats_loop(self) -> None:
        last_time = time.monotonic()
        try:
            while self.running:
                await asyncio.sleep(1.0)
                now = time.monotonic()
                dt = max(0.2, now - last_time)
                last_time = now
                total_bytes = 0
                for s in list(self._sessions):
                    total_bytes += s.bytes_sent_window
                    s.bytes_sent_window = 0
                for w in list(self._wav_listeners):
                    total_bytes += int(w.get("bytes_sent_window", 0))
                    w["bytes_sent_window"] = 0
                kbps = (total_bytes * 8.0) / (dt * 1000.0)
                self._report_clients(kbps)
        except asyncio.CancelledError:
            pass

    def broadcast_audio(
        self,
        payload_bytes: bytes,
        sample_rate: int = 48000,
        channels: int = 2,
        codec_id: int = CODEC_PCM16,
    ) -> None:
        """Thread-safe low-overhead dispatch from the WASAPI worker thread."""
        if not self.running or not self._loop or not self._loop.is_running():
            return
        self._loop.call_soon_threadsafe(
            self._enqueue_frame,
            payload_bytes,
            sample_rate,
            channels,
            codec_id,
        )

    def _enqueue_frame(self, payload_bytes: bytes, sample_rate: int, channels: int, codec_id: int) -> None:
        meta_changed = (
            sample_rate != self.sample_rate
            or channels != self.channels
            or codec_id != self.codec_id
        )
        if meta_changed:
            self.sample_rate = sample_rate
            self.channels = channels
            self.codec_id = codec_id
            asyncio.create_task(self._broadcast_meta())

        if not self._sessions and not self._wav_listeners:
            return

        self._seq = (self._seq + 1) & 0xFFFFFFFF
        packet = FRAME_HEADER_STRUCT.pack(self._seq, sample_rate, channels, codec_id, 0) + payload_bytes

        for session in list(self._sessions):
            session.enqueue(packet)

        if self._wav_listeners:
            pcm_bytes = decode_ulaw(payload_bytes).tobytes() if codec_id == CODEC_ULAW8 else payload_bytes
            for listener in list(self._wav_listeners):
                q: asyncio.Queue[bytes] = listener["queue"]
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(pcm_bytes)
                except asyncio.QueueFull:
                    pass

    def start(self) -> None:
        """Start the server and synchronously raise any bind error (e.g., port in use)."""
        if self.running:
            return
        self._startup_event.clear()
        self._startup_error = None
        self.running = True
        self._thread = threading.Thread(target=self._run_server, daemon=True)
        self._thread.start()

        self._startup_event.wait(timeout=5.0)
        if self._startup_error is not None:
            self.running = False
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)
            self._thread = None
            raise self._startup_error

    def _run_server(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)

        app = web.Application()
        app.router.add_get("/", self.index_handler)
        app.router.add_get("/api/info", self.api_info_handler)
        app.router.add_get("/api/i18n", self.api_i18n_handler)
        app.router.add_get("/ws", self.websocket_handler)
        app.router.add_get("/stream.wav", self.stream_wav_handler)

        runner = web.AppRunner(app, access_log=None)
        self._runner = runner

        try:
            loop.run_until_complete(runner.setup())
            site = web.TCPSite(runner, self.host, self.port)
            loop.run_until_complete(site.start())
            if site._server and site._server.sockets:
                self.port = site._server.sockets[0].getsockname()[1]
            self._stats_task = loop.create_task(self._stats_loop())
        except BaseException as exc:
            self._startup_error = exc
            self._startup_event.set()
            try:
                loop.run_until_complete(runner.cleanup())
            except Exception:
                pass
            loop.close()
            self._loop = None
            return

        self._startup_event.set()
        try:
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(self._shutdown())
            except Exception:
                pass
            loop.close()
            self._loop = None

    async def _shutdown(self) -> None:
        if self._stats_task and not self._stats_task.done():
            self._stats_task.cancel()
            try:
                await self._stats_task
            except asyncio.CancelledError:
                pass

        for session in list(self._sessions):
            if session.task and not session.task.done():
                session.task.cancel()
            try:
                await session.ws.close(code=1001, message=b"Server stopping")
            except Exception:
                pass
        self._sessions.clear()
        self._wav_listeners.clear()

        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    def stop(self) -> None:
        if not self.running and self._thread is None:
            return
        self.running = False
        loop = self._loop
        if loop and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None
        self._last_kbps = 0.0
        self._report_clients(0.0)


if __name__ == "__main__":
    srv = AudioStreamServer(port=0)
    srv.start()
    print(f"Server started cleanly on ephemeral port {srv.port}")
    time.sleep(0.5)
    srv.stop()
    print("Server stopped cleanly.")
