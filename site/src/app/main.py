import os
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.app import (account, auth, catalog, chat_routes, customer_routes, order_routes, payment_routes,
                     user_admin_routes, vendor_routes)
from src.app.catalog import PHOTO_DIRECTORY, Product, find_product, search_products


APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"
TEMPLATES = Jinja2Templates(directory=APP_DIR / "templates")

# The interactive API docs are off in production (set ENABLE_DOCS=1 on your computer to use them).
_docs = os.environ.get("ENABLE_DOCS") == "1"
app = FastAPI(
    title="Eko-Webs Demo", version="0.4.0",
    docs_url="/docs" if _docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs else None,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/product-images", StaticFiles(directory=PHOTO_DIRECTORY), name="product-images")

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    ),
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


ERROR_TEXT = {
    404: ("Page not found", "That page doesn't exist, or it has moved. Let's get you back to the phones."),
    405: ("That doesn't work here", "This page can't be used that way."),
}


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
    """Browsers get a friendly page; scripts and /api/ calls keep the short JSON answer.

    The text is fixed: it never repeats the address or any internal detail.
    """
    wants_page = (request.method == "GET" and not request.url.path.startswith("/api/")
                  and "text/html" in request.headers.get("accept", ""))
    if not wants_page:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
    title, message = ERROR_TEXT.get(exc.status_code, ("Something went wrong", "Please try again in a moment."))
    response = TEMPLATES.TemplateResponse(
        request=request, name="error.html", status_code=exc.status_code,
        context={"active_page": "error", "code": exc.status_code, "title": title, "message": message},
    )
    response.headers["Cache-Control"] = "no-store"
    return response


# Order matters: the last middleware added runs first. Headers must wrap the login check
# so that redirects and 403 pages also get the security headers.
app.middleware("http")(auth.authorize)
app.include_router(account.router)
app.include_router(order_routes.router)
app.include_router(payment_routes.router)
app.include_router(chat_routes.router)
app.include_router(user_admin_routes.router)
app.include_router(vendor_routes.router)
app.include_router(customer_routes.router)


@app.middleware("http")
async def add_security_headers(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/static/"):
        # Browsers must re-check our scripts and styles after every deploy
        # (304 Not Modified keeps it cheap), otherwise old JS runs with new pages.
        response.headers["Cache-Control"] = "no-cache"
    return response


class ProductList(BaseModel):
    products: list[Product]


@app.get("/", include_in_schema=False)
async def home(request: Request):
    featured = find_product("iphone-17e") or catalog.PRODUCTS[0]
    featured_prices = [variant.pricePLN for variant in featured.variants]
    return TEMPLATES.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "home",
            "featured": featured,
            "featured_min_pln": f"{min(featured_prices) / 100:,.2f}".replace(",", " "),
        },
    )


@app.get("/shop", include_in_schema=False)
async def shop(request: Request):
    brands = sorted({product.brand for product in catalog.PRODUCTS})
    return TEMPLATES.TemplateResponse(
        request=request,
        name="shop.html",
        context={"active_page": "shop", "brands": brands, "product_count": len(catalog.PRODUCTS)},
    )


@app.get("/product/{product_id}", include_in_schema=False)
async def product_detail(request: Request, product_id: str):
    product = find_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    initial_variant = next((variant for variant in product.variants if variant.stock > 0), None)
    specifications = []
    labels = {
        "screenInches": "Display",
        "chip": "Processor",
        "mainCameraMP": "Main camera",
        "has5G": "5G connectivity",
        "os": "Operating system",
    }
    for key, value in product.specs.items():
        if key == "screenInches":
            value = f"{value:g}-inch"
        elif key == "mainCameraMP":
            value = f"{value} MP"
        elif key == "has5G":
            value = "Yes" if value else "No"
        elif key == "os":
            value = str(value).upper()
        specifications.append((labels.get(key, key), value))
    return TEMPLATES.TemplateResponse(
        request=request,
        name="product.html",
        context={
            "active_page": "shop",
            "product": product,
            "initial_variant": initial_variant,
            "initial_price_pln": (
                f"{initial_variant.pricePLN / 100:,.2f}".replace(",", " ")
                if initial_variant
                else None
            ),
            "specifications": specifications,
        },
    )


@app.get("/bag", include_in_schema=False)
async def bag(request: Request):
    return TEMPLATES.TemplateResponse(request=request, name="bag.html", context={"active_page": "bag"})


@app.get("/checkout", include_in_schema=False)
async def checkout(request: Request):
    return account.render(request, "checkout.html", active_page="bag")


@app.get("/approach", include_in_schema=False)
async def approach(request: Request):
    return TEMPLATES.TemplateResponse(
        request=request,
        name="approach.html",
        context={"active_page": "approach"},
    )


@app.get("/contact", include_in_schema=False)
async def contact(request: Request):
    return TEMPLATES.TemplateResponse(
        request=request,
        name="contact.html",
        context={"active_page": "contact"},
    )


@app.get("/privacy", include_in_schema=False)
async def privacy(request: Request):
    return TEMPLATES.TemplateResponse(
        request=request,
        name="privacy.html",
        context={"active_page": "privacy"},
    )


@app.get("/api/products", response_model=ProductList)
async def list_products(
    q: Annotated[str, Query(max_length=100)] = "",
    brand: Annotated[str | None, Query(max_length=40)] = None,
):
    return {"products": search_products(q, brand)}


@app.get("/api/products/{product_id}", response_model=Product)
async def get_product(product_id: str) -> Product:
    product = find_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
