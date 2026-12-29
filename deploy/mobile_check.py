"""Public demo check using synthetic data only. No saved browser profile or account secrets."""

import io
import json
import re
import secrets
import requests
from reportlab.pdfgen import canvas
from playwright.sync_api import sync_playwright

API = "https://docmind-12ms.onrender.com"
SITE = "https://docmind-mocha.vercel.app"
FILE = "QA-quote.pdf"
errors = []


def check(name, ok):
    print("CHECK", name, "PASS" if ok else "FAIL")
    if not ok:
        errors.append(name)


def test(page):
    page.set_default_timeout(90000)
    page.goto(SITE, wait_until="domcontentloaded")
    box = page.locator("textarea[placeholder]").last
    box.wait_for()
    check(
        "mobile width",
        page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
    )

    starters = [
        "Which files can I attach?",
        "How do I select a specific file?",
        "How do I add a photo?",
    ]
    check(
        "no premature summary",
        page.get_by_text("Summarize this document", exact=True).count() == 0,
    )
    for prompt in starters:
        page.get_by_role("button", name=prompt, exact=True).click(timeout=8000)
        check(prompt + " draft", box.input_value() == prompt)

    def ask(text, pattern, source=False):
        box.fill(text)
        with (
            page.expect_request(
                lambda req: req.url == API + "/chats" and req.method == "POST"
            ) as saved,
            page.expect_response(
                lambda r: r.url == API + "/ask-stream" and r.request.method == "POST"
            ) as res,
        ):
            box.press("Enter")
        r = res.value
        print(
            "HTTP",
            r.status,
            "general",
            r.request.post_data_json.get("general_if_empty"),
        )
        if not r.ok:
            check(text, False)
            return
        reply = saved.value.post_data_json["chats"][0]["messages"][-1]
        answer = reply["content"]
        refs = reply.get("sources", [])
        print("STEPS", reply.get("steps", []))
        print("REPLY", answer[:180], "sources", len(refs))
        page.wait_for_timeout(900)
        check(
            text,
            bool(re.search(pattern, answer, re.I))
            and reply["role"] == "assistant"
            and bool(re.search(pattern, page.locator("body").inner_text(), re.I)),
        )
        if source:
            check(
                "citation " + text,
                any(s["source"] == FILE and s["page"] == 1 for s in refs),
            )

    ask("Which files can I attach?", r"WebP")
    ask("How do I select a specific file?", r"Tap the filename")
    ask("How do I add a photo?", r"Camera")
    check(
        "no circular suggestions",
        page.get_by_text("Related questions", exact=True).count() == 0,
    )
    ask("What is Python? One short sentence.", r"programming|language")
    ask("What is concrete made of? One short sentence.", r"cement|aggregate")
    data = io.BytesIO()
    pdf = canvas.Canvas(data)
    pdf.drawString(80, 750, "Cement per bag INR 417")
    pdf.drawString(80, 720, "Steel per kg INR 68")
    pdf.save()
    with page.expect_response(
        lambda r: r.url == API + "/upload-pdf" and r.request.method == "POST"
    ) as uploaded:
        page.locator('input[accept="application/pdf,.pdf"]').set_input_files(
            dict(name=FILE, mimeType="application/pdf", buffer=data.getvalue())
        )
    upload = uploaded.value
    check("PDF upload", upload.ok)
    if not upload.ok:
        print("UPLOAD", upload.status, upload.text()[:140])
        return
    page.locator('button[title="QA-quote.pdf"]').wait_for()
    ask("What is the cement rate per bag?", r"417", True)
    ask("How much is steel per kg?", r"68", True)
    page.get_by_role("button", name="Agent mode", exact=True).click()
    ask("Find the lowest cement rate per bag using SQL.", r"417", True)


def main():
    creds = {
        "email": "qa-" + secrets.token_hex(9) + "@example.invalid",
        "password": secrets.token_urlsafe(24),
    }
    response = requests.post(API + "/auth/register", json=creds, timeout=150)
    response.raise_for_status()
    token = response.json()["token"]
    headers = {"Authorization": "Bearer " + token}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(
                viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True
            )
            page.add_init_script(
                "if(location.origin==="
                + json.dumps(SITE)
                + ")sessionStorage.setItem('docmind-account-token',"
                + json.dumps(token)
                + ")"
            )
            test(page)
            browser.close()
    finally:
        try:
            r = requests.delete(
                API + "/documents",
                params={"filename": FILE},
                headers=headers,
                timeout=30,
            )
            check("sample removed", r.status_code in (200, 404))
            chats = requests.get(API + "/chats", headers=headers, timeout=30).json()
            check("history saved", bool(chats["chats"]))
            r = requests.post(
                API + "/chats",
                headers=headers,
                json={"revision": chats["revision"], "chats": []},
                timeout=30,
            )
            check("history cleared", r.ok)
        finally:
            check(
                "logout",
                requests.post(API + "/auth/logout", headers=headers, timeout=30).ok,
            )
    if errors:
        raise SystemExit(str(errors))


if __name__ == "__main__":
    main()
