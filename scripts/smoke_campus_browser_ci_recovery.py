#!/usr/bin/env python3
"""Run the campus-events browser flow against an isolated local API and Vite app."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"
DEFAULT_STUDENT_ID = "campus-browser-recovery"

NODE_RUNNER = r"""
import { chromium, expect } from '@playwright/test'
import { writeFile } from 'node:fs/promises'

const apiUrl = process.env.SMOKE_API_URL
const webUrl = process.env.SMOKE_WEB_URL
const studentId = process.env.SMOKE_STUDENT_ID
const artifactDirectory = process.env.SMOKE_ARTIFACT_DIRECTORY
const timeout = Number(process.env.SMOKE_TIMEOUT_MS)
const diagnosticsPath = `${artifactDirectory}/browser-diagnostics.json`
const screenshotPath = `${artifactDirectory}/campus-events.png`
const screenshotNames = []
const pageErrors = []
const consoleErrors = []
const failedResponses = []
const requestFailures = []
const diagnostics = {
  status: 'running',
  studentId,
  apiUrl,
  webUrl,
  event: null,
  favoriteStates: [],
  screenshots: screenshotNames,
  pageErrors,
  consoleErrors,
  failedResponses,
  requestFailures,
  screenshot: screenshotPath,
  error: null,
}
let browser
let page
let failure
let eventId
let eventDate

expect.configure({ timeout: Math.min(timeout, 30_000) })

async function recordFavoriteState(stage) {
  const response = await fetch(
    `${apiUrl}/api/campus-events?student_id=${encodeURIComponent(studentId)}` +
    `&from_date=${encodeURIComponent(eventDate)}&to_date=${encodeURIComponent(eventDate)}`,
    { signal: AbortSignal.timeout(Math.min(timeout, 30_000)) },
  )
  if (!response.ok) throw new Error(`Favorite state check returned HTTP ${response.status}.`)
  const items = (await response.json()).items
  const item = items.find(candidate => candidate.id === eventId)
  if (!item || typeof item.is_favorite !== 'boolean') {
    throw new Error('The API did not return a boolean favorite state for the selected event.')
  }
  diagnostics.favoriteStates.push({ stage, is_favorite: item.is_favorite })
  return item.is_favorite
}

async function captureScreenshot(name) {
  const path = `${artifactDirectory}/campus-events-${name}.png`
  await page.screenshot({ path, fullPage: true, timeout: 5_000 })
  screenshotNames.push(path.split('/').at(-1))
}

try {
  const browserOptions = { headless: true }
  if (process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH) {
    browserOptions.executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
  }
  try {
    browser = await chromium.launch(browserOptions)
  } catch (error) {
    throw new Error(
      `Chromium is unavailable: ${error.message}. Install it with ` +
      '`npx playwright install chromium`, or set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH.',
    )
  }

  const context = await browser.newContext()
  page = await context.newPage()
  page.setDefaultTimeout(Math.min(timeout, 30_000))
  page.on('pageerror', error => pageErrors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error') {
      consoleErrors.push(`${message.text()} (${message.location().url})`)
    }
  })
  page.on('response', response => {
    if (response.status() >= 400) failedResponses.push(`${response.status()} ${response.url()}`)
  })
  page.on('requestfailed', request => {
    requestFailures.push(`${request.method()} ${request.url()}: ${request.failure()?.errorText ?? 'unknown error'}`)
  })

  const eventsResponse = await fetch(`${apiUrl}/api/campus-events?student_id=${encodeURIComponent(studentId)}`, {
    signal: AbortSignal.timeout(Math.min(timeout, 30_000)),
  })
  if (!eventsResponse.ok) throw new Error(`Campus events API returned HTTP ${eventsResponse.status}.`)
  const events = (await eventsResponse.json()).items
  if (!Array.isArray(events) || events.length === 0) throw new Error('Campus events API returned no sample events.')
  const event = events[0]
  eventId = event.id
  eventDate = event.date
  diagnostics.event = {
    id: event.id,
    title: event.title,
    date: event.date,
    start_time: event.start_time,
    end_time: event.end_time,
    location: event.location,
  }
  const expectedCount = events.filter(item => item.date === event.date).length

  await page.goto(`${webUrl}/?route=campus-events#student_id=${encodeURIComponent(studentId)}`)
  const form = page.locator('#campus-events-filter')
  const filteredCards = page.locator('.campus-event-card')
  await form.locator('[name="from_date"]').fill(event.date)
  await form.locator('[name="to_date"]').fill(event.date)
  await form.getByRole('button', { name: '筛选活动' }).click()
  await expect(filteredCards).toHaveCount(expectedCount)
  expect(await recordFavoriteState('initial')).toBe(false)
  await captureScreenshot('before-favorite')

  const favoriteButton = page.locator(`button[data-campus-event-favorite="${event.id}"]`)
  const card = favoriteButton.locator('xpath=ancestor::article')
  await expect(card).toBeVisible()
  await expect(card).toContainText(event.title)
  await expect(card).toContainText(event.start_time)
  await expect(card).toContainText(event.end_time)
  await expect(card).toContainText(event.location)
  await expect(favoriteButton).toHaveAccessibleName(`收藏：${event.title}`)
  await favoriteButton.click()
  await expect(favoriteButton).toHaveAttribute('aria-pressed', 'true')
  expect(await recordFavoriteState('after-favorite')).toBe(true)
  await captureScreenshot('favorited')

  await page.reload()
  await form.locator('[name="from_date"]').fill(event.date)
  await form.locator('[name="to_date"]').fill(event.date)
  await form.getByRole('button', { name: '筛选活动' }).click()
  await expect(filteredCards).toHaveCount(expectedCount)
  await expect(favoriteButton).toHaveAttribute('aria-pressed', 'true')
  await expect(favoriteButton).toHaveAccessibleName(`取消收藏：${event.title}`)
  expect(await recordFavoriteState('after-reload')).toBe(true)
  await captureScreenshot('favorite-persisted-after-reload')
  await favoriteButton.click()
  await expect(favoriteButton).toHaveAttribute('aria-pressed', 'false')
  await expect(favoriteButton).toHaveAccessibleName(`收藏：${event.title}`)
  expect(await recordFavoriteState('after-unfavorite')).toBe(false)
  await captureScreenshot('unfavorited')

  if (pageErrors.length || consoleErrors.length || failedResponses.length || requestFailures.length) {
    throw new Error('Browser diagnostics contain page errors, console errors, failed responses, or failed requests.')
  }
} catch (error) {
  failure = error instanceof Error ? error : new Error(String(error))
  diagnostics.error = failure.stack ?? failure.message
} finally {
  if (page) {
    try {
      await page.screenshot({ path: screenshotPath, fullPage: true, timeout: 5_000 })
      screenshotNames.push('campus-events.png')
    } catch (error) {
      diagnostics.screenshotError = error instanceof Error ? error.message : String(error)
    }
  }
  diagnostics.status = failure ? 'failed' : 'passed'
  await writeFile(diagnosticsPath, `${JSON.stringify(diagnostics, null, 2)}\n`)
  if (browser) await browser.close()
}

if (failure) {
  console.error(failure.stack ?? failure.message)
  process.exitCode = 1
} else {
  console.log(`Campus browser recovery passed for ${diagnostics.event.title} (${diagnostics.event.date}).`)
}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--timeout",
        type=float,
        default=90,
        metavar="SECONDS",
        help="maximum wait for each service and the browser run (default: 90)",
    )
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        help="directory for logs, diagnostics, screenshot, and the isolated database",
    )
    parser.add_argument(
        "--keep-artifacts",
        action="store_true",
        help="keep automatically-created artifacts after a successful run (failures are always kept)",
    )
    parser.add_argument(
        "--student-id",
        default=DEFAULT_STUDENT_ID,
        help=f"student ID used for the flow (default: {DEFAULT_STUDENT_ID})",
    )
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a finite number greater than zero")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", args.student_id):
        parser.error("--student-id must be 1-32 letters, digits, underscores, or hyphens")
    return args


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_process(
    command: list[str], cwd: Path, environment: dict[str, str], log_path: Path,
) -> subprocess.Popen:
    with log_path.open("w", encoding="utf-8") as output:
        return subprocess.Popen(
            command,
            cwd=cwd,
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            break
        if process.poll() is None:
            try:
                process.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                pass
        else:
            time.sleep(0.1)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.wait(timeout=5)


def wait_for_url(
    url: str, process: subprocess.Popen, description: str, timeout: float, log_path: Path,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"{description} exited with status {process.returncode}; see {log_path}."
            )
        try:
            with urlopen(url, timeout=min(2, timeout)) as response:
                if 200 <= response.status < 400:
                    return
        except (HTTPError, OSError, TimeoutError, URLError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {description} at {url}.")


def run_browser(
    api_url: str,
    web_url: str,
    student_id: str,
    artifact_directory: Path,
    timeout: float,
    environment: dict[str, str],
    log_path: Path,
) -> None:
    browser_environment = {
        **environment,
        "SMOKE_API_URL": api_url,
        "SMOKE_WEB_URL": web_url,
        "SMOKE_STUDENT_ID": student_id,
        "SMOKE_ARTIFACT_DIRECTORY": str(artifact_directory),
        "SMOKE_TIMEOUT_MS": str(max(1, int(timeout * 1000))),
    }
    process = start_process(
        ["node", "--input-type=module", "-e", NODE_RUNNER],
        WEB,
        browser_environment,
        log_path,
    )
    try:
        return_code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        stop_process(process)
        raise RuntimeError(f"Browser runner timed out after {timeout:g} seconds.") from error
    if return_code:
        raise RuntimeError(f"Browser runner failed with status {return_code}.")


def tail(path: Path, lines: int = 60) -> str:
    if not path.exists():
        return "(log not created)"
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(content[-lines:]) or "(log is empty)"


def main() -> int:
    args = parse_args()
    if not shutil.which("node") or not shutil.which("npm"):
        print("Node.js and npm must be installed and available on PATH.", file=sys.stderr)
        return 2
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        print("Playwright is not installed; run `npm ci` in web-h5 first.", file=sys.stderr)
        return 2

    auto_artifacts = args.artifact_dir is None
    artifact_directory = (
        Path(tempfile.mkdtemp(prefix="campus-browser-ci-recovery-"))
        if auto_artifacts
        else args.artifact_dir.expanduser().resolve()
    )
    artifact_directory.mkdir(parents=True, exist_ok=True)
    api_log = artifact_directory / "api.log"
    web_log = artifact_directory / "vite.log"
    browser_log = artifact_directory / "browser.log"
    database = artifact_directory / "campus.sqlite3"
    diagnostics_path = artifact_directory / "run-diagnostics.json"
    api_process = web_process = None
    failure: Exception | None = None
    api_exit_code = web_exit_code = None

    api_port, web_port = available_port(), available_port()
    while web_port == api_port:
        web_port = available_port()
    api_url = f"http://127.0.0.1:{api_port}"
    web_url = f"http://127.0.0.1:{web_port}"
    environment = {
        **os.environ,
        "CAMPUS_DB_PATH": str(database),
        "CAMPUS_CORS_ORIGINS": web_url,
        "VITE_API_BASE_URL": api_url,
    }

    try:
        api_process = start_process(
            [
                sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1",
                "--port", str(api_port), "--log-level", "info",
            ],
            ROOT,
            environment,
            api_log,
        )
        wait_for_url(f"{api_url}/api/health", api_process, "Campus API", args.timeout, api_log)
        web_process = start_process(
            [
                "npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(web_port),
                "--strictPort",
            ],
            WEB,
            environment,
            web_log,
        )
        wait_for_url(web_url, web_process, "Vite development server", args.timeout, web_log)
        run_browser(
            api_url, web_url, args.student_id, artifact_directory, args.timeout,
            environment, browser_log,
        )
        if api_process.poll() is not None or web_process.poll() is not None:
            raise RuntimeError("A service exited before the browser flow completed.")
    except Exception as error:
        failure = error
    finally:
        api_exit_code = api_process.poll() if api_process else None
        web_exit_code = web_process.poll() if web_process else None
        stop_process(web_process)
        stop_process(api_process)

    run_diagnostics = {
        "status": "failed" if failure else "passed",
        "student_id": args.student_id,
        "api_url": api_url,
        "web_url": web_url,
        "error": f"{type(failure).__name__}: {failure}" if failure else None,
        "api_exit_code": api_exit_code,
        "vite_exit_code": web_exit_code,
    }
    diagnostics_path.write_text(json.dumps(run_diagnostics, indent=2) + "\n", encoding="utf-8")

    if failure:
        print(f"Campus browser recovery failed: {failure}", file=sys.stderr)
        for label, path in (("API", api_log), ("Vite", web_log), ("Browser", browser_log)):
            print(f"\n--- {label} log: {path} ---", file=sys.stderr)
            print(tail(path), file=sys.stderr)
        print(f"\nArtifacts retained at: {artifact_directory}", file=sys.stderr)
        if (artifact_directory / "browser-diagnostics.json").exists():
            print(f"Browser diagnostics: {artifact_directory / 'browser-diagnostics.json'}", file=sys.stderr)
        print(f"Run diagnostics: {diagnostics_path}", file=sys.stderr)
        return 1

    print("Campus browser CI recovery smoke passed.")
    if not auto_artifacts or args.keep_artifacts:
        print(f"Artifacts: {artifact_directory}")
    else:
        shutil.rmtree(artifact_directory, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
