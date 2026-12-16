"""Exercise a fresh local site using Chromium. Install Playwright separately."""
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from wsgiref.simple_server import WSGIRequestHandler, make_server

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
SCREENSHOTS = os.getenv("PASHUDHAN_SCREENSHOTS")


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


def launch(base, images):
    from django.core import mail
    from base64 import b64decode
    from accounts.tests import PASSWORD

    password="Browser-Test-804!Local"
    with sync_playwright() as driver:
        browser=driver.chromium.launch(executable_path=os.getenv("PASHUDHAN_BROWSER_EXECUTABLE"),headless=True)
        page=browser.new_page(viewport={"width":1440,"height":960}, permissions=["geolocation"],
                              geolocation={"latitude":13.01,"longitude":77.59})
        page.set_default_timeout(10000)
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("response",lambda response:errors.append(f"HTTP {response.status}: {response.url}") if response.status>=500 else None)

        tile = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/qG0AAAAASUVORK5CYII=")
        page.route("https://tile.openstreetmap.org/**",lambda route: route.fulfill(content_type="image/png",body=tile))
        lookup = {"state":"Maharashtra","district":"Pune","locality":"Pune","taluka":"Pune City",
                  "pin":"411011","street":"","address":"Pune, Maharashtra, 411011","area":"Pune","exact":False}
        page.route("**/maps/reverse/",lambda route: route.fulfill(json={"location":lookup}))

        jaipur = {"state":"Rajasthan","district":"Jaipur","locality":"Jaipur",
                  "taluka":"","pin":"302001","street":"","address":"Jaipur, Rajasthan, 302001",
                  "area":"Jaipur, Rajasthan","exact":False}
        page.route("**/maps/search/",lambda route: route.fulfill(json={"results":[{
            "point":{"lat":"26.912434","lon":"75.787271"},"label":"Jaipur, Rajasthan","location":jaipur,
        }]}))

        def pin_map():
            picker = page.locator("[data-map-picker]")
            if not picker.evaluate("(element) => element.open"):
                picker.locator("summary").click()
            page.get_by_role("button",name="Pin map center",exact=True).click()
            page.get_by_text("Pin saved. Area details filled.",exact=False).wait_for()
            assert page.locator('[name="map_latitude"]').input_value()
            assert page.locator(".leaflet-marker-icon").count() == 1

        def visit(path):
            response=page.goto(base+path,wait_until="load")
            assert response.status==200,(path,response.status)

        def fill(name,value):
            page.locator(f'[name="{name}"]').fill(value)

        def submit(text):
            page.get_by_role("button",name=text,exact=True).click()

        def sign_in(email, secret, path="/accounts/login/"):
            visit(path)
            fill("email",email)
            fill("password",secret)
            submit("Sign in")

        def sign_out():
            if not page.locator(".workspace-sidebar").count():
                visit("/dashboard/")
            submit("Sign out")

        def language(code):
            page.locator(".language-menu").first.locator("summary").click()
            page.locator(f'[name="language"][value="{code}"]').click()

        visit("/")
        page.get_by_role("link",name="Staff access",exact=True).click()
        page.get_by_role("link",name="Listing Reviewer registration",exact=True).click()
        assert page.locator('[name="invitation"]').is_visible()
        visit("/accounts/staff/")
        page.locator("main").get_by_role("link",name="Administrator sign in",exact=True).click()
        assert page.locator('[name="password"]').is_visible()
        visit("/")
        assert "India" in page.locator("h1").inner_text()
        assert page.locator(".hero-visual img").evaluate("(image) => image.complete && image.naturalWidth > 0")
        if SCREENSHOTS:
            page.screenshot(path=Path(SCREENSHOTS)/"homepage-desktop.png")
        for code, expected in (("mr","बाजारपेठ"),("hi","बाज़ार"),("en","marketplace")):
            language(code)
            assert expected in page.locator("h1").inner_text()
            for width in (360,768,1440):
                page.set_viewport_size({"width":width,"height":960})
                assert page.evaluate("document.documentElement.scrollWidth")<=width,(code,width)
        if SCREENSHOTS:
            page.set_viewport_size({"width":360,"height":780})
            page.screenshot(path=Path(SCREENSHOTS)/"homepage-mobile.png")
            page.set_viewport_size({"width":1440,"height":960})
        fill("q","fresh cow")
        page.locator("[data-suggestions-results] a").first.wait_for()
        submit("Search")
        assert "Fresh Cow Milk" in page.locator("main").inner_text()

        visit("/accounts/signup/")
        email="browser.member@example.test"
        page.locator("[data-map-picker] summary").click()
        page.locator("[data-map-query]").fill("Jaipur")
        submit("Find place")
        submit("Jaipur, Rajasthan")
        assert page.locator('[name="state"]').input_value()=="Rajasthan"
        assert page.locator('[name="pin"]').input_value()=="302001"
        for name,value in {"full_name":"Browser Member","email":email,"phone":"9876543210","district":"Jaipur",
                           "locality":"Jaipur","password1":password,"password2":password}.items():
            fill(name,value)
        page.locator('[name="accept_terms"]').check()
        submit("Create account")
        page.wait_for_url("**/buyer/")
        assert not getattr(mail,"outbox",[])
        visit("/accounts/profile/")
        assert page.locator('[name="map_latitude"]').input_value()=="26.912434"
        page.locator("[data-map-picker] summary").click()
        submit("Use my location")
        page.get_by_text("Pin saved. Area details filled.",exact=False).wait_for()
        assert page.locator('[name="map_latitude"]').input_value()=="13.010000"
        visit("/buyer/")
        assert page.locator("h1").inner_text()=="Buyer dashboard"
        page.set_viewport_size({"width":360,"height":780})
        menu = page.locator("[data-workspace-menu]")
        assert menu.evaluate("(menu) => !menu.open")
        menu.locator(":scope > summary").click()
        assert page.locator(".workspace-sidebar").get_by_role("link",name="My profile").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= 360
        page.set_viewport_size({"width":1440,"height":960})
        visit("/market/dairy/")
        page.get_by_role("link",name="Fresh Cow Milk",exact=True).click()
        submit("Add to cart")
        page.wait_for_url("**/buyer/cart/")
        page.get_by_role("link",name="Checkout",exact=True).click()
        page.locator('[name="acknowledge"]').check()
        submit("Place orders")
        page.wait_for_url(re.compile(r"/orders/\d+/$"))
        assert "Fresh Cow Milk" in page.locator("main").inner_text()
        seller_page = browser.new_page()
        seller_page.goto(base + "/accounts/login/")
        seller_page.locator('[name="email"]').fill("vivek@example.test")
        seller_page.locator('[name="password"]').fill(PASSWORD)
        seller_page.get_by_role("button", name="Sign in", exact=True).click()
        seller_page.get_by_role("button", name="Seller mode", exact=True).click()
        seller_page.goto(page.url)
        seller_page.locator('[name="pickup_instructions"]').fill("Collect at the farm gate; arrange a time in messages.")
        seller_page.get_by_role("button", name="Confirm order", exact=True).click()
        page.bring_to_front()
        page.get_by_text("Confirmed", exact=True).wait_for(timeout=18000)
        submit("Open conversation")
        fill("body", "My unsent reply stays in the editor.")
        seller_page.goto(page.url)
        seller_page.locator('[name="body"]').fill("Pickup is available this afternoon.")
        seller_page.get_by_role("button", name="Send message", exact=True).click()
        page.bring_to_front()
        page.get_by_text("Pickup is available this afternoon.", exact=True).wait_for(timeout=18000)
        assert page.locator('[name="body"]').input_value() == "My unsent reply stays in the editor."
        seller_page.close()
        submit("Seller mode")
        assert page.locator("h1").inner_text()=="Seller dashboard"
        page.locator(".workspace-sidebar").get_by_text("Create a listing", exact=True).click()
        page.locator(".workspace-sidebar").get_by_role("link",name="Farm equipment",exact=True).click()
        page.locator('[name="equipment_code"][value="PUMP"]').check()
        page.locator('[name="photos"]').set_input_files(images[:2])
        page.locator('[data-next]').click()
        for name,value in {"condition":"NEW","working_status":"WORKING","damage_status":"NONE"}.items():
            page.locator(f'[name="{name}"][value="{value}"]').check()
        page.locator('.wizard-step:not([hidden]) details summary').click()
        fill("brand","Test manufacturer")
        fill("model_name","Example model")
        page.locator('[data-next]').click()
        page.get_by_text("Use current location or select on map (optional)",exact=True).click()
        pin_map()
        if not page.locator("[data-location-fields]").evaluate("element => element.open"):
            page.locator("[data-location-fields] summary").click()
        for name,value in {"price":"2100","district":"Pune","locality":"Baramati","quantity":"2"}.items():
            fill(name,value)
        page.locator('[data-next]').click()
        page.locator('[name="consent"]').check()
        submit("Submit for review")
        page.wait_for_url(re.compile(r"/seller/listings/\d+/$"))
        assert "New Test manufacturer Water pump" in page.locator("h1").inner_text()
        assert page.get_by_text("Your listing has been sent for review.",exact=True).is_visible()
        sign_out()
        sign_in(os.environ["PASHUDHAN_ADMIN_EMAIL"],os.environ["PASHUDHAN_ADMIN_PASSWORD"],"/accounts/admin-login/")
        page.wait_for_url("**/admin-panel/")
        assert page.get_by_role("heading", name="Staff and accounts").is_visible()
        assert page.get_by_role("heading", name="Listing moderation").is_visible()
        assert page.locator('[data-live-panel="admin-queue"]').get_by_text("New Test manufacturer Water pump").is_visible()
        sign_out()
        sign_in(email,password)
        submit("Seller mode")
        if SCREENSHOTS:
            page.screenshot(path=Path(SCREENSHOTS)/"seller-dashboard.png")
        visit("/seller/listings/new/cow/")
        assert page.locator('[name="age_months"]').get_attribute("required") is None
        assert page.locator('[name="medical_record"]').count() == 0
        page.locator('[name="animal"][value="COW"]').check()
        page.locator('[name="breed"][value="Khillari"]').check()
        for angle, image in zip(("FRONT", "LEFT", "RIGHT", "REAR"), images):
            page.locator(f'[name="photo_{angle}"]').set_input_files(image)
        page.locator('[data-next]').click()
        for name,value in {"age_range":"2TO4","lactation":"DRY","health_status":"NONE"}.items():
            page.locator(f'[name="{name}"][value="{value}"]').check()
        page.locator('[data-next]').click()
        fill("price","50000")
        page.get_by_text("Use current location or select on map (optional)",exact=True).click()
        pin_map()
        submit("Use my location")
        page.get_by_text("Pin saved. Area details filled.",exact=False).wait_for()
        page.locator('[data-next]').click()
        page.locator('[name="consent"]').check()
        submit("Submit for review")
        page.wait_for_url(re.compile(r"/seller/listings/\d+/$"))
        assert page.get_by_text("Your listing has been sent for review.",exact=True).is_visible()
        sign_out()
        public_page = browser.new_page()
        public_page.goto(base + "/market/equipment/")
        assert public_page.get_by_role("link", name="New Test manufacturer Water pump", exact=True).count() == 0
        sign_in("reviewer@example.test", PASSWORD, "/accounts/reviewer-login/")
        page.wait_for_url("**/reviewer/")
        page.get_by_role("link",name="New Test manufacturer Water pump",exact=True).click()
        submit("Claim task")
        fill("notes","Synthetic browser listing met test requirements.")
        submit("Approve listing")
        public_page.bring_to_front()
        public_page.get_by_role("link", name="New Test manufacturer Water pump", exact=True).wait_for(timeout=18000)
        public_page.close()
        sign_out()
        visit("/market/equipment/")
        assert "New Test manufacturer Water pump" in page.locator("main").inner_text()
        page.get_by_role("link",name="New Test manufacturer Water pump",exact=True).click()
        page.get_by_text("View approximate area on map",exact=True).click()
        assert page.locator("[data-map-approximate]").get_attribute("data-latitude")=="22.5"
        visit("/market/?state=Rajasthan")
        assert "Sahiwal Cow in Bikaner" in page.locator("main").inner_text()
        page.get_by_text("Show listings on map",exact=True).click()
        area = page.locator("[data-catalog-map] .leaflet-overlay-pane path")
        area.first.wait_for()
        assert area.count()==1
        sign_in(email,password)
        assert "Recent orders" in page.locator("main").inner_text()
        assert not errors,errors
        browser.close()


def main():
    # Isolate all database, media and mail for the browser test.
    with TemporaryDirectory(prefix="pashudhan-browser-") as temp:
        os.environ.update(DEBUG="1",REQUIRE_EMAIL_VERIFICATION="0",DATABASE_ENGINE="sqlite",DATABASE_PATH=str(Path(temp)/"browser.sqlite3"),
            MEDIA_ROOT=str(Path(temp)/"media"),ALLOWED_HOSTS="localhost,127.0.0.1,testserver",
            PASHUDHAN_ADMIN_EMAIL="operator@example.test",PASHUDHAN_ADMIN_PASSWORD="Smoke-Operator-551!Local")
        for command in (("migrate","--noinput"),("bootstrap_admin",)):
            subprocess.run([sys.executable,str(ROOT/"manage.py"),*command],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        from config.wsgi import application
        from django.contrib.staticfiles.handlers import StaticFilesHandler
        from django.test import override_settings
        from accounts.models import User
        from market.tests import create_test_market
        create_test_market(User.objects.get(role=User.Role.ADMIN))
        images = []
        for color in ("red", "green", "blue", "orange"):
            image = Path(temp, f"{color}.png")
            Image.new("RGB", (80, 80), color).save(image)
            images.append(image)
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            with make_server("127.0.0.1",0,StaticFilesHandler(application),handler_class=QuietHandler) as server:
                thread=Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    launch(f"http://127.0.0.1:{server.server_port}", images)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
                    from django.db import connections
                    connections.close_all()
    print("Browser smoke passed: responsive role sidebars, multilingual pages, signup, maps, checkout, administrator overview, listing approval, and automatic catalog, order and conversation updates.")


if __name__=="__main__":
    main()
