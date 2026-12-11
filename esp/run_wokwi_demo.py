"""Launch the AQ_Lite ESP32-S3 project on Wokwi Web in a live Chrome window."""

from pathlib import Path
import time
from playwright.sync_api import sync_playwright

ESP_DIR = Path(__file__).resolve().parent
SKETCH_STUB = "// AQ_Lite ESP32-S3 Firmware - setup() and loop() are in main_firmware.cpp\n"


def collect_upload_files() -> list[str]:
    files = []
    files.extend(sorted(str(p) for p in (ESP_DIR / "include").glob("*.h")))
    files.extend(sorted(str(p) for p in (ESP_DIR / "src").glob("*.cpp")))
    files.extend(sorted(str(p) for p in (ESP_DIR / "chips").iterdir() if p.is_file()))
    return files


def set_monaco_model(page, uri_suffix: str, text: str) -> None:
    ok = page.evaluate(
        """([suffix, content]) => {
            const m = window.monaco.editor.getModels().find(x => x.uri.toString().endsWith(suffix));
            if (!m) return false;
            m.setValue(content);
            return true;
        }""",
        [uri_suffix, text],
    )
    if not ok:
        raise RuntimeError(f"Monaco model {uri_suffix!r} not found")


def main() -> None:
    upload_files = collect_upload_files()
    diagram_text = (ESP_DIR / "diagram.json").read_text(encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--start-maximized"],
        )
        context = browser.new_context(no_viewport=True)
        page = context.new_page()

        print("Opening https://wokwi.com/projects/new/esp32-s3 ...")
        page.goto("https://wokwi.com/projects/new/esp32-s3", wait_until="domcontentloaded", timeout=45000)
        page.locator('button[aria-label="Start the simulation"]').wait_for(state="visible", timeout=35000)
        page.wait_for_function(
            "() => Boolean(window.monaco && window.monaco.editor.getModels().length > 0)",
            timeout=30000,
        )
        page.wait_for_timeout(1200)

        set_monaco_model(page, "sketch.ino", SKETCH_STUB)

        page.locator('button[class*="tabs_dropdown"]').first.click()
        page.wait_for_timeout(400)
        with page.expect_file_chooser(timeout=10000) as fc_info:
            page.locator("text=Upload file(s)...").first.click()
        fc_info.value.set_files(upload_files)
        print(f"Uploaded {len(upload_files)} firmware/chip files.")
        page.wait_for_timeout(3000)

        page.locator('button:has-text("diagram.json")').first.click()
        page.wait_for_timeout(800)
        set_monaco_model(page, "diagram.json", diagram_text)
        page.wait_for_timeout(1000)

        # Bypass deep sleep only inside Wokwi's browser session to avoid Wokwi's TG1WDT reset bug
        fw_cfg_tab = page.locator('button:has-text("firmware_config.h")')
        if fw_cfg_tab.count() > 0:
            fw_cfg_tab.first.click()
            page.wait_for_timeout(400)
            fw_cfg_text = (ESP_DIR / "include" / "firmware_config.h").read_text(encoding="utf-8")
            set_monaco_model(page, "firmware_config.h", "#define AQ_SIM_NO_DEEP_SLEEP 1\n" + fw_cfg_text)
            page.wait_for_timeout(400)

        # Zoom out & pan on the simulation canvas so all sensors and full 320x240 LCD fit cleanly
        zoom_btn = page.locator('button[aria-label="Zoom, grid, and more"]')
        if zoom_btn.count() > 0:
            for _ in range(10):
                canvas_w = page.evaluate(
                    """() => {
                        const c = Array.from(document.querySelectorAll('canvas')).find(x => x.width === 320 && x.height === 240);
                        return c ? c.getBoundingClientRect().width : null;
                    }"""
                )
                if canvas_w is not None and canvas_w <= 290:
                    break
                while page.locator(".MuiBackdrop-root").count() > 0:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(120)
                zoom_btn.first.click()
                page.wait_for_timeout(150)
                zo = page.locator(".MuiPopover-root li").filter(has_text="Zoom out")
                if zo.count() == 0:
                    break
                zo.first.click()
                page.wait_for_timeout(150)
            while page.locator(".MuiBackdrop-root").count() > 0:
                page.keyboard.press("Escape")
                page.wait_for_timeout(120)

            bounds = page.evaluate(
                """() => {
                    const c = Array.from(document.querySelectorAll('canvas')).find(x => x.width === 320 && x.height === 240);
                    const r = c ? c.getBoundingClientRect() : null;
                    return r ? { right: r.right, y: r.y, vw: window.innerWidth } : null;
                }"""
            )
            if bounds and bounds["right"] > bounds["vw"] - 30:
                dx = int(round((bounds["vw"] - 35) - bounds["right"]))
                dy = int(round(290 - bounds["y"])) if bounds["y"] > 340 else 0
                anchor_x = int(bounds["vw"] * 0.75)
                page.mouse.move(anchor_x, 140)
                page.mouse.down()
                page.mouse.move(anchor_x + dx, 140 + dy, steps=12)
                page.mouse.up()
                page.wait_for_timeout(200)

        page.locator('button[aria-label="Start the simulation"]').click()
        print("Simulation started. Close the Chrome window when you are done.")

        while browser.is_connected() and len(browser.contexts) > 0:
            if len(context.pages) == 0 or page.is_closed():
                break
            time.sleep(1.0)


if __name__ == "__main__":
    main()
