"""Shared SSE bridge for existing mutable state and external files."""
import asyncio
import hashlib
import json
import logging
import os
from aiohttp import web

log = logging.getLogger(__name__)


def fingerprint(root, exclude=(), audio_only=False):
    """Deterministic bounded-memory fingerprint for file change detection.

    Consumers compare this opaque value; they never need the list of paths.
    Sorting each directory makes the digest stable across traversal order.
    """
    digest = hashlib.blake2b(digest_size=16)
    count = 0
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in exclude)
        names = set(files)
        for name in sorted(files):
            if audio_only and not (os.path.splitext(name)[1].lower() in ('.flac', '.mp3', '.wav', '.ogg', '.opus', '.m4a', '.aac')
                                   or name.endswith('.zincir.json') and any(name.removesuffix('.zincir.json') + ext in names
                                                                            for ext in ('.flac', '.mp3', '.wav', '.ogg', '.opus', '.m4a', '.aac'))):
                continue
            path = os.path.join(directory, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            digest.update(os.fsencode(path))
            digest.update(b"\0")
            digest.update(str(st.st_mtime_ns).encode("ascii"))
            digest.update(b"\0")
            digest.update(str(st.st_size).encode("ascii"))
            digest.update(b"\n")
            count += 1
    return count, digest.digest()


def media_fingerprints(root):
    """Measure gallery and audio changes in one directory traversal."""
    media, audio = hashlib.blake2b(digest_size=16), hashlib.blake2b(digest_size=16)
    media_count = audio_count = 0
    extensions = ('.flac', '.mp3', '.wav', '.ogg', '.opus', '.m4a', '.aac')
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != '_cop')
        audio_dir = not set(os.path.relpath(directory, root).split(os.sep)).intersection(('zincir', 'temp', 'tmp'))
        names = set(files)
        for name in sorted(files):
            is_audio = audio_dir and (
                os.path.splitext(name)[1].lower() in extensions or
                name.endswith('.zincir.json') and any(name.removesuffix('.zincir.json') + ext in names for ext in extensions)
            )
            path = os.path.join(directory, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            entry = (os.fsencode(path) + b"\0" + str(st.st_mtime_ns).encode("ascii") +
                     b"\0" + str(st.st_size).encode("ascii") + b"\n")
            media.update(entry)
            media_count += 1
            if is_audio:
                audio.update(entry)
                audio_count += 1
    return (media_count, media.digest()), (audio_count, audio.digest())


def stat_key(path):
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


class EventHub:
    def __init__(self, snapshot, jobs, media, watchdog, ratings, library, tasks):
        self.snapshot = snapshot
        self.jobs, self.media, self.watchdog, self.ratings = jobs, media, watchdog, ratings
        self.library = library
        self.tasks = tasks
        self.clients = set()
        self.task = None
        self.twod_task = None
        self.twod_latest = None
        self.closed = False
        self.latest = None
        self.status_latest = None
        self.lora_latest = None
        self.lora_signature = None
        self.sequence = 0
        self.revisions = dict(isler=0, galeri=0, audio=0, tasks=0, log=0, specs=0)
        self.keys = {}

    def publish(self, event, data):
        self.sequence += 1
        frame = (
            f'id: {self.sequence}\nevent: {event}\n'
            f'data: {json.dumps(data, ensure_ascii=True)}\n\n'
        )
        for q in tuple(self.clients):
            if q.full():
                # Slow client must reconnect and obtain a fresh snapshot.
                while not q.empty():
                    q.get_nowait()
                q.put_nowait(None)
                self.clients.discard(q)
            else:
                q.put_nowait(frame.encode())

    def publish_status(self, data):
        """Avoid full SSE status frames when the snapshot has not changed."""
        encoded = json.dumps(data, ensure_ascii=True)
        if encoded == self.status_latest:
            return
        self.status_latest = encoded
        self.publish('durum', data)

    def cached_status_frame(self):
        """Return a valid SSE replay frame for a connected client."""
        if self.status_latest is None:
            return None
        return (
            f"id: {self.sequence}\nevent: durum\n"
            f"data: {self.status_latest}\n\n"
        ).encode()

    def revision(self, name, key):
        if name in self.keys and self.keys[name] != key:
            self.revisions[name] += 1
            self.publish('invalidate', {'name': name, 'revision': self.revisions[name]})
        self.keys[name] = key

    async def run(self):
        from generation import h3
        from lora import training

        loop = asyncio.get_running_loop()
        next_scan = 0
        previous = None
        while self.clients and not self.closed:
            try:
                d = await self.snapshot()
                self.latest = d
                # Keep elapsed values accurate for existing UI consumers.
                self.publish_status(d)
                lora = training.training_status_summary()
                lora_signature = json.dumps(lora if training.is_running() else {k: v for k, v in lora.items() if k != "gecen_sn"}, ensure_ascii=True)
                if lora_signature != self.lora_signature:
                    self.lora_signature = lora_signature
                    self.lora_latest = json.dumps(lora, ensure_ascii=True)
                    self.publish("lora", lora)
                signature = (d.get('klasor'), d.get('calisiyor'),
                             (d.get('yan') or {}).get('calisiyor'),
                             (d.get('yan') or {}).get('sonuc'),
                             tuple((d.get('yan') or {}).get('parca') or ()))
                changed = previous is not None and signature != previous
                previous = signature
                self.revision('log', stat_key(self.watchdog / 'watchdog.log'))
                active = (d.get('calisiyor') or (d.get('yan') or {}).get('calisiyor')
                          or d.get('comfy_mesgul') or d.get('lora_egitim') or d.get('sira')
                          or d.get('cpu_is') or (d.get('qwen') or {}).get('durum') in ('aciliyor', 'kapaniyor'))
                if changed or loop.time() >= next_scan:
                    jobs, media_keys, library, tasks = await asyncio.gather(
                        asyncio.to_thread(fingerprint, self.jobs),
                        asyncio.to_thread(media_fingerprints, self.media),
                        asyncio.to_thread(fingerprint, self.library),
                        asyncio.to_thread(fingerprint, self.tasks))
                    media, audio = media_keys
                    ratings = stat_key(self.ratings)
                    self.revision('isler', (jobs, ratings))
                    self.revision('galeri', (media, jobs, ratings, library))
                    self.revision('audio', (audio, ratings))
                    self.revision('specs', (stat_key(h3.SPECS), jobs, media))
                    self.revision('tasks', (tasks, (d.get('yan') or {}).get('sira_id'),
                                            (d.get('yan') or {}).get('calisiyor'),
                                            tuple((d.get('yan') or {}).get('parca') or ())))
                    next_scan = loop.time() + (15 if active else 30)
                await asyncio.sleep(2 if active else 5)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception('SSE snapshot failed')
                self.publish('unavailable', {})
                await asyncio.sleep(5)

    async def run_twod(self):
        # One shared sampler; never reads chat history unless its file changes.
        from twod import agent, draft_jobs, store
        from core.state import oturum
        key = object()
        version = 0
        runs, receipts = {}, {}
        while self.clients and not self.closed:
            try:
                current = stat_key(store.PATH)
                if current != key:
                    history = await asyncio.to_thread(store.load)
                    version, runs = history["version"], history.get("draft_runs", {})
                    live_tokens = {token for tokens in runs.values() for token in tokens}
                    receipts = {token: value for token, value in receipts.items() if token in live_tokens}
                    key = current
                s = agent.status.copy()
                data = {k: s.get(k) for k in (
                    "state", "live", "waiting", "stage", "started_at",
                    "updated_at", "progress", "steps", "web_results")}
                data.update(video=s.get("video", False), session=oturum["durum"],
                            queued_jobs=agent.queued_jobs(), version=version,
                            draft_jobs=draft_jobs.snapshot(runs, receipts))
                encoded = json.dumps(data, ensure_ascii=True)
                if encoded != self.twod_latest:
                    self.twod_latest = encoded
                    self.publish("twod", data)
                await asyncio.sleep(0.25 if s["state"] == "working" else 1)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("2D SSE snapshot failed")
                await asyncio.sleep(2)

    async def connect(self, request):
        if self.closed:
            raise web.HTTPServiceUnavailable()
        response = web.StreamResponse(headers={'Content-Type': 'text/event-stream',
            'Cache-Control': 'no-cache, no-transform', 'X-Accel-Buffering': 'no'})
        await response.prepare(request)
        q = asyncio.Queue(maxsize=32)
        self.clients.add(q)
        # Every connection starts with the latest revisions, allowing clients
        # to refresh any collections missed while disconnected.
        sync = json.dumps(
            {"sequence": self.sequence, "revisions": self.revisions},
            ensure_ascii=True,
        )
        q.put_nowait(
            f"id: {self.sequence}\nevent: sync\ndata: {sync}\n\n".encode()
        )
        # A reconnecting client gets the last snapshot immediately, without
        # waiting for the next periodic sample or triggering a second sampler.
        cached_status = self.cached_status_frame()
        if cached_status is not None:
            q.put_nowait(cached_status)
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.run())
        if self.twod_task is None or self.twod_task.done():
            self.twod_latest = None
            self.twod_task = asyncio.create_task(self.run_twod())
        elif self.twod_latest is not None:
            q.put_nowait(f"event: twod\ndata: {self.twod_latest}\n\n".encode())
        if self.lora_latest is not None:
            q.put_nowait(f"event: lora\ndata: {self.lora_latest}\n\n".encode())
        try:
            await response.write(b': connected\n\n')
            while not self.closed:
                try:
                    frame = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    frame = b': heartbeat\n\n'
                if frame is None:
                    break
                await asyncio.wait_for(response.write(frame), timeout=10)
        except (ConnectionError, asyncio.TimeoutError):
            pass
        finally:
            self.clients.discard(q)
            if not self.clients:
                # Do not replay old process state after the last subscriber left.
                self.status_latest = None
        return response

    async def shutdown(self, app):
        self.closed = True
        for q in self.clients:
            while not q.empty():
                q.get_nowait()
            q.put_nowait(None)
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

        if self.twod_task:
            self.twod_task.cancel()
            await asyncio.gather(self.twod_task, return_exceptions=True)

