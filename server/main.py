"""HTTP entry point for the Nebula University campus demonstration."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .agent import Agent
from .models import Chat, Comment, Like, Post
from .provider import Provider
from .services import ToolError, add_comment, create_post, like_post, list_posts
from .store import Store


def create_app(db_path=None, provider=None):
    store = Store(db_path or os.getenv("CAMPUS_DB_PATH", ".campus-data/campus.sqlite3"))
    agent = Agent(store, provider or Provider())

    @asynccontextmanager
    async def lifespan(_):
        store.initialize()
        yield

    application = FastAPI(title="Nebula University Campus Assistant", version="2.0.0", lifespan=lifespan)
    application.state.store = store
    origins = os.getenv("CAMPUS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    application.add_middleware(
        CORSMiddleware, allow_origins=[value.strip() for value in origins.split(",") if value.strip()],
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
    )

    @application.exception_handler(ToolError)
    async def tool_error(_: Request, exc: ToolError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @application.get("/api/health")
    def health():
        with store.connection() as db:
            db.execute("SELECT COUNT(*) FROM policies").fetchone()
        return {"status": "ok"}

    @application.post("/api/chat")
    def chat(args: Chat):
        return agent.chat(args.message, args.student_id)

    @application.post("/api/tools/{name}")
    def call_tool(name: str, arguments: dict):
        try:
            return agent.dispatch(name, arguments)
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_context=False, include_input=False)) from exc

    @application.get("/api/community/posts")
    def community(tag: str | None = Query(default=None, min_length=1, max_length=20)):
        with store.connection() as db:
            return list_posts(db, tag)

    @application.post("/api/community/posts", status_code=201)
    def publish(args: Post):
        with store.connection(write=True) as db:
            return create_post(db, args)

    @application.post("/api/community/posts/{post_id}/like")
    def like(post_id: int, args: Like):
        with store.connection(write=True) as db:
            return like_post(db, post_id, args)

    @application.post("/api/community/posts/{post_id}/comments", status_code=201)
    def comment(post_id: int, args: Comment):
        with store.connection(write=True) as db:
            return add_comment(db, post_id, args)

    return application


app = create_app()
