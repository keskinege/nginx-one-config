from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
NGINX = ROOT / "nginx"


def setting(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if not value:
        raise SystemExit(f"missing required environment variable: {name}")
    return value


def read_token() -> str:
    token = os.environ.get("N1CTL_TOKEN")
    if token:
        return token.strip()
    path = os.environ.get("N1CTL_TOKEN_FILE")
    if path:
        return Path(path).read_text().strip()
    raise SystemExit("set N1CTL_TOKEN or N1CTL_TOKEN_FILE")


def api_base() -> str:
    tenant = setting("N1CTL_TENANT")
    namespace = setting("N1CTL_NAMESPACE", "default")
    return f"https://{tenant}.console.ves.volterra.io/api/nginx/one/namespaces/{namespace}"


def file_entry(path: Path) -> dict:
    return {
        "name": path.name,
        "contents": base64.b64encode(path.read_bytes()).decode(),
    }


def build_config() -> dict:
    if not (NGINX / "nginx.conf").is_file():
        raise SystemExit("nginx/nginx.conf is missing")

    configs = []
    root_files = [path for path in sorted(NGINX.iterdir()) if path.is_file()]
    configs.append({"name": "/etc/nginx", "files": [file_entry(p) for p in root_files]})

    for directory in sorted(path for path in NGINX.rglob("*") if path.is_dir()):
        relative = directory.relative_to(NGINX).as_posix()
        files = [path for path in sorted(directory.iterdir()) if path.is_file()]
        configs.append(
            {
                "name": f"/etc/nginx/{relative}",
                "files": [file_entry(path) for path in files],
            }
        )
    return {"conf_path": "/etc/nginx/nginx.conf", "configs": configs, "aux": []}


def request(client: httpx.Client, method: str, path: str, body: dict | None = None) -> object:
    response = client.request(method, path, json=body)
    if response.status_code >= 400:
        try:
            data = response.json()
        except ValueError:
            data = {}
        detail = data.get("message") or response.text
        request_id = data.get("request_id", "")
        raise SystemExit(f"HTTP {response.status_code}: {detail} (request_id={request_id})")
    return response.json() if response.content else None


def print_report(report: object) -> int:
    findings = report if isinstance(report, list) else []
    errors = 0
    for finding in findings:
        severity = finding.get("severity", "info")
        if severity in {"warning", "error"}:
            print(f"{severity}: {finding.get('rule')}: {finding.get('info')}")
        if severity == "error":
            errors += 1
    if errors:
        print(f"{errors} error(s) in the configuration report", file=sys.stderr)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish nginx/ to a config sync group")
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()

    group_id = setting("N1CTL_CSG_ID")
    body = build_config()

    if args.dry_run:
        print(
            json.dumps(
                {
                    "method": "PUT",
                    "path": f"/config-sync-groups/{group_id}/config",
                    "body": body,
                },
                indent=2,
            )
        )
        return 0

    headers = {
        "Authorization": f"APIToken {read_token()}",
        "Accept": "application/json",
    }
    with httpx.Client(
        base_url=api_base(),
        headers=headers,
        timeout=args.timeout,
        follow_redirects=False,
    ) as client:
        report = request(client, "PUT", f"/config-sync-groups/{group_id}/config-report", body)
        if print_report(report):
            return 1
        if args.analyze_only:
            print("analyze ok")
            return 0

        publication = request(client, "PUT", f"/config-sync-groups/{group_id}/config", body)
        print(json.dumps(publication, indent=2) if publication else "published")
        if not args.wait:
            return 0

        for _ in range(30):
            page = request(client, "GET", f"/config-sync-groups/{group_id}/publications")
            items = page.get("items") if isinstance(page, dict) else page
            if items and items[0].get("status") in {
                "succeeded",
                "succeeded_with_warnings",
                "failed",
            }:
                print(json.dumps(items[0], indent=2))
                return 0 if items[0].get("status") != "failed" else 1
            time.sleep(2)
        print("publication did not finish", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
