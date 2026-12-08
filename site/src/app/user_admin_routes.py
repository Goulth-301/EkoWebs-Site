"""Admin page to decide who is a vendor.

- Only admins reach /admin/... (see auth.decide).
- An admin can switch an account between "customer" and "vendor".
- Admin roles are NOT changed here (only with scripts/make_admin.py),
  and nobody can change their own role.
- After a change the person's sessions end, so the new role applies at their next sign-in.
"""
import re

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from src.app import auth
from src.app.account import render

router = APIRouter()
ASSIGNABLE_ROLES = ("customer", "vendor")
UID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
DONE_MESSAGE = "Role updated. The person must sign in again to use it."


def users_page(request: Request, status: int = 200, error: str | None = None, notice: str | None = None):
    accounts: list[dict] = []
    try:
        accounts = auth.list_accounts()
    except Exception as exc:
        auth.log.error("SECURITY event=list_users outcome=unavailable reason=%s", type(exc).__name__)
        error, status = "The user list is temporarily unavailable. Please try again later.", 503
    return render(request, "admin_users.html", status, accounts=accounts, me=request.state.user.uid,
                  error=error, notice=notice, active_page="admin")


@router.get("/admin/users", include_in_schema=False)
async def admin_users(request: Request):
    notice = DONE_MESSAGE if request.query_params.get("done") == "1" else None
    return users_page(request, notice=notice)


@router.post("/admin/users/{uid}/role", include_in_schema=False)
async def change_role(request: Request, uid: str):
    admin = request.state.user
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("role_change", "csrf_rejected", request, email=admin.email, uid=admin.uid)
        return users_page(request, 403, error="Your form expired. Please try again.")

    new_role = form.get("role", "")
    if new_role not in ASSIGNABLE_ROLES or not UID_RE.match(uid):
        auth.log_event("role_change", "invalid", request, email=admin.email, uid=admin.uid)
        return users_page(request, 422, error="That change is not allowed.")
    if uid == admin.uid:
        auth.log_event("role_change", "self_change_denied", request, email=admin.email, uid=admin.uid)
        return users_page(request, 403, error="You cannot change your own role.")

    try:
        target = next((account for account in auth.list_accounts() if account["uid"] == uid), None)
    except Exception as exc:
        auth.log.error("SECURITY event=role_change outcome=unavailable reason=%s", type(exc).__name__)
        return users_page(request, 503)
    if target is None:
        return users_page(request, 404, error="That account was not found.")
    if target["role"] == "admin":
        auth.log_event("role_change", "admin_target_denied", request, email=admin.email, uid=admin.uid)
        return users_page(request, 403, error="Admin roles are changed only with the admin script.")

    try:
        auth.set_role(uid, new_role)
    except Exception as exc:
        auth.log.error("SECURITY event=role_change outcome=failed reason=%s", type(exc).__name__)
        return users_page(request, 503, error="The role could not be changed. Please try again later.")

    auth.log_event("role_change", f"to_{new_role}", request, email=admin.email, uid=admin.uid)
    auth.log.info("SECURITY event=role_change target=%s role=%s by=%s", uid, new_role, admin.uid)
    return RedirectResponse("/admin/users?done=1", status_code=303)
