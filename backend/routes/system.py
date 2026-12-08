from controllers import system


def register_routes(app):
    app.get("/api/health")(system.health)
    app.get("/api/ready")(system.ready)
