from __future__ import annotations

import click
from flask import Flask, jsonify, request
from flask_jwt_extended import JWTManager
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .config import Config
from .extensions import cors, db, jwt


def create_app(config_object=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object or Config)
    app.json.ensure_ascii = False

    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config.get("CORS_ORIGINS", [])}},
        supports_credentials=False,
    )

    from .api_admin import bp as admin_bp
    from .api_auth import bp as auth_bp
    from .api_students import bp as student_bp
    from .api_workflow import bp as workflow_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(workflow_bp)
    app.register_blueprint(admin_bp)

    register_cli(app)
    register_errors(app)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Cache-Control", "no-store" if request.path.startswith("/api/") else "public, max-age=300")
        return response

    if app.config.get("AUTO_SEED"):
        with app.app_context():
            db.create_all()
            from .services import seed_database

            seed_database(include_demo=app.config.get("SEED_DEMO", True))

    return app


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_command():
        """Create missing database tables without deleting existing data."""
        db.create_all()
        click.echo("Database tables are ready.")

    @app.cli.command("seed")
    @click.option("--demo/--no-demo", default=None, help="Whether to create sample business records.")
    def seed_command(demo):
        """Create idempotent initial accounts, rules, questionnaire and resources."""
        from .services import seed_database

        db.create_all()
        include_demo = app.config.get("SEED_DEMO", True) if demo is None else demo
        result = seed_database(include_demo=include_demo)
        click.echo(f"Seed completed: {result}")

    @app.cli.command("reset-db")
    @click.option("--yes", is_flag=True, help="Confirm destructive reset.")
    def reset_db_command(yes):
        """Drop and recreate all tables. Intended only for local development."""
        if not yes:
            raise click.ClickException("This command deletes all data. Re-run with --yes.")
        db.drop_all()
        db.create_all()
        click.echo("Database reset completed.")


def register_errors(app: Flask) -> None:
    @jwt.unauthorized_loader
    def missing_token(message):
        return jsonify({"message": "请先登录", "code": "missing_token"}), 401

    @jwt.invalid_token_loader
    def invalid_token(message):
        return jsonify({"message": "登录凭证无效", "code": "invalid_token"}), 401

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return jsonify({"message": "登录已过期，请重新登录", "code": "token_expired"}), 401

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"message": "接口不存在", "code": "not_found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify({"message": "请求方法不允许", "code": "method_not_allowed"}), 405

    @app.errorhandler(413)
    def file_too_large(_error):
        return jsonify({"message": "上传文件过大", "code": "file_too_large"}), 413

    @app.errorhandler(IntegrityError)
    def integrity_error(_error):
        db.session.rollback()
        return jsonify({"message": "数据冲突或违反唯一性约束", "code": "integrity_error"}), 409

    @app.errorhandler(SQLAlchemyError)
    def database_error(_error):
        db.session.rollback()
        app.logger.exception("Database error")
        return jsonify({"message": "数据库操作失败", "code": "database_error"}), 500

    @app.errorhandler(ValueError)
    def value_error(error):
        return jsonify({"message": str(error), "code": "validation_error"}), 400

    @app.errorhandler(Exception)
    def unhandled_error(error):
        app.logger.exception("Unhandled error")
        return jsonify({"message": "服务器内部错误", "code": "internal_error"}), 500
