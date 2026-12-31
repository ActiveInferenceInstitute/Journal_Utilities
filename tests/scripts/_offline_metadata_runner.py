"""Run the actual sync CLI against an in-memory Data API in a disposable directory."""

import json
import os
import runpy
from pathlib import Path

from journal_utilities.ingest.enumerate import DEFAULT_CHANNEL_ID
from journal_utilities.youtube.client import YouTubeClient


class Service:
    """Model the chained resource, request, execute calls used by the real client."""

    def __init__(self):
        self.video = None
        self.body = None

    def channels(self):
        return self

    def videos(self):
        return self

    def list(self, **params):
        self.video = params.get("id")
        self.step = "channel" if params.get("mine") else "verify" if self.body else "read"
        return self

    def update(self, *, part, body):
        self.step = "update"
        self.body = body
        return self

    def execute(self):
        with Path("calls").open("a", encoding="utf-8") as log:
            print(self.step, file=log)
        if self.step == os.environ["FAIL_AT"] and self.video != "second":
            from google.auth.exceptions import RefreshError
            from googleapiclient.errors import HttpError
            from httplib2 import Response

            reason = os.environ["REASON"]
            if reason == "refresh":
                raise RefreshError("invalid_grant: private-provider-detail")
            if reason == "grant":
                from oauthlib.oauth2 import InvalidGrantError

                raise InvalidGrantError(description="private-provider-detail")
            status = {"authError": 401, "rateLimitExceeded": 429, "backendError": 500}.get(
                reason, 403
            )
            payload = {
                "error": {
                    "code": status,
                    "message": "private-provider-detail",
                    "errors": [{"domain": "youtube", "reason": reason}],
                }
            }
            raise HttpError(
                Response({"status": str(status)}),
                json.dumps(payload).encode(),
                uri="https://example.invalid/?key=private-provider-key",
            )
        if self.step == "channel":
            return {"items": [{"id": DEFAULT_CHANNEL_ID}]}
        if self.step == "update":
            return self.body
        snippet = self.body["snippet"] if self.body else {"title": "Talk", "categoryId": "27"}
        return {
            "items": [{"id": self.video, "snippet": {**snippet, "channelId": DEFAULT_CHANNEL_ID}}]
        }


if __name__ == "__main__":
    YouTubeClient._build_service = lambda self: Service()
    runpy.run_path("scripts/sync_youtube_metadata.py", run_name="__main__")
