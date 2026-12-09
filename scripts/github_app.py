"""Repository-scoped PR publication as a GitHub App; never change gh's login."""
import argparse
import base64
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPOSITORY = "ranasid17/drift-quant"
REPOSITORY_ID = 1473827916
PERMISSIONS = {"contents": "read", "issues": "write", "pull_requests": "write", "metadata": "read"}
ROOT = Path.home() / ".config/drift/github-app"
ALLOWED = {"pr": {"create", "edit", "ready", "view", "checks", "diff", "list"},
           "issue": {"create", "edit", "view", "list"}}


class AppError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise AppError("App files must be owner-only regular files; use chmod 600.")
    if info.st_size > 65536:
        raise AppError("App file exceeds the allowed size.")


def jwt(issuer, key, now=None):
    private_file(key)
    now = int(time.time() if now is None else now)
    def encode(value):
        return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).rstrip(b"=")
    message = encode({"alg": "RS256", "typ": "JWT"}) + b"." + encode({"iat": now - 60, "exp": now + 540, "iss": str(issuer)})
    result = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)],
                            input=message, capture_output=True, check=False, timeout=10)
    if result.returncode:
        raise AppError("Unable to sign the app credential; verify the RSA private key.")
    return (message + b"." + base64.urlsafe_b64encode(result.stdout).rstrip(b"=")).decode()


def api(method, path, credential, body=None):
    # No configurable host, redirects, response bodies in errors, or credential logs.
    if not path.startswith("/") or path.startswith("//"):
        raise AppError("Invalid GitHub API path.")
    request = urllib.request.Request("https://api.github.com" + path,
        data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={"Authorization": "Bearer " + credential, "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2026-03-10", "Content-Type": "application/json",
                 "User-Agent": "drift-github-app"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            content = response.read(2_000_001)
            if len(content) > 2_000_000:
                raise AppError("GitHub response exceeds the allowed size.")
            return json.loads(content) if content else {}
    except urllib.error.HTTPError as error:
        raise AppError(f"GitHub API request failed (HTTP {error.code}); check app permissions and installation.") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        raise AppError("GitHub request failed; no credentials or response body were logged.") from None


def check_permissions(permissions):
    if any(key not in PERMISSIONS or value != PERMISSIONS[key] for key, value in permissions.items()):
        raise AppError("App permissions exceed the approved PR-only setup.")
    if any(permissions.get(key) != value for key, value in PERMISSIONS.items() if key != "metadata"):
        raise AppError("App lacks the required repository permissions.")


def installation(issuer, key):
    credential = jwt(issuer, key)
    app = api("GET", "/app", credential)
    if app.get("owner", {}).get("login") != "ranasid17":
        raise AppError("The app must be owned by ranasid17.")
    check_permissions(app.get("permissions", {}))
    installed = api("GET", f"/repos/{REPOSITORY}/installation", credential)
    if installed.get("account", {}).get("login") != "ranasid17" or installed.get("repository_selection") != "selected":
        raise AppError("Install the app on selected repositories under ranasid17, selecting Drift only.")
    check_permissions(installed.get("permissions", {}))
    return credential, app, installed


def mint(credential, installation_id):
    response = api("POST", f"/app/installations/{int(installation_id)}/access_tokens", credential,
                   {"repository_ids": [REPOSITORY_ID], "permissions": PERMISSIONS})
    token = response.get("token")
    if not isinstance(token, str) or not token:
        raise AppError("GitHub did not return an installation token.")
    try:
        check_permissions(response.get("permissions", {}))
        repos = api("GET", "/installation/repositories", token)
        if repos.get("total_count") != 1 or [r.get("id") for r in repos.get("repositories", [])] != [REPOSITORY_ID]:
            raise AppError("Installation token is not limited to Drift.")
    except Exception:
        api("DELETE", "/installation/token", token)
        raise
    return token


def save_config(issuer, source):
    source = source.expanduser().absolute()
    credential, app, installed = installation(issuer, source)
    token = mint(credential, installed["id"])
    api("DELETE", "/installation/token", token)
    if ROOT.is_symlink():
        raise AppError("App configuration directory must not be a symlink.")
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    if ROOT.stat().st_uid != os.getuid():
        raise AppError("App configuration directory must be owned by the current user.")
    ROOT.chmod(0o700)
    if (ROOT / "config.json").exists() or (ROOT / "private-key.pem").exists():
        raise AppError("App configuration already exists; refusing to overwrite credentials.")
    private_file(source)
    key = ROOT / "private-key.pem"
    with key.open("xb") as output:
        key.chmod(0o600)
        output.write(source.read_bytes())
    config = {"issuer": str(issuer), "installation_id": installed["id"], "slug": app["slug"], "repository": REPOSITORY}
    try:
        with (ROOT / "config.json").open("x") as output:
            (ROOT / "config.json").chmod(0o600)
            json.dump(config, output)
    except Exception:
        key.unlink()
        raise
    print(f"Configured {app['slug']}[bot] for {REPOSITORY}. Tokens remain in memory only.")


def load_config():
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.getuid() or ROOT.stat().st_mode & 0o077:
        raise AppError("App directory must be owner-only and must not be a symlink.")
    private_file(ROOT / "config.json")
    config = json.loads((ROOT / "config.json").read_text())
    if config.get("repository") != REPOSITORY:
        raise AppError("App configuration repository does not match Drift.")
    return config


def run_gh(arguments, token):
    if len(arguments) < 2 or arguments[1] not in ALLOWED.get(arguments[0], set()):
        raise AppError("Only PR/issue publication and inspection commands are permitted. Approvals, merges, auth, API and admin commands are excluded.")
    if any(arg in {"--repo", "-R", "--hostname", "--web"} or arg.startswith(("--repo=", "--hostname=", "--web=", "-R")) for arg in arguments):
        raise AppError("Repository/host overrides and browser delegation are excluded.")
    environment = dict(os.environ)
    for name in ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_DEBUG", "GH_TRACE", "GH_HTTP_UNIX_SOCKET"):
        environment.pop(name, None)
    environment.update(GH_TOKEN=token, GH_HOST="github.com", GH_PROMPT_DISABLED="1")
    return subprocess.run(["gh", *arguments, "--repo", REPOSITORY], env=environment, check=False).returncode


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    configure = commands.add_parser("configure")
    configure.add_argument("--app-id", required=True)
    configure.add_argument("--private-key", required=True, type=Path)
    commands.add_parser("status")
    gh = commands.add_parser("gh")
    gh.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.command == "configure":
            save_config(args.app_id, args.private_key)
            return 0
        config = load_config()
        credential, app, installed = installation(config["issuer"], ROOT / "private-key.pem")
        if installed["id"] != config["installation_id"] or app["slug"] != config["slug"]:
            raise AppError("App identity or installation changed; refusing to continue.")
        token = mint(credential, installed["id"])
        try:
            if args.command == "status":
                print(json.dumps({"author": app["slug"] + "[bot]", "repository": REPOSITORY, "authenticated": True}))
                return 0
            return run_gh(args.arguments, token)
        finally:
            api("DELETE", "/installation/token", token)
    except (AppError, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        # Do not interpolate exception text: it can contain paths or provider data.
        print("GitHub App operation failed. Verify setup, owner-only key files, scoped permissions and allowed commands; no credentials were logged.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
