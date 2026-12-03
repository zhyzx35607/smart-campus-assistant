"""HTTP entry point for the Nebula University campus demonstration."""

import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from . import textbooks
from .agent import Agent
from .models import (
    Chat,
    Comment,
    Like,
    Post,
    TextbookListing,
    TextbookReservation,
    TextbookSeller,
)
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

    @application.get("/api/textbooks")
    def textbook_search(
        query: str | None = Query(default=None, min_length=1, max_length=100),
        status: Literal["available", "reserved", "sold"] | None = None,
    ):
        with store.connection() as db:
            return textbooks.search_textbooks(db, query, status)

    @application.post("/api/textbooks", status_code=201)
    def textbook_create(args: TextbookListing):
        with store.connection(write=True) as db:
            return textbooks.create_textbook(db, args)

    @application.get("/api/textbooks/mine")
    def textbook_mine(student_id: str = Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")):
        with store.connection() as db:
            return textbooks.my_textbooks(db, student_id)

    @application.get("/api/textbooks/reservations")
    def textbook_my_reservations(
        student_id: str = Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection() as db:
            return textbooks.my_reservations(db, student_id)

    @application.get("/api/textbooks/{listing_id}")
    def textbook_detail(listing_id: int):
        with store.connection() as db:
            return {"item": textbooks.get_textbook(db, listing_id)}

    @application.post("/api/textbooks/{listing_id}/reservations", status_code=201)
    def textbook_reserve(listing_id: int, args: TextbookReservation):
        with store.connection(write=True) as db:
            return textbooks.reserve_textbook(db, listing_id, args.buyer_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/cancel")
    def textbook_cancel(listing_id: int, reservation_id: int, args: TextbookReservation):
        with store.connection(write=True) as db:
            return textbooks.cancel_reservation(db, listing_id, reservation_id, args.buyer_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/release")
    def textbook_release(listing_id: int, reservation_id: int, args: TextbookSeller):
        with store.connection(write=True) as db:
            return textbooks.release_reservation(db, listing_id, reservation_id, args.seller_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/confirm")
    def textbook_confirm_handover(listing_id: int, reservation_id: int, args: TextbookSeller):
        with store.connection(write=True) as db:
            return textbooks.confirm_handover(db, listing_id, reservation_id, args.seller_id)

    return application


app = create_app()
