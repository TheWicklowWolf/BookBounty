import importlib
import os

import pytest


@pytest.fixture()
def handler(world, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key, value in {
        "selected_language": "English",
        "search_type": "fiction",
        "selected_path_type": "file",
        "minimum_match_ratio": "90",
        "preferred_extensions_fiction": ".epub,.mobi",
        "preferred_extensions_non_fiction": ".pdf,.epub",
        "readarr_address": "http://127.0.0.1:9",
        "readarr_api_key": "x",
        "sync_schedule": "",
    }.items():
        monkeypatch.setenv(key, value)
    module = importlib.import_module("src.BookBounty")
    data_handler = module.data_handler
    data_handler.download_folder = str(tmp_path / "downloads")
    data_handler.selected_path_type = "file"
    data_handler.search_type = "fiction"
    data_handler.libgen_stop_event.clear()
    data_handler.libgen_items = []
    data_handler.index = 0
    return data_handler


def item(**overrides):
    base = {
        "author": "Herman Melville",
        "book_name": "Moby Dick",
        "year": "1851",
        "series": "",
        "allowed_languages": ["english"],
        "status": "",
    }
    base.update(overrides)
    return base


def run(handler, req_item):
    handler.libgen_items = [req_item]
    handler.index = 0
    handler.find_link_and_download(req_item)
    return req_item["status"]


def test_downloads_into_file_layout(handler):
    req = item()
    assert run(handler, req) == "Download Complete"
    assert os.path.isfile(os.path.join(handler.download_folder, "Herman Melville - Moby Dick (1851).epub"))


def test_downloads_into_series_folder_layout(handler):
    handler.selected_path_type = "folder"
    req = item(series="Pequod #2")
    assert run(handler, req) == "Download Complete"
    expected = os.path.join(
        handler.download_folder,
        "Herman Melville",
        "Pequod",
        "2 - Moby Dick (1851)",
        "2 - Pequod - Herman Melville - Moby Dick (1851).epub",
    )
    assert os.path.isfile(expected)


def test_existing_file_is_not_downloaded_again(handler, world):
    assert run(handler, item()) == "Download Complete"
    before = world.hits.get("libgen_get", 0) + world.hits.get("aa_file", 0)
    assert run(handler, item()) == "File Already Exists"
    assert world.hits.get("libgen_get", 0) + world.hits.get("aa_file", 0) == before


def test_no_acceptable_match_reports_no_link_found(handler):
    assert run(handler, item(book_name="Completely Different Title", author="Nobody")) == "No Link Found"


def test_falls_back_to_libgen_when_annas_archive_has_no_match(handler, world, monkeypatch):
    monkeypatch.setenv("DOWNLOAD_SOURCES", "annas_archive,libgen")
    req = item(author="Eiichiro Oda", book_name="One Piece, Vol. 1", year="2003")
    assert run(handler, req) == "Download Complete"
    assert world.hits["libgen_get"] == 1


def test_stop_event_cancels_without_leaving_files(handler):
    handler.libgen_stop_event.set()
    req = item()
    run(handler, req)
    assert not os.path.exists(handler.download_folder) or not os.listdir(handler.download_folder)
