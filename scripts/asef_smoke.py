"""Run only against an empty disposable local database. Requires Playwright and Chromium."""
import os
import re
import secrets
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

origin = "http://127.0.0.1:" + str(int(os.environ["TEST_PORT"]))
email = "buyer@example.invalid"
password = secrets.token_urlsafe(24)


def sql(query):
    result = subprocess.check_output([
        "docker", "exec", os.environ["TEST_DB"], "psql", "-U", "postgres",
        "-d", "agrimart", "-Atc", query,
    ], text=True)
    return result.strip()


def visit(browser, login=True):
    context = browser.new_context()
    page = context.new_page()
    context.set_default_timeout(12000)
    context.route("**/*", lambda route: route.continue_()
               if route.request.url.startswith(origin + "/") else route.abort())
    page.on("pageerror", lambda error: print("Browser error", error.name))
    if login:
        page.goto(origin + "/login")
        page.get_by_placeholder("Enter mobile number or email").fill(email)
        page.locator('input[type="password"]').fill(password)
        with page.expect_response("**/auth/login/") as response:
            page.locator('form button[type="submit"]').click()
        assert response.value.status == 200
        page.wait_for_url("**/farmer/dashboard")
        page.wait_for_function("() => !!localStorage.getItem('agrimart_token')")
        # Observe only requests initiated by the new document. A dashboard
        # response may arrive while navigating away and have no body.
        page.close()
        page = context.new_page()
    with page.expect_response("**/api/v1/cart/") as response:
        page.goto(origin + ("/catalog" if login else "/"))
    assert response.value.status == 200
    return page, response.value.json()


def add(page):
    with page.expect_response("**/cart/items/") as response:
        page.get_by_role("button", name=re.compile("^Add (?:.* )?[Tt]o [Cc]art")).first.click()
    assert response.value.status == 201, response.value.status
    assert response.value.json()["item_count"] == 1


if __name__ == "__main__":
    if not __debug__ or os.environ.get("DISPOSABLE_TEST") != "1":
        raise SystemExit("Requires DISPOSABLE_TEST=1 and enabled assertions")
    assert sql("SELECT count(*) FROM accounts_user") == "0"
    with sync_playwright() as pw:
        client = pw.request.new_context(base_url=origin)
        registered = client.post("/api/v1/auth/register/", max_redirects=0, data={
            "email": email, "phone": "9988776655", "password": password,
            "full_name": "Test Farmer", "district": "Dakshina Kannada",
            "taluk": "Kadaba", "village": "102 Nekkilady", "role": "Farmer",
        })
        assert registered.status == 200, registered.status
        client.dispose()
        print("Registration passed")
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        guest, cart = visit(browser, False)
        assert cart["item_count"] == 0
        add(guest)
        with guest.expect_response("**/api/v1/cart/") as response:
            guest.reload()
        assert response.value.json()["item_count"] == 1
        guest.context.close()
        print("Guest persistence passed")
        buyer, cart = visit(browser)
        assert cart["item_count"] == 0
        add(buyer)
        assert sql("SELECT quantity FROM cart_cartitem i JOIN cart_cart c ON i.cart_id=c.id "
                   "JOIN accounts_user u ON u.id=c.user_id WHERE u.email='buyer@example.invalid'") == "1"
        buyer.context.close()
        page, cart = visit(browser)
        assert cart["item_count"] == 1
        print("Fresh login and database ownership passed")
        page.goto(origin + "/checkout")
        inputs = page.locator('input:not([type="radio"]):visible')
        for index, value in enumerate(["Test Buyer", "9988776655", "Test Farm", "Mysuru", "Karnataka", "570001"]):
            inputs.nth(index).fill(value)
        with page.expect_response(lambda r: urlsplit(r.url).path == "/api/v1/orders/"
                                  and r.request.method == "POST") as response:
            page.get_by_role("button", name=re.compile("Confirm Order")).click()
        assert response.value.status == 201, response.value.status
        page.get_by_text("Order Confirmed!").wait_for()
        assert sql("SELECT count(*) FROM orders_order WHERE status='CONFIRMED'") == "1"
        assert sql("SELECT sum(stock_quantity) FROM products_product") == "59"
        assert sql("SELECT count(*) FROM cart_cartitem i JOIN cart_cart c ON i.cart_id=c.id "
                   "WHERE c.user_id IS NOT NULL") == "0"
        print("Checkout, cart clearing and inventory passed")
        browser.close()
