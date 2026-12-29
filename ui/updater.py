"""Download application releases from GitHub and apply them on the next start.

Source checkouts update through tools/update.py instead. Provider credentials are never
used to check for or download application updates. Updates are fetched only from GitHub's
official release API and asset URLs; no third-party update mirror is contacted.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("engine.update")      # written to engine.log with the engine's lines

DEFAULT_LATEST = "https://api.github.com/repos/{source}/releases/latest"


def https_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and not (parsed.username or parsed.password)
    except ValueError:
        return False


class DownloadError(OSError):
    """A network failure, kept separate from local file errors so only downloads retry."""


def download_chunks(http, link, headers):
    try:
        with http.stream("GET", link, headers=headers) as stream:
            if stream.status_code != 200:
                log.warning("the update file could not be downloaded (%s): %s", stream.status_code, link)
                return
            yield from stream.iter_bytes(1 << 20)
    except Exception as error:
        raise DownloadError(f"update download failed: {link}") from error


def asset_checksum(http, headers, release, asset) -> str:
    digest = str(asset.get("digest") or "").lower().removeprefix("sha256:")
    if digest:
        return digest
    manifest = next((item for item in release.get("assets") or []
                     if isinstance(item, dict) and item.get("name") == "SHA256SUMS.txt"), None)
    if manifest is None:
        return ""
    url = str(manifest.get("browser_download_url") or "")
    if not https_url(url):
        return ""
    try:
        answer = http.get(url, headers=headers)
        if answer.status_code != 200:
            return ""
        matches = []
        for line in answer.text.splitlines():
            match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line)
            if match and match[2] == asset.get("name"):
                matches.append(match[1].lower())
        return matches[0] if len(matches) == 1 else ""
    except Exception:
        log.warning("the update checksum manifest could not be read from %s", url)
        return ""


def program_file() -> Path | None:
    """The running .exe; None when started from source."""
    return Path(sys.executable) if getattr(sys, "frozen", False) else None


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:4])


def beside(program: Path, suffix: str) -> Path:
    return program.with_name(program.name + suffix)


def leftovers(program: Path) -> list[Path]:
    """The copies an update left behind: .old, and .old2/.old3 when that name was taken."""
    return sorted(program.parent.glob(program.name + ".old*"))


def clear_leftovers(program: Path) -> None:
    """Delete the copies an update left behind. One can still be held open by a copy of the
    program that is closing; that one waits for the next start."""
    for old in leftovers(program):
        try:
            old.unlink()
        except OSError:
            log.info("the old copy %s is still in use; it is removed next time", old.name)


def free_backup(program: Path) -> Path:
    """Where the running program is renamed to: .old, or .old2 and up when a copy of the
    program that is still running holds the plain name."""
    backup = beside(program, ".old")
    for number in range(2, 100):
        if not backup.exists():
            break
        backup = beside(program, f".old{number}")
    return backup


def remove(path: Path) -> None:
    """Throw a half-written file away; a locked one waits for the next start."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.info("%s cannot be removed yet", path.name)


def fresh_environment() -> dict:
    """The one-file program unpacks itself into a temporary folder and tells its own child
    processes where through environment variables. The new version must unpack itself again
    (that folder is deleted when this copy ends), so those variables are left out."""
    env = {name: value for name, value in os.environ.items()
           if not (name.startswith("_PYI") or name.startswith("_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def apply_pending(program: Path, launch=subprocess.Popen) -> bool:
    """At start, before the window: a finished download takes the program's place and is
    started. True = this copy should end now, the new version is starting."""
    clear_leftovers(program)               # left behind by the last update
    new = beside(program, ".new")
    if not new.exists():
        return False
    backup = free_backup(program)          # .old unless another copy still holds that name
    try:
        program.rename(backup)             # Windows lets a running program be renamed, not replaced
        try:
            new.rename(program)
        except OSError:
            backup.rename(program)         # put it back as it was
            raise
    except OSError:
        log.exception("the update could not be put in place")
        return False
    try:
        launch([str(program), *sys.argv[1:]], close_fds=True, env=fresh_environment())
    except OSError:
        log.exception("the updated program could not be started; restoring the previous version")
        program.rename(new)
        backup.rename(program)
        return False
    return True


class Updater:
    """Looks once for a newer version and downloads it, on a thread of its own.
    `on_ready(version)` is called (from that thread) when it is ready for the next start."""

    def __init__(self, program: Path, current: str, http=None, on_ready=lambda version: None):
        self.program = program
        self.current = current
        self._http = http
        self._on_ready = on_ready

    def start(self) -> None:
        threading.Thread(target=self._run, name="update", daemon=True).start()

    def _run(self) -> None:
        try:
            self.check()
        except Exception:
            log.exception("looking for an update failed")

    def release(self, http, headers: dict, source: str) -> dict | None:
        """The newest release GitHub describes."""
        url = DEFAULT_LATEST.format(source=source)
        try:
            answer = http.get(url, headers=headers)
        except Exception as error:                  # no route, TLS refused, timeout
            log.warning("no answer from %s: %s", url, error)
            return None
        if answer.status_code != 200:
            log.warning("%s answered %s", url, answer.status_code)
            return None
        try:
            release = answer.json()
        except ValueError:
            log.warning("%s did not answer with a release", url)
            return None
        if isinstance(release, dict):
            return release
        log.warning("%s did not answer with a release", url)
        return None

    def check(self) -> str:
        """The newer version now waiting for the next start, or "" when there is none."""
        from engine import services
        source = services.update_source()
        if not source:
            return ""
        http = self._http
        if http is None:
            import httpx
            http = httpx.Client(timeout=httpx.Timeout(20, read=60), follow_redirects=True)
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "VRChat-Translator"}
        release = self.release(http, headers, source)
        if release is None:
            log.info("no update server answered; the current version %s stays", self.current)
            return ""
        version = str(release.get("tag_name") or "").lstrip("vV")
        if not version:
            log.warning("the release answer has no version number")
            return ""
        asset = next((a for a in release.get("assets") or []
                      if str(a.get("name", "")).lower().startswith("vrchat-translator")
                      and str(a.get("name", "")).lower().endswith(".exe")), None)
        if version_tuple(version) <= version_tuple(self.current):
            log.info("version %s is the newest (%s is running)", version, self.current)
            return ""
        if asset is None:
            log.warning("the %s release has no program file attached to download", version)
            return ""
        size = int(asset.get("size") or 0)
        expected = asset_checksum(http, headers, release, asset)
        new = beside(self.program, ".new")
        if size <= 0 or not re.fullmatch(r"[0-9a-f]{64}", expected):
            log.warning("the %s release needs a positive size and valid SHA-256; update skipped", version)
            remove(new)
            return ""
        if new.exists() and new.stat().st_size == size and expected:
            with new.open("rb") as cached:
                valid = hashlib.file_digest(cached, "sha256").hexdigest() == expected
            if valid:
                self._on_ready(version)
                return version
        remove(new)                             # A stale or damaged pending file must not be applied.
        part = beside(self.program, ".part")
        failure = None
        for link in self._asset_links(asset):
            digest, received = hashlib.sha256(), 0
            remove(part)
            try:
                with open(part, "wb") as out, closing(download_chunks(http, link, headers)) as chunks:
                    for chunk in chunks:
                        received += len(chunk)
                        if received > size:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                if received != size or digest.hexdigest() != expected:
                    log.warning("the downloaded update from %s was damaged (%d of %d bytes)", link, received, size)
                    continue
                part.replace(new)
            except DownloadError as error:
                failure = error
                log.warning("%s", error)
                continue
            finally:
                remove(part)
            log.info("version %s downloaded; it starts next time", version)
            self._on_ready(version)
            return version
        if failure is not None:
            raise failure
        return ""

    @staticmethod
    def _asset_links(asset):
        link = str(asset.get("browser_download_url") or "")
        if https_url(link):
            yield link
