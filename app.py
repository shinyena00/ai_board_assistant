"""AI 게시판 도우미 Flask 앱."""

import os

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

import api
import db


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        MONGO_URI=os.environ.get("MONGO_URI", "mongodb://localhost:27017"),
        MONGO_DB=os.environ.get("MONGO_DB", "ai_board_assistant"),
    )
    app.json.ensure_ascii = False
    if config:
        app.config.update(config)

    db.init_db(app)
    app.register_blueprint(api.bp)

    @app.get("/")
    def page_list():
        return render_template("list.html")

    @app.get("/posts/<post_id>")
    def page_detail(post_id):
        return render_template("detail.html", post_id=post_id)

    @app.get("/write")
    def page_write():
        return render_template("write.html")

    @app.get("/assistant")
    def page_assistant():
        return render_template("assistant.html")

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        # API 경로의 404/405 등은 HTML 대신 JSON으로 응답한다.
        if request.path.startswith("/api/"):
            return jsonify(error=err.description), err.code
        return err

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=int(os.environ.get("PORT", 5000)))
