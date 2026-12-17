"""Optional direct image APIs. List and preview are offline. Submit sends one approved job."""
import argparse
import ipaddress
import json
import os
import sys
import socket
import time
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image

import api_models as models
import session

TEMPLATE = Path(__file__).resolve().parents[1] / ".env.example"
DEFAULT_ENV = Path.home() / ".config" / "icon-wallpaper" / ".env"
MAX_BYTES = 64 * 1024 * 1024


class ApiError(Exception):
    """Only fixed messages, never response bodies, credentials or signed URLs."""


def ensure_config():
    """Create the shared file once, without replacing existing credentials."""
    if DEFAULT_ENV.is_file():
        return
    try:
        template = TEMPLATE.read_text(encoding="utf-8-sig")
        entries = {line.strip() for line in template.splitlines()
                   if line.strip() and not line.lstrip().startswith("#")}
        if entries != {entry[1] + "=" for entry in models.PROVIDERS.values()}:
            raise ApiError("Expected empty provider placeholders in .env.example.")
        DEFAULT_ENV.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            fd = os.open(DEFAULT_ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if DEFAULT_ENV.is_file():
                return
            raise
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(template)
        print(f"Created private configuration: {DEFAULT_ENV}", file=sys.stderr)
    except OSError:
        print(f"Could not initialize {DEFAULT_ENV}. Use environment variables or --env-file.",
              file=sys.stderr)


def credentials(path=None):
    names = {entry[1] for entry in models.PROVIDERS.values()}
    values = {}
    file = path or DEFAULT_ENV
    if path is None:
        ensure_config()
    if path and not file.is_file():
        raise ApiError("The specified environment file does not exist.")
    if file.is_file():
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            name, value = name.strip(), value.strip()
            if not sep or name not in names:
                continue
            if len(value) >= 2 and value[0] in ("'", '"') and value[0] == value[-1]:
                value = value[1:-1]
            values[name] = value
    return {name: os.environ.get(name, values.get(name, "")).strip() for name in names}


def inventory(keys, path=None):
    for api, (name, var, _, presets) in models.PROVIDERS.items():
        print(json.dumps(dict(api=api, provider=name, variable=var,
                              configured=bool(keys[var]), models=presets)))
    print("Configured means a key is present. Access and prices are unverified.")
    print(f"Private configuration: {(path or DEFAULT_ENV).absolute()}")
    print("Edit only that private file or use environment variables. Never post keys in chat.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def transfer(url, headers, body=None):
    """Make one HTTPS request. Never replay a POST or forward auth on redirects."""
    try:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(url, data=data, headers=headers)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        with build_opener(NoRedirect()).open(request, timeout=300) as response:
            payload = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        raise ApiError(f"HTTP {exc.code}. Check API access and existing jobs before retrying.") from None
    except Exception:
        raise ApiError("Network error. Check provider history before any new submission.") from None
    if len(payload) > MAX_BYTES:
        raise ApiError("Result exceeds the 64 MiB limit. Retrieve it through the provider.")
    return payload


def download(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.port not in (443, None) or "\\" in url):
        raise ApiError("Invalid media URL.")
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ApiError("Expected a public media URL.")
    return transfer(url, {})


def store_image(folder, state, job, data):
    with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
        if image.width * image.height > 64_000_000 or getattr(image, "is_animated", False):
            raise ApiError("Expected a single image of at most 64 megapixels.")
        image.load()
        size = "%dx%d" % image.size
        ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[image.format]
    name = f"original-{job['id']}.{ext}"
    with (folder / name).open("xb") as stream:
        stream.write(data)
    job.update(original=name, original_size=size, status="started")
    session.write(folder, state)
    print(f"Saved {name} ({size}). Inspect framing and record the clean export with session.py done.")


def fetch(folder, state, job, api, auth, wait):
    if api not in models.POLL or not job.get("job_id"):
        raise ApiError("No pollable ID. Reconcile this request with the provider. Do not resubmit.")
    path = models.POLL[api].format(id=models.identifier(job["job_id"]))
    deadline = time.monotonic() + wait
    while True:
        reply = json.loads(transfer(models.PROVIDERS[api][2] + path, auth))
        status, url = models.outcome(api, reply)
        if status == "failed":
            job["status"] = "failed"
            session.write(folder, state)
            raise ApiError("Provider reported a terminal failure. Verify charges.")
        if status == "ready":
            store_image(folder, state, job, download(url))
            return
        if time.monotonic() + 5 > deadline:
            print("Still pending. Use fetch with the same ID later. Do not submit again.")
            return
        time.sleep(5)


def execute(args):
    folder = args.folder
    state = session.read(folder / "session.json")
    job = next((j for j in state["jobs"] if j["id"] == args.id), None)
    if job is None or not args.id.isascii() or not args.id.isdigit():
        raise ApiError("Unknown job number.")
    route = state["brief"]["routes"][job["route"]]
    try:
        path, body = models.request(route, job["prompt"])
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    api = route["api"]
    provider, var, origin, _ = models.PROVIDERS[api]
    if args.action == "preview":
        print(json.dumps({"provider": provider, "path": path, "body": body,
                          "scope": session.token(state)}, indent=2))
        return
    if state.get("approved") != session.token(state):
        raise ApiError("Missing or stale approval. Review the current scope.")
    if job.get("original") or any(folder.glob(f"original-{args.id}.*")):
        raise ApiError("An original already exists. Review it before completing the job.")
    key = credentials(args.env_file)[var]
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ApiError(f"Set {var} in the environment or {args.env_file or DEFAULT_ENV} first.")
    auth = models.headers(api, key)
    if args.action == "fetch":
        if job["status"] not in ("started", "uncertain"):
            raise ApiError("Only fetch a previously submitted job.")
        fetch(folder, state, job, api, auth, args.wait)
        return
    if args.scope != session.token(state):
        raise ApiError("The supplied scope does not match this session.")
    try:
        session.update(state, folder, argparse.Namespace(action="start", id=args.id))
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    session.write(folder, state)
    try:
        reply = json.loads(transfer(origin + path, auth, body))
        if api in models.POLL:
            field = "request_id" if api == "higgsfield" else "id"
            job["job_id"] = models.identifier(reply[field])
            session.write(folder, state)
        else:
            store_image(folder, state, job, models.inline_image(api, reply))
            return
    except Exception:
        job["status"] = "uncertain"
        session.write(folder, state)
        raise
    print("Submission recorded. Use fetch to check this job without resubmitting.")


@contextmanager
def exclusive(folder):
    lock = folder / ".api.lock"
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise ApiError("Session locked. Check for an active process and outstanding jobs.") from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("list", "preview", "submit", "fetch"):
        cmd = commands.add_parser(name)
        if name != "list":
            cmd.add_argument("folder", type=Path)
            cmd.add_argument("id", help="Session output number such as 01")
        if name != "preview":
            cmd.add_argument("--env-file", type=Path)
        if name == "submit":
            cmd.add_argument("--scope", required=True, help="Reviewed and approved session code")
        if name == "fetch":
            cmd.add_argument("--wait", type=int, default=0, help="Polling window in seconds")
    args = parser.parse_args()
    try:
        if args.action == "list":
            inventory(credentials(args.env_file), args.env_file)
        elif args.action == "preview":
            execute(args)
        else:
            with exclusive(args.folder):
                execute(args)
    except ApiError as exc:
        parser.error(str(exc))
    except Exception:
        # Even a malformed provider response or transport error may contain a secret.
        parser.error("Check the session, model preset, files and provider history. Do not resubmit.")


if __name__ == "__main__":
    main()
