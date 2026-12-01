"""Build the site and upload it to the Amplify app (manual zip deployment).

Usage: AWS_PROFILE=... python3 scripts/deploy_web.py
Reads the app id and the API and sign-in values from Terraform outputs.
"""

import io
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import boto3

WEB = Path(__file__).resolve().parent.parent
INFRA = WEB.parent / "infra"
REGION = "us-east-1"
BRANCH = "main"


def terraform_outputs() -> dict:
    raw = subprocess.run(
        ["terraform", "output", "-json"], cwd=INFRA, check=True, capture_output=True, text=True
    ).stdout
    return {k: v["value"] for k, v in json.loads(raw).items()}


def build(outputs: dict) -> None:
    env = {
        **os.environ,
        "NEXT_PUBLIC_API_URL": outputs["api_url"],
        "NEXT_PUBLIC_COGNITO_DOMAIN": "ramirez-leyva-album.auth.mx-central-1.amazoncognito.com",
        "NEXT_PUBLIC_COGNITO_CLIENT_ID": outputs["cognito_web_client_id"],
    }
    subprocess.run(["npm", "run", "build"], cwd=WEB, env=env, check=True)


def zip_site() -> bytes:
    out = WEB / "out"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in out.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(out).as_posix())
    return buf.getvalue()


def deploy(app_id: str, payload: bytes) -> str:
    amplify = boto3.Session(profile_name=os.environ.get("AWS_PROFILE"), region_name=REGION).client("amplify")
    job = amplify.create_deployment(appId=app_id, branchName=BRANCH)
    req = urllib.request.Request(job["zipUploadUrl"], data=payload, method="PUT")
    urllib.request.urlopen(req).read()
    started = amplify.start_deployment(appId=app_id, branchName=BRANCH, jobId=job["jobId"])
    return started["jobSummary"]["status"]


if __name__ == "__main__":
    outputs = terraform_outputs()
    build(outputs)
    status = deploy(outputs["amplify_app_id"], zip_site())
    print(f"deployment status: {status}")
    print(f"site: {outputs['web_url']}")
    sys.exit(0 if status in ("PENDING", "PROVISIONING", "RUNNING", "SUCCEED") else 1)
