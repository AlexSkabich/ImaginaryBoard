import math

import asyncpg
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import queries
from ..config import BASE_DIR, settings
from ..db import get_conn
from ..uploads import delete_image, save_image

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

def client_ip(request: Request) -> str:
    return request.client.host if request.client else "0.0.0.0"

async def require_board(conn: asyncpg.Connection, code: str):
    board = await queries.get_board(conn, code)
    if board is None or board["is_hidden"]:
        raise HTTPException(404, "Board not found.")
    return board

async def prepare_post(
    conn: asyncpg.Connection,
    request: Request,
    comment: str,
    file: UploadFile | None,
):
    ip = client_ip(request)
    ban = await queries.active_ban(conn, ip)
    if ban:
        if ban["expires_at"] is None:
            until = "permanently"
        else:
            until = f"until {ban['expires_at']:%Y-%m-%d %H:%M}"
        raise HTTPException(
            403, f"You are banned {until}. Reason: {ban['reason']}"
        )
    comment = comment.strip()
    if len(comment) > settings.max_comment_len:
        raise HTTPException(
            400,
            f"Comment is longer than {settings.max_comment_len} characters.",
        )
    file_path = await save_image(file)
    if not comment and not file_path:
        raise HTTPException(400, "Write a comment or attach an image.")

    return ip, comment or None, file_path

@router.get("/")
async def index(request: Request, conn=Depends(get_conn)):
    boards = await queries.list_boards(conn)
    return templates.TemplateResponse(
        request, "index.html", {"boards": boards}
    )

@router.get("/{code}/")
async def board_page(
    request: Request,
    code: str,
    page: int = 1,
    conn=Depends(get_conn),
):
    board = await require_board(conn, code)
    per_page = settings.threads_per_page
    total = await queries.count_threads(conn, board["id"])
    pages = max(1, math.ceil(total / per_page))
    page = min(max(page, 1), pages)

    threads = await queries.list_threads(
        conn, board["id"], per_page, (page - 1) * per_page
    )
    ops = {
        row["thread_id"]: row
        for row in await queries.list_ops(
            conn, [thread["id"] for thread in threads]
        )
    }
    return templates.TemplateResponse(
        request,
        "board.html",
        {
            "board": board,
            "threads": threads,
            "ops": ops,
            "page": page,
            "pages": pages,
        },
    )

@router.post("/{code}/")
async def new_thread(
    request: Request,
    code: str,
    comment: str = Form(""),
    file: UploadFile | None = File(None),
    conn=Depends(get_conn),
):
    board = await require_board(conn, code)
    ip, comment, file_path = await prepare_post(
        conn, request, comment, file
    )
    try:
        thread_id = await queries.create_thread(
            conn, board["id"], ip, comment, file_path
        )
    except Exception:
        delete_image(file_path)
        raise

    return RedirectResponse(
        f"/{code}/res/{thread_id}", status_code=303
    )

@router.get("/{code}/res/{thread_id}")
async def thread_page(
    request: Request,
    code: str,
    thread_id: int,
    conn=Depends(get_conn),
):
    board = await require_board(conn, code)
    thread = await queries.get_thread(conn, board["id"], thread_id)
    if thread is None:
        raise HTTPException(404, "Thread not found.")
    posts = await queries.list_posts(conn, thread_id)
    return templates.TemplateResponse(
        request,
        "thread.html",
        {
            "board": board,
            "thread": thread,
            "posts": posts,
            "reported": request.query_params.get("reported") == "1",
        },
    )

@router.post("/{code}/res/{thread_id}")
async def reply(
    request: Request,
    code: str,
    thread_id: int,
    comment: str = Form(""),
    file: UploadFile | None = File(None),
    conn=Depends(get_conn),
):
    board = await require_board(conn, code)
    if await queries.get_thread(conn, board["id"], thread_id) is None:
        raise HTTPException(404, "Thread not found.")

    ip, comment, file_path = await prepare_post(
        conn, request, comment, file
    )
    try:
        post_id = await queries.create_reply(
            conn, thread_id, ip, comment, file_path
        )
    except Exception:
        delete_image(file_path)
        raise

    return RedirectResponse(
        f"/{code}/res/{thread_id}#p{post_id}", status_code=303
    )

@router.post("/{code}/report/{post_id}")
async def report_post(
    request: Request,
    code: str,
    post_id: int,
    reason: str = Form(...),
    conn=Depends(get_conn),
):
    board = await require_board(conn, code)
    reason = reason.strip()
    if len(reason) < 3 or len(reason) > 500:
        raise HTTPException(400, "Invalid report reason.")
    post = await queries.get_post_in_board(
        conn, board["id"], post_id
    )
    if post is None:
        raise HTTPException(404, "Post not found.")
    await queries.create_report(conn, post_id, reason)
    return RedirectResponse(
        f"/{code}/res/{post['thread_id']}?reported=1#p{post_id}",
        status_code=303,
    )
