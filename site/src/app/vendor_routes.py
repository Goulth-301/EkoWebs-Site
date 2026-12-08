"""Vendor area: staff who manage the catalog (role "vendor", admins too).

Access is checked in auth.decide: every path under /vendor needs the vendor or admin role.
Step 1 only adds the area itself; adding and editing products comes next.
"""
from fastapi import APIRouter, Request

from src.app.account import render

router = APIRouter()


@router.get("/vendor", include_in_schema=False)
async def vendor_home(request: Request):
    return render(request, "vendor.html", user=request.state.user, active_page="vendor")
