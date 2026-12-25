"""Startet den Family Hub: python -m family_hub"""
import asyncio
import hmac
import logging
import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from aiohttp import BasicAuth, web

from . import notify
from .config import MEALS, load_config, load_recipes
from .feeds import Feeds
from .hub import Hub, HubError

WEB = Path(__file__).parent / "web"
HUB = web.AppKey("hub", Hub)
log = logging.getLogger("family_hub")


def today(hub):
    return datetime.now(ZoneInfo(hub.cfg["timezone"])).date()


@web.middleware
async def guard(request, handler):
    password = os.environ.get("HUB_PASSWORD", "")
    if password and request.path != "/health":
        try:
            given = BasicAuth.decode(request.headers.get("Authorization", ""), encoding="utf-8").password
        except ValueError:
            given = ""
        if not hmac.compare_digest(given.encode(), password.encode()):
            return web.Response(status=401, text="Bitte anmelden.", headers={"WWW-Authenticate": 'Basic realm="Family Hub", charset="UTF-8"'})
    response = await handler(request)
    response.headers.update({"Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})
    return response


def render(hub, query):
    try:
        day = date.fromisoformat(query.get("date") or today(hub).isoformat())
        day.replace(year=day.year + 1, day=1)
    except ValueError:
        raise web.HTTPBadRequest(text="Ungültiges Datum") from None
    meal = query.get("meal") or "lunch"
    if meal not in MEALS or not 2000 < day.year < 2200:
        raise web.HTTPBadRequest(text="Ungültige Mahlzeit oder ungültiges Datum")
    return hub.view(day, meal, today(hub))


async def view(request):
    return web.json_response(render(request.app[HUB], request.query))


async def action(request):
    # Nur JSON: Fremde Webseiten können so keine Änderungen auslösen.
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    hub = request.app[HUB]
    try:
        body = await request.json()
        result = hub.act(body, today(hub))
    except HubError as error:
        return web.json_response({"message": str(error)}, status=400)
    except (ValueError, KeyError, TypeError, AttributeError):
        return web.json_response({"message": "Ungültige Anfrage."}, status=400)
    return web.json_response(result)


async def repeat(seconds, job):
    while True:
        try:
            await job()
        except Exception:
            log.exception("Hintergrundaufgabe fehlgeschlagen")
        await asyncio.sleep(seconds)


async def background(app):
    hub = app[HUB]
    zone = ZoneInfo(hub.cfg["timezone"])

    async def remind():
        await notify.tick(hub, datetime.now(zone))
    tasks = [asyncio.create_task(repeat(900, hub.feeds.refresh)), asyncio.create_task(repeat(20, remind))]
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def make_app(hub):
    async def index(_):
        return web.FileResponse(WEB / "index.html")

    async def health(_):
        return web.Response(text="ok")
    app = web.Application(middlewares=[guard], client_max_size=20_000)
    app[HUB] = hub
    app.add_routes([web.get("/", index), web.get("/health", health), web.get("/api/view", view),
                    web.post("/api/action", action), web.static("/static", WEB)])
    app.cleanup_ctx.append(background)
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data = Path(os.environ.get("DATA_DIR", "data"))
    cfg = load_config(data / "config.json")
    hub = Hub(cfg, load_recipes(data / "recipes.json"), Feeds(cfg, data / "cache"), data / "state.json")
    if cfg["demo"]:
        log.info("Keine data/config.json gefunden, der Hub läuft mit Beispieldaten.")
    # Voreinstellung: nur von diesem Rechner erreichbar.
    web.run_app(make_app(hub), host=os.environ.get("HUB_HOST", "127.0.0.1"), port=int(os.environ.get("HUB_PORT", "8130")), access_log=None)


if __name__ == "__main__":
    main()
