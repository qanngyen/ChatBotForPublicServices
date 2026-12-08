"""Register the API route groups and application-wide request hooks."""

from controllers.auth import guard_request, renew_permanent_cookie
from routes import auth, knowledge, manage, system


def register_routes(app):
    app.before_request(guard_request)
    app.after_request(renew_permanent_cookie)
    for group in (auth, knowledge, manage):
        prefix = "/api" + (group.bp.url_prefix or "")
        app.register_blueprint(group.bp, url_prefix=prefix)
    system.register_routes(app)
