"""Friendly error pages that never leak details (secure error handling)."""
from conftest import login

PAGE = {"accept": "text/html"}


def test_unknown_page_shows_a_friendly_404_and_does_not_echo_the_address(client):
    login(client)
    response = client.get("/no-such-page-xyz", headers=PAGE)
    assert response.status_code == 404
    assert "Page not found" in response.text
    assert "no-such-page-xyz" not in response.text
    assert "Traceback" not in response.text and "detail" not in response.text.lower()


def test_unknown_product_page_is_the_same_friendly_404(client):
    response = client.get("/product/no-such-phone", headers=PAGE)
    assert response.status_code == 404 and "Page not found" in response.text


def test_scripts_and_api_calls_still_get_json_errors(client):
    api = client.get("/api/products/no-such-phone", headers=PAGE)
    assert api.status_code == 404 and api.json() == {"detail": "Product not found"}
    login(client)
    script = client.get("/no-such-page-xyz")  # no text/html in Accept
    assert script.status_code == 404 and script.json() == {"detail": "Not Found"}


def test_wrong_method_is_a_405_with_json(client):
    response = client.post("/shop")
    assert response.status_code == 405 and "detail" in response.json()


def test_logged_out_visitor_is_still_sent_to_login_for_unknown_pages(client):
    # deny by default: a stranger cannot tell which pages exist
    response = client.get("/no-such-page-xyz", headers=PAGE)
    assert response.status_code == 303 and response.headers["location"] == "/login"
