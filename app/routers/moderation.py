import hmac
import time

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import queries
from ..auth import COOKIE_NAME, create_session_token, read_session_token, verify_password
from ..config import BASE_DIR, settings
from ..db import get_conn

router = APIRouter(prefix="/mod", tags=["moderation"])
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

def get_session(request: Request):
    return read_session_token(request.cookies.get(COOKIE_NAME))

async def current_moderator(request: Request, conn):
    session = get_session(request)
    if session is None:
        return None, None
    moderator_id, csrf_token = session
    moderator = await queries.get_moderator_by_id(conn, moderator_id)
    return moderator, csrf_token

def check_csrf(expected: str | None, supplied: str) -> None:
    if not expected or not hmac.compare_digest(expected, supplied):
        raise HTTPException(403, "Session verification failed. Refresh the page and try again.")

async def moderator_or_redirect(request: Request, conn):
    moderator, csrf_token = await current_moderator(request, conn)
    if moderator is None:
        return None, None
    return moderator, csrf_token

def redirect_dashboard(message: str):
    return RedirectResponse(f"/mod/?message={message}", status_code=303)

@router.get("")
async def mod_root():
    return RedirectResponse("/mod/", status_code=307)

@router.get("/login")
async def login_page(request: Request, conn=Depends(get_conn)):
    moderator, _ = await current_moderator(request, conn)
    if moderator:
        return RedirectResponse("/mod/", status_code=303)
    return templates.TemplateResponse(request, "mod_login.html", {"error": None})

@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    conn=Depends(get_conn),
):
    username = username.strip()
    if len(username) > 100 or len(password) > 1024:
        moderator = None
    else:
        moderator = await queries.get_moderator(conn, username)
    if moderator is None or not verify_password(password, moderator["passwd_hash"]):
        return templates.TemplateResponse(
            request,
            "mod_login.html",
            {"error": "Incorrect username or password."},
            status_code=401,
        )
    cookie, _, expires_at = create_session_token(moderator["id"])
    response = RedirectResponse("/mod/", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        cookie,
        max_age=max(0, expires_at - int(time.time())),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/mod",
    )
    return response

@router.post("/logout")
async def logout(
    request: Request,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    response = RedirectResponse("/mod/login", status_code=303)
    response.delete_cookie(COOKIE_NAME, path="/mod")
    return response

@router.get("/")
async def dashboard(request: Request, conn=Depends(get_conn)):
    moderator, csrf_token = await moderator_or_redirect(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    reports = await queries.list_open_reports(conn)
    threads = await queries.list_recent_threads_for_mod(conn)
    bans = await queries.list_active_bans(conn)
    return templates.TemplateResponse(
        request,
        "mod_dashboard.html",
        {
            "moderator": moderator,
            "csrf_token": csrf_token,
            "reports": reports,
            "threads": threads,
            "bans": bans,
            "message": request.query_params.get("message"),
        },
    )

@router.post("/reports/{report_id}/dismiss")
async def dismiss_report(
    request: Request,
    report_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    updated = await queries.update_report_status(conn, report_id, "dismissed")
    if updated:
        await queries.log_mod_action(conn, moderator["id"], "dismiss_report", report_id)
    return redirect_dashboard("Report was declined." if updated else "The report has already been processed.")

@router.post("/reports/{report_id}/hide")
async def hide_reported_post(
    request: Request,
    report_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    report = await queries.get_report(conn, report_id)
    if report is None or report["status"] != "open":
        return redirect_dashboard("The report has already been processed, or the post could not be found.")

    await queries.set_post_hidden(conn, report["post_id"], True)
    await queries.update_report_status(conn, report_id, "resolved")
    await queries.log_mod_action(conn, moderator["id"], "hide_post", report["post_id"])
    return redirect_dashboard("Post is hidden.")

@router.post("/posts/{post_id}/ban")
async def ban_post_author(
    request: Request,
    post_id: int,
    duration: str = Form("24h"),
    reason: str = Form("Violation of imageboard's rules"),
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    post = await queries.get_post_for_moderation(conn, post_id)
    if post is None:
        return redirect_dashboard("Couldn't find the post")
    durations = {"1h": 1, "24h": 24, "7d": 168, "permanent": None}
    if duration not in durations:
        raise HTTPException(400, "Invalid ban duration.")
    reason = reason.strip()[:500] or "Violation of imageboard's rules"
    await queries.create_ban(
        conn,
        post["ip_addr"],
        reason,
        post_id=post_id,
        hours=durations[duration],
    )
    await queries.log_mod_action(conn, moderator["id"], f"ban_{duration}", post_id)
    return redirect_dashboard("The block has been applied.")

@router.get("/hidden")
async def hidden_posts(request: Request, conn=Depends(get_conn)):
    moderator, csrf_token = await moderator_or_redirect(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    posts = await queries.list_hidden_posts(conn)
    return templates.TemplateResponse(
        request,
        "mod_hidden.html",
        {"moderator": moderator, "csrf_token": csrf_token, "posts": posts},
    )

@router.post("/posts/{post_id}/restore")
async def restore_post(
    request: Request,
    post_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    changed = await queries.set_post_hidden(conn, post_id, False)
    if changed:
        await queries.log_mod_action(conn, moderator["id"], "restore_post", post_id)
    return RedirectResponse("/mod/hidden", status_code=303)

@router.post("/threads/{thread_id}/pin")
async def pin_thread(
    request: Request,
    thread_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    if await queries.set_thread_pinned(conn, thread_id, True):
        await queries.log_mod_action(conn, moderator["id"], "pin_thread", thread_id)
    return redirect_dashboard("Thread has been pinned")

@router.post("/threads/{thread_id}/unpin")
async def unpin_thread(
    request: Request,
    thread_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    if await queries.set_thread_pinned(conn, thread_id, False):
        await queries.log_mod_action(conn, moderator["id"], "unpin_thread", thread_id)
    return redirect_dashboard("Unpinned")

@router.post("/bans/{ban_id}/revoke")
async def revoke_ban_route(
    request: Request,
    ban_id: int,
    csrf_token: str = Form(...),
    conn=Depends(get_conn),
):
    moderator, expected_csrf = await current_moderator(request, conn)
    if moderator is None:
        return RedirectResponse("/mod/login", status_code=303)
    check_csrf(expected_csrf, csrf_token)
    if await queries.revoke_ban(conn, ban_id):
        await queries.log_mod_action(conn, moderator["id"], "revoke_ban", ban_id)
    return redirect_dashboard("The block has been released.")
