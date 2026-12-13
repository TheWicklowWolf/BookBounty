import importlib
import threading

import pytest
from flask import Flask, jsonify, request
from werkzeug.serving import make_server


class FakeChaptarr:
    def __init__(self, records, profiles):
        self.records = records
        self.profiles = profiles
        self.profile_hits = []
        self.wanted_params = []
        app = Flask("chaptarr")

        @app.route("/api/v1/wanted/missing")
        def missing():
            self.wanted_params.append(dict(request.args))
            page = int(request.args.get("page", 1))
            return jsonify({"records": self.records if page == 1 else []})

        @app.route("/api/v1/metadataprofile/<profile_id>")
        def profile(profile_id):
            self.profile_hits.append(profile_id)
            data = self.profiles.get(profile_id)
            if data is None:
                return jsonify({"message": "NotFound"}), 404
            return jsonify(data)

        self.server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()


def record(title, author_title, author):
    return {
        "title": title,
        "authorTitle": author_title,
        "seriesTitle": "",
        "releaseDate": "2024-02-11T00:00:00Z",
        "author": author,
    }


@pytest.fixture()
def handler(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("readarr_address", "http://127.0.0.1:9")
    monkeypatch.setenv("readarr_api_key", "x")
    monkeypatch.setenv("sync_schedule", "")
    module = importlib.import_module("src.BookBounty")
    data_handler = module.data_handler
    data_handler.selected_language = "English"
    data_handler.readarr_api_key = "key"
    return data_handler


def fetch(handler, fake):
    handler.readarr_address = fake.url
    handler.get_wanted_list_from_readarr()
    return handler.readarr_items


def test_chaptarr_author_with_null_legacy_profile_uses_ebook_profile(handler):
    fake = FakeChaptarr(
        [record("Blood Ties", "Nesbø, Jo Blood Ties", {"metadataProfileId": None, "ebookMetadataProfileId": 3, "audiobookMetadataProfileId": 4})],
        {"3": {"allowedLanguages": "eng"}},
    )
    try:
        items = fetch(handler, fake)
    finally:
        fake.close()
    assert items[0]["allowed_languages"] == ["english"]
    assert fake.profile_hits == ["3"]
    assert fake.wanted_params[0]["mediaType"] == "ebook"


def test_readarr_style_author_with_legacy_profile_and_regional_codes(handler):
    fake = FakeChaptarr(
        [record("Blood Ties", "Nesbø, Jo Blood Ties", {"metadataProfileId": 1})],
        {"1": {"allowedLanguages": "eng,en-US,en-GB"}},
    )
    try:
        items = fetch(handler, fake)
    finally:
        fake.close()
    assert items[0]["allowed_languages"] == ["english"]


def test_language_names_codes_and_special_values(handler):
    fake = FakeChaptarr(
        [record("Blood Ties", "Nesbø, Jo Blood Ties", {"ebookMetadataProfileId": 5})],
        {"5": {"allowedLanguages": "English,nor,null,unknown, de "}},
    )
    try:
        items = fetch(handler, fake)
    finally:
        fake.close()
    assert items[0]["allowed_languages"] == ["english", "norwegian", "german"]


def test_profile_is_fetched_once_per_id_across_books(handler):
    author = {"ebookMetadataProfileId": 3}
    fake = FakeChaptarr(
        [record("Blood Ties", "Nesbø, Jo Blood Ties", author), record("Knife", "Nesbø, Jo Knife", author)],
        {"3": {"allowedLanguages": "eng"}},
    )
    try:
        items = fetch(handler, fake)
    finally:
        fake.close()
    assert len(items) == 2
    assert fake.profile_hits == ["3"]


def test_missing_profile_or_empty_languages_fall_back_to_default_quietly(handler):
    fake = FakeChaptarr(
        [
            record("Blood Ties", "Nesbø, Jo Blood Ties", {"ebookMetadataProfileId": 9}),
            record("Knife", "Child, Lee Knife", {"metadataProfileId": None}),
            record("Gone", "Child, Lee Gone", {"ebookMetadataProfileId": 6}),
        ],
        {"6": {"allowedLanguages": ""}},
    )
    try:
        items = fetch(handler, fake)
    finally:
        fake.close()
    assert [i["allowed_languages"] for i in items] == [["english"]] * 3
    assert "None" not in fake.profile_hits
