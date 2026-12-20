import hashlib
import logging
import os
import re
import time
import urllib.parse

import requests

API = "https://api.backblazeb2.com/b2api/v2"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_EXT = (".mp3", ".m4a", ".ogg", ".wav")


class B2Error(Exception):
    pass


class B2Client:
    def __init__(self):
        self.key_id = os.getenv("B2_KEY_ID", "")
        self.app_key = os.getenv("B2_APP_KEY", "")
        self.bucket_name = os.getenv("B2_BUCKET", "")
        self._auth = None
        self._auth_at = 0.0
        self.bucket_id = None

    @property
    def configured(self):
        return bool(self.key_id and self.app_key and self.bucket_name)

    @staticmethod
    def _check(resp):
        if resp.status_code >= 400:
            raise B2Error(f"B2 錯誤 {resp.status_code}: {resp.text[:200]}")

    def _authorize(self):
        if not self.configured:
            raise B2Error("尚未設定 B2_KEY_ID / B2_APP_KEY / B2_BUCKET")
        if self._auth and time.time() - self._auth_at < 12 * 3600:
            return self._auth
        resp = requests.get(f"{API}/b2_authorize_account", auth=(self.key_id, self.app_key), timeout=15)
        self._check(resp)
        auth = resp.json()
        allowed = auth.get("allowed") or {}
        if allowed.get("bucketName") and allowed["bucketName"] != self.bucket_name:
            raise B2Error("應用程式密鑰的 bucket 與 B2_BUCKET 不符")
        if not allowed.get("bucketId"):
            raise B2Error("請使用限定單一 bucket 的應用程式密鑰")
        self.bucket_id = allowed["bucketId"]
        self._auth = auth
        self._auth_at = time.time()
        return auth

    def _api(self, name, payload):
        auth = self._authorize()
        resp = requests.post(
            f"{auth['apiUrl']}/b2api/v2/{name}",
            json=payload,
            headers={"Authorization": auth["authorizationToken"]},
            timeout=30,
        )
        self._check(resp)
        return resp.json()

    @staticmethod
    def safe_name(filename):
        base = os.path.basename(filename or "audio")
        return re.sub(r"[^\w.\-]", "_", base)[:80] or "audio"

    @staticmethod
    def allowed_file(filename):
        return (filename or "").lower().endswith(ALLOWED_EXT)

    def upload(self, object_name, data, content_type="audio/mpeg"):
        self._authorize()
        target = self._api("b2_get_upload_url", {"bucketId": self.bucket_id})
        resp = requests.post(
            target["uploadUrl"],
            data=data,
            headers={
                "Authorization": target["authorizationToken"],
                "X-Bz-File-Name": urllib.parse.quote(object_name),
                "Content-Type": content_type,
                "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest(),
            },
            timeout=120,
        )
        self._check(resp)
        return resp.json()["fileId"]

    def signed_url(self, object_name, seconds=3600):
        auth = self._authorize()
        token = self._api(
            "b2_get_download_authorization",
            {"bucketId": self.bucket_id, "fileNamePrefix": object_name, "validDurationInSeconds": seconds},
        )["authorizationToken"]
        return f"{auth['downloadUrl']}/file/{self.bucket_name}/{urllib.parse.quote(object_name)}?Authorization={token}"

    def delete(self, object_name):
        listing = self._api(
            "b2_list_file_versions",
            {"bucketId": self.bucket_id, "startFileName": object_name, "prefix": object_name, "maxFileCount": 10},
        )
        for f in listing.get("files", []):
            if f.get("fileName") == object_name:
                self._api("b2_delete_file_version", {"fileName": object_name, "fileId": f["fileId"]})


B2 = B2Client()
