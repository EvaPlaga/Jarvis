"""Webserver: Schnittstelle unter /api, Oberfläche aus web/."""

import json
import logging
import queue
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, NaiveDatetime, StringConstraints, model_validator

from . import backup, config, providers
from .assistant import MAX_REMIND, Assistant, AssistantError
from .auth import SESSION_SECONDS, Auth, AuthError, User
from .db import Database
from .providers.base import NotFound, ProviderError
from .push import Push, Reminders, allowed

DAYS_AHEAD = 31
SHOW_REMINDERS = timedelta(minutes=15)
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=200)]


class Login(BaseModel):
    name: Text
    password: Annotated[str, StringConstraints(max_length=200)]


class Setup(BaseModel):
    code: Text
    name: Text
    password: Password


class NewUser(BaseModel):
    name: Text
    password: Password
    role: Literal["member", "display"]


class NewEvent(BaseModel):
    title: Text
    start: NaiveDatetime
    end: NaiveDatetime
    all_day: bool = False
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    repeat: Literal["none", "daily", "weekly", "monthly", "yearly"] = "none"
    shared: bool = True
    remind: Annotated[int, Field(ge=0, le=MAX_REMIND)] | None = None

    @model_validator(mode="after")
    def order(self):
        if self.end <= self.start:
            raise ValueError("Das Ende muss nach dem Beginn liegen.")
        return self


class NewList(BaseModel):
    name: Text
    kind: Literal["list", "project"] = "list"
    shared: bool = True


class NewTask(BaseModel):
    title: Text
    due: NaiveDatetime | None = None


class Done(BaseModel):
    done: bool


class Command(BaseModel):
    action: Text
    value: float | None = None


class PasswordChange(BaseModel):
    old: Annotated[str, StringConstraints(max_length=200)]
    new: Password


class PasswordReset(BaseModel):
    new: Password


class PushKeys(BaseModel):
    p256dh: Annotated[str, StringConstraints(max_length=200)]
    auth: Annotated[str, StringConstraints(max_length=100)]


class PushDevice(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=2000)]
    keys: PushKeys


class PushEndpoint(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=2000)]


class Speech(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    voice: str


class Chat(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    spoken: bool = False


class SiriText(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""


def create_app(cfg: config.Config | None = None, assistant_client=None) -> FastAPI:
    cfg = cfg or config.load()
    db = Database(cfg.data_dir / "jarvis.db")
    auth = Auth(db)
    calendar, tasks, home, voice = providers.build(cfg, db)
    assistant = Assistant(cfg, calendar, tasks, home, client=assistant_client)

    push = Push(db, cfg.data_dir)

    def local_now() -> datetime:
        return datetime.now(cfg.timezone).replace(tzinfo=None)

    reminders = Reminders([calendar, tasks], push, db, local_now)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if auth.needs_setup():
            logging.getLogger("uvicorn.error").info("Einrichtungscode für die erste Anmeldung: %s", auth.setup_code)
        threading.Thread(target=reminders.run, daemon=True).start()
        threading.Thread(target=voice.prepare, daemon=True).start()
        yield
        reminders.stop.set()

    app = FastAPI(title="Jarvis", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.auth, app.state.push, app.state.reminders, app.state.voice = auth, push, reminders, voice

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
        return response

    def handler(status: int, fallback: str | None = None):
        async def handle(_, error):
            return JSONResponse({"detail": fallback or str(error)}, status_code=status)
        return handle

    app.add_exception_handler(NotFound, handler(404, "Diesen Eintrag gibt es nicht."))
    app.add_exception_handler(AuthError, handler(403))
    app.add_exception_handler(ProviderError, handler(502))
    app.add_exception_handler(AssistantError, handler(503))

    def current(jarvis: Annotated[str | None, Cookie()] = None) -> User:
        user = auth.user_for(jarvis)
        if not user:
            raise HTTPException(401, "Bitte melde dich an.")
        return user

    def person(user: Annotated[User, Depends(current)]) -> User:
        if user.is_display:
            raise HTTPException(403, "Das geht auf dem Touchscreen nicht.")
        return user

    def admin(user: Annotated[User, Depends(current)]) -> User:
        if user.role != "admin":
            raise HTTPException(403, "Das darf nur die Verwaltung.")
        return user

    Anyone, Person, Admin = (Annotated[User, Depends(d)] for d in (current, person, admin))

    def set_cookie(request: Request, response: Response, token: str) -> None:
        response.set_cookie("jarvis", token, max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", secure=request.url.scheme == "https")

    @app.get("/api/status")
    def status():
        return {"household": cfg.household, "assistant": cfg.assistant_name, "setup": auth.needs_setup()}

    @app.post("/api/setup")
    def setup(body: Setup, request: Request, response: Response):
        user = auth.create_first_admin(body.code, body.name, body.password)
        tasks.add_list(user, name="Einkaufen", kind="list", shared=True)
        set_cookie(request, response, auth.start_session(user.id))

    @app.post("/api/login")
    def login(body: Login, request: Request, response: Response):
        set_cookie(request, response, auth.login(body.name, body.password))

    @app.post("/api/restore", status_code=204)
    async def restore(request: Request, code: Annotated[str, Header(alias="X-Einrichtungscode")]):
        auth.check_setup_code(code)
        content = bytearray()
        async for chunk in request.stream():
            content += chunk
            if len(content) > backup.MAX_BYTES:
                raise HTTPException(413, "Die Datei ist zu groß.")
        await run_in_threadpool(backup.restore, db, bytes(content))

    @app.get("/api/backup")
    def download_backup(user: Admin):
        return Response(backup.create(db), media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="jarvis-sicherung-{local_now():%Y-%m-%d}.db"'})

    @app.put("/api/password", status_code=204)
    def change_password(body: PasswordChange, user: Anyone, jarvis: Annotated[str, Cookie()]):
        auth.logout(auth.login(user.name, body.old))
        auth.set_password(user.id, body.new, keep=jarvis)

    @app.put("/api/users/{user_id}/password", status_code=204)
    def reset_password(user_id: int, body: PasswordReset, user: Admin):
        if user_id == user.id:
            raise HTTPException(400, "Dein eigenes Passwort änderst du unter „Passwort ändern“.")
        auth.set_password(user_id, body.new)

    @app.get("/api/push")
    def push_key(user: Person):
        return {"key": push.public_key}

    @app.post("/api/push", status_code=204)
    def push_subscribe(body: PushDevice, request: Request, user: Person):
        if not allowed(body.endpoint):
            raise HTTPException(400, "Dieser Mitteilungsdienst wird nicht unterstützt.")
        # Die Dienste verlangen eine Kontaktangabe. Die eigene Adresse verrät am wenigsten.
        origin = f"https://{request.url.hostname}" if request.url.scheme == "https" else "mailto:jarvis@example.com"
        push.subscribe(user, body.endpoint, body.keys.p256dh, body.keys.auth, origin)

    @app.post("/api/push/remove", status_code=204)
    def push_unsubscribe(body: PushEndpoint, user: Person):
        push.unsubscribe(user, body.endpoint)

    @app.post("/api/push/test", status_code=204)
    def push_test(body: PushEndpoint, user: Person):
        if not push.notify(cfg.assistant_name, "Mitteilungen funktionieren.", "test", user.id, body.endpoint):
            raise HTTPException(502, "Die Testmitteilung konnte nicht verschickt werden. Schalte die Mitteilungen "
                                     "aus und wieder ein. Den Grund nennt das Protokoll von Jarvis.")

    @app.post("/api/logout")
    def logout(response: Response, user: Anyone, jarvis: Annotated[str, Cookie()]):
        auth.logout(jarvis)
        response.delete_cookie("jarvis")

    @app.get("/api/overview")
    def overview(user: Anyone):
        now = local_now()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            devices, home_error = home.devices(), None
        except ProviderError as error:
            devices, home_error = [], str(error)
        return {
            "me": {"name": user.name, "role": user.role},
            "household": cfg.household,
            "now": now.isoformat(timespec="minutes"),
            "events": calendar.events(user, today, today + timedelta(days=DAYS_AHEAD)),
            "lists": tasks.lists(user),
            "reminders": [
                {"key": r["key"], "title": r["title"], "body": r["body"]}
                for r in reminders.between(now - SHOW_REMINDERS, now) if r["shared"] or r["owner_id"] == user.id],
            "devices": devices,
            "home_error": home_error,
            "home_demo": cfg.home == "demo",
            "assistant": {"name": cfg.assistant_name, "ready": assistant.ready},
            "voice": {"state": voice.state, "voices": voice.voices, "default": voice.default,
                      "sent_to": voice.sent_to, "problem": voice.problem},
        }

    @app.get("/api/users")
    def users(user: Admin):
        return [{"id": u.id, "name": u.name, "role": u.role} for u in auth.users()]

    @app.post("/api/users", status_code=201)
    def add_user(body: NewUser, user: Admin):
        return {"id": auth.create_user(body.name, body.password, body.role).id}

    @app.post("/api/events", status_code=201)
    def add_event(body: NewEvent, user: Person):
        return {"id": calendar.add(user, **body.model_dump())}

    @app.delete("/api/events/{event_id}", status_code=204)
    def delete_event(event_id: int, user: Person):
        calendar.delete(user, event_id)

    @app.post("/api/lists", status_code=201)
    def add_list(body: NewList, user: Person):
        return {"id": tasks.add_list(user, **body.model_dump())}

    @app.delete("/api/lists/{list_id}", status_code=204)
    def delete_list(list_id: int, user: Person):
        tasks.delete_list(user, list_id)

    @app.post("/api/lists/{list_id}/tasks", status_code=201)
    def add_task(list_id: int, body: NewTask, user: Person):
        return {"id": tasks.add_task(user, list_id, **body.model_dump())}

    @app.put("/api/tasks/{task_id}/done", status_code=204)
    def set_done(task_id: int, body: Done, user: Anyone):
        tasks.set_done(user, task_id, body.done)

    @app.delete("/api/tasks/{task_id}", status_code=204)
    def delete_task(task_id: int, user: Person):
        tasks.delete_task(user, task_id)

    @app.post("/api/devices/{device_id}", status_code=204)
    def command(device_id: str, body: Command, user: Anyone):
        home.command(device_id, body.action, body.value)

    @app.post("/api/chat")
    def chat(body: Chat, user: Person):
        """Eine JSON-Zeile je Textstück ("text"), zum Schluss die ganze Antwort ("done") oder ein Fehler ("error")."""
        lines = queue.SimpleQueue()

        # Eigener Thread, damit angefangene Aktionen auch dann zu Ende laufen, wenn jemand die Seite schließt.
        def work():
            try:
                lines.put({"done": assistant.ask(user, body.text, body.spoken, lambda part: lines.put({"text": part}))})
            except AssistantError as error:
                lines.put({"error": str(error)})
            except Exception:
                logging.getLogger("uvicorn.error").exception("Das Gespräch ist abgebrochen.")
                lines.put({"error": "Das hat nicht geklappt."})
            lines.put(None)

        threading.Thread(target=work, daemon=True).start()
        first = lines.get()
        if "error" in first:
            raise AssistantError(first["error"])

        def output():
            line = first
            while line is not None:
                yield json.dumps(line, ensure_ascii=False) + "\n"
                line = lines.get()
        return StreamingResponse(output(), media_type="application/x-ndjson")

    @app.post("/api/speech")
    def speech(body: Speech, user: Person):
        return Response(voice.speak(body.text, body.voice), media_type="audio/wav")

    @app.post("/api/speech/warm", status_code=204)
    def warm_up(_: Person):
        voice.warm_up()

    @app.delete("/api/chat", status_code=204)
    def reset_chat(user: Person):
        assistant.reset(user)

    @app.get("/api/siri/key")
    def siri_status(user: Person):
        return {"active": auth.has_siri_key(user.id)}

    @app.post("/api/siri/key", status_code=201)
    def create_siri_key(user: Person):
        return {"key": auth.create_siri_key(user.id)}

    @app.delete("/api/siri/key", status_code=204)
    def delete_siri_key(user: Person):
        auth.delete_siri_key(user.id)

    @app.post("/api/siri", response_class=PlainTextResponse)
    def siri(body: SiriText, authorization: Annotated[str, Header()] = ""):
        """Antwortet immer mit reinem Text, auch bei Fehlern, weil Siri die Antwort so vorliest, wie sie kommt."""
        user = auth.user_for_siri_key(authorization.removeprefix("Bearer ").strip())
        if not user:
            return PlainTextResponse("Der Siri-Schlüssel gilt nicht mehr. Erstelle in Jarvis unter Mehr einen neuen.", 401)
        if not body.text:
            return "Ich habe nichts verstanden."
        try:
            return assistant.ask(user, body.text, spoken=True)
        except AssistantError as error:
            return PlainTextResponse(str(error), 503)

    app.mount("/", StaticFiles(directory=config.APP / "web", html=True))
    return app
