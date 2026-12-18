#!/usr/bin/env python3
"""Smoke-test the built web app through Vite's production preview server."""

from __future__ import annotations

import html.parser
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
DIST_INDEX = WEB_ROOT / "dist" / "index.html"
NODE_BROWSER_SMOKE = r"""
import assert from 'node:assert/strict'
import { existsSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

let chromium
try {
  ({ chromium } = await import('@playwright/test'))
} catch (error) {
  process.stderr.write(`Playwright unavailable: ${error.message}\n`)
  process.exit(1)
}

let browser
try {
  const launchOptions = { headless: true }
  const expectedExecutable = chromium.executablePath()
  const sharedBrowserRoot = process.env.PLAYWRIGHT_BROWSERS_PATH
  if (!existsSync(expectedExecutable) && sharedBrowserRoot && sharedBrowserRoot !== '0') {
    const candidates = readdirSync(sharedBrowserRoot, { withFileTypes: true })
      .filter(entry => entry.isDirectory() && /^chromium-\d+$/.test(entry.name))
      .sort((left, right) => Number(right.name.slice('chromium-'.length)) - Number(left.name.slice('chromium-'.length)))
      .flatMap(entry => [
        join(sharedBrowserRoot, entry.name, 'chrome-linux64', 'chrome'),
        join(sharedBrowserRoot, entry.name, 'chrome-linux', 'chrome'),
        join(sharedBrowserRoot, entry.name, 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'),
        join(sharedBrowserRoot, entry.name, 'chrome-win64', 'chrome.exe'),
        join(sharedBrowserRoot, entry.name, 'chrome-win', 'chrome.exe'),
      ])
    const sharedExecutable = candidates.find(existsSync)
    if (sharedExecutable) {
      launchOptions.executablePath = sharedExecutable
      process.stdout.write(`Using shared Chromium executable: ${sharedExecutable}\n`)
    }
  }
  browser = await chromium.launch(launchOptions)
} catch (error) {
  process.stderr.write(`Chromium unavailable: ${error.message}\n`)
  process.exit(1)
}

const baseUrl = process.argv[1]
const browserErrors = []
try {
  const page = await browser.newPage()
  page.on('console', message => {
    if (message.type() === 'error') browserErrors.push(`console: ${message.text()}`)
  })
  page.on('pageerror', error => browserErrors.push(`pageerror: ${error.message}`))
  page.on('response', response => {
    if (response.status() >= 500) browserErrors.push(`HTTP ${response.status()}: ${response.url()}`)
  })

  await page.goto(baseUrl, { waitUntil: 'networkidle', timeout: 30_000 })
  assert.equal(await page.getByRole('heading', { level: 1 }).innerText(), '校园助手')
  await page.locator('[data-tab="schedule"]').click()
  assert.equal(await page.locator('#schedule h2').innerText(), '课表与考试安排')
  await page.locator('[data-tab="class-calendar"]').click()
  await page.locator('#ct-import-title').waitFor({ state: 'visible', timeout: 10_000 })
  for (const selector of ['#ct-file', '#ct-class-list', '#ct-calendar']) {
    assert.ok(await page.locator(selector).count(), `missing class timetable element: ${selector}`)
  }

  await page.goto(`${baseUrl}?route=class-timetable`, { waitUntil: 'networkidle', timeout: 30_000 })
  await page.locator('#ct-import-title').waitFor({ state: 'visible', timeout: 10_000 })
  assert.equal(await page.locator('#ct-import-title').innerText(), '导入或更新课表')
  assert.deepEqual(browserErrors, [], 'browser console, page, and HTTP errors should be empty')
  process.stdout.write('Browser checks passed: home, schedule navigation, and class-timetable route.\n')
} finally {
  await browser.close()
}
"""


class BuildAssetParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.javascript: list[str] = []
        self.stylesheets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script" and attributes.get("src"):
            self.javascript.append(attributes["src"] or "")
        if tag == "link" and "stylesheet" in (attributes.get("rel") or "").split():
            href = attributes.get("href")
            if href:
                self.stylesheets.append(href)


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def read_response(url: str) -> tuple[int, str, bytes]:
    try:
        with urlopen(url, timeout=8) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read()


def wait_for_preview(process: subprocess.Popen[bytes], url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Vite preview exited early (code {process.returncode}):\n{log_path.read_text(errors='replace')}")
        try:
            status, _, _ = read_response(url)
            if status == 200:
                return
        except (OSError, URLError, TimeoutError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for Vite preview:\n{log_path.read_text(errors='replace')}")


def stop_preview(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=5)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.wait()


def preview_command(npm: str, port: int) -> list[str]:
    package = json.loads((WEB_ROOT / "package.json").read_text(encoding="utf-8"))
    arguments = ["--host", "127.0.0.1", "--port", str(port), "--strictPort"]
    if "preview" in package.get("scripts", {}):
        return [npm, "run", "preview", "--", *arguments]
    return [npm, "exec", "--", "vite", "preview", *arguments]


def check_http_assets(base_url: str) -> list[str]:
    for route in ("", "?route=class-timetable"):
        status, content_type, content = read_response(urljoin(base_url, route))
        if status != 200:
            raise RuntimeError(f"GET {route or '/'} returned HTTP {status}")
        if "text/html" not in content_type.lower():
            raise RuntimeError(f"GET {route or '/'} returned unexpected content type: {content_type}")
        if b"<div id=\"app\"></div>" not in content:
            raise RuntimeError(f"GET {route or '/'} did not return the built SPA entry point")

    parser = BuildAssetParser()
    parser.feed(DIST_INDEX.read_text(encoding="utf-8"))
    if not parser.javascript or not parser.stylesheets:
        raise RuntimeError("Built index.html must reference at least one JavaScript and CSS asset")

    checked: list[str] = []
    for kind, assets, expected_type in (
        ("JavaScript", parser.javascript, ("javascript", "ecmascript")),
        ("CSS", parser.stylesheets, ("text/css",)),
    ):
        for asset in assets:
            asset_url = urljoin(base_url, asset)
            status, content_type, content = read_response(asset_url)
            if status != 200:
                raise RuntimeError(f"{kind} asset {asset} returned HTTP {status}")
            if not any(value in content_type.lower() for value in expected_type):
                raise RuntimeError(f"{kind} asset {asset} returned unexpected content type: {content_type}")
            if not content:
                raise RuntimeError(f"{kind} asset {asset} was empty")
            checked.append(asset)
    return checked


def run_browser_smoke(node: str, base_url: str) -> str:
    try:
        result = subprocess.run(
            [node, "--input-type=module", "-e", NODE_BROWSER_SMOKE, base_url],
            cwd=WEB_ROOT,
            env=os.environ.copy(),
            text=True,
            capture_output=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Browser smoke timed out after 90 seconds") from error
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode != 0:
        raise RuntimeError(f"Browser smoke failed (exit {result.returncode}):\n{output}")
    return output


def main() -> int:
    npm = shutil.which("npm")
    if not npm:
        print("npm is required to start Vite preview.", file=sys.stderr)
        return 2

    build = subprocess.run(
        [npm, "run", "build"],
        cwd=WEB_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if build.returncode != 0:
        print("Web build failed:", file=sys.stderr)
        if build.stdout:
            print(build.stdout, file=sys.stderr, end="")
        if build.stderr:
            print(build.stderr, file=sys.stderr, end="")
        return build.returncode or 1
    if not DIST_INDEX.is_file():
        print("Web build completed without creating web-h5/dist/index.html.", file=sys.stderr)
        return 1
    print("Web production build passed.")

    port = free_port()
    base_url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="web-build-recovery-smoke-") as directory:
        log_path = Path(directory) / "vite-preview.log"
        with log_path.open("wb") as log_file:
            process = subprocess.Popen(
                preview_command(npm, port),
                cwd=WEB_ROOT,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=(os.name == "posix"),
            )
            try:
                wait_for_preview(process, base_url, log_path)
                assets = check_http_assets(base_url)
                print("HTTP checks passed: root, SPA timetable route, and built assets.")
                print("  assets: " + ", ".join(assets))
                node = shutil.which("node")
                if not node:
                    raise RuntimeError("Node.js is required for browser smoke coverage")
                print(run_browser_smoke(node, base_url))
                return 0
            except (OSError, RuntimeError, URLError, TimeoutError) as error:
                print(f"Web build recovery smoke failed: {error}", file=sys.stderr)
                log = log_path.read_text(encoding="utf-8", errors="replace").strip()
                if log:
                    print(log, file=sys.stderr)
                return 1
            finally:
                stop_preview(process)


if __name__ == "__main__":
    raise SystemExit(main())
