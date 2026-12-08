from flask import Blueprint

from controllers import auth

bp = Blueprint("auth", __name__, url_prefix="/auth")

bp.post("/login")(auth.login)
bp.post("/register")(auth.register)
bp.get("/me")(auth.me)
bp.post("/logout")(auth.logout)
bp.post("/password")(auth.password)

bp.cli.command("create-staff")(auth.create_staff)
