from . import admin, alerts, auth, entities, events, feeds, health, poi

all_routers = [health.router, auth.router, events.router, feeds.router, alerts.router, entities.router, poi.router, admin.router]

__all__ = ["all_routers"]
