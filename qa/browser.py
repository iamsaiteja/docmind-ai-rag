"""No accounts created, no credentials submitted."""
import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    for width, height in [(390, 844), (1366, 768)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(os.getenv("QA_URL", "http://localhost:3000"), wait_until="domcontentloaded")
        def button(name):
            return page.get_by_role("button", name=name, exact=True)
        button("Create an account").click()
        expect(page.get_by_role("heading", name="Create your account")).to_be_visible()
        button("Back to sign in").click()
        button("Sign in").click()
        assert page.locator('input[name="email"]').evaluate("el => el.validity.valueMissing")
        expect(button("Continue as guest")).to_be_enabled()
        button("Forgot password?").click()
        expect(page.get_by_role("heading", name="Reset your password")).to_be_visible()
        expect(page.locator('input[name="password"]')).to_have_count(0)
        print(width, "passed")
        page.close()
    browser.close()
