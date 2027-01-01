import concurrent.futures
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import iso639
import requests
from flask import Flask, render_template
from flask_socketio import SocketIO

try:
    from .engine import Wanted
    from .engine import download as engine_download
    from .engine import find as engine_find
except ImportError:
    from engine import Wanted
    from engine import download as engine_download
    from engine import find as engine_find


class DataHandler:
    def __init__(self):
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        self.general_logger = logging.getLogger()

        app_name_text = os.path.basename(__file__).replace(".py", "")
        release_version = os.environ.get("RELEASE_VERSION", "unknown")
        self.general_logger.info(f"{'*' * 50}\n")
        self.general_logger.info(f"{app_name_text} Version: {release_version}\n")
        self.general_logger.info(f"{'*' * 50}")

        self.readarr_items = []
        self.readarr_futures = []
        self.readarr_status = "idle"
        self.readarr_stop_event = threading.Event()

        self.libgen_items = []
        self.libgen_futures = []
        self.libgen_status = "idle"
        self.libgen_stop_event = threading.Event()

        self.libgen_in_progress_flag = False
        self.index = 0
        self.percent_completion = 0

        self.clients_connected_counter = 0
        self.config_folder = "config"
        self.download_folder = "downloads"

        if not os.path.exists(self.config_folder):
            os.makedirs(self.config_folder)
        if not os.path.exists(self.download_folder):
            os.makedirs(self.download_folder)
        self.load_environ_or_config_settings()

    def load_environ_or_config_settings(self):
        # Defaults
        default_settings = {
            "readarr_address": "http://192.168.1.2:8787",
            "readarr_api_key": "",
            "request_timeout": 120.0,
            "thread_limit": 1,
            "sleep_interval": 0,
            "search_type": "fiction",
            "library_scan_on_completion": True,
            "sync_schedule": [],
            "minimum_match_ratio": 90,
            "selected_language": "English",
            "selected_path_type": "file",
            "preferred_extensions_fiction": [".epub", ".mobi", ".azw3", ".djvu"],
            "preferred_extensions_non_fiction": [".pdf", ".epub", ".mobi", ".azw3", ".djvu"],
            "search_last_name_only": False,
            "search_shortened_title": False,
        }

        # Load settings from environmental variables (which take precedence) over the configuration file.
        self.readarr_address = os.environ.get("readarr_address", "")
        self.readarr_api_key = os.environ.get("readarr_api_key", "")
        sync_schedule = os.environ.get("sync_schedule", "")
        self.sync_schedule = self.parse_sync_schedule(sync_schedule) if sync_schedule != "" else ""
        sleep_interval = os.environ.get("sleep_interval", "")
        self.sleep_interval = float(sleep_interval) if sleep_interval else ""
        minimum_match_ratio = os.environ.get("minimum_match_ratio", "")
        self.minimum_match_ratio = float(minimum_match_ratio) if minimum_match_ratio else ""
        self.selected_path_type = os.environ.get("selected_path_type", "")
        self.search_type = os.environ.get("search_type", "")
        library_scan_on_completion = os.environ.get("library_scan_on_completion", "")
        self.library_scan_on_completion = library_scan_on_completion.lower() == "true" if library_scan_on_completion != "" else ""
        search_last_name_only = os.environ.get("search_last_name_only", "")
        self.search_last_name_only = search_last_name_only.lower() == "true" if search_last_name_only != "" else ""
        search_shortened_title = os.environ.get("search_shortened_title", "")
        self.search_shortened_title = search_shortened_title.lower() == "true" if search_shortened_title != "" else ""
        request_timeout = os.environ.get("request_timeout", "")
        self.request_timeout = float(request_timeout) if request_timeout else ""
        thread_limit = os.environ.get("thread_limit", "")
        self.thread_limit = int(thread_limit) if thread_limit else ""
        self.selected_language = os.environ.get("selected_language", "")
        preferred_extensions_fiction = os.environ.get("preferred_extensions_fiction", "")
        self.preferred_extensions_fiction = preferred_extensions_fiction.split(",") if preferred_extensions_fiction else ""
        preferred_extensions_non_fiction = os.environ.get("preferred_extensions_non_fiction", "")
        self.preferred_extensions_non_fiction = preferred_extensions_non_fiction.split(",") if preferred_extensions_non_fiction else ""

        # Load variables from the configuration file if not set by environmental variables.
        try:
            self.settings_config_file = os.path.join(self.config_folder, "settings_config.json")
            if os.path.exists(self.settings_config_file):
                self.general_logger.warning(f"Loading Settings via config file")
                with open(self.settings_config_file, "r") as json_file:
                    ret = json.load(json_file)
                    for key in ret:
                        if hasattr(self, key) and getattr(self, key) == "":
                            setattr(self, key, ret[key])

        except Exception as e:
            self.general_logger.error(f"Error Loading Config: {str(e)}")

        # Load defaults if not set by an environmental variable or configuration file.
        for key, value in default_settings.items():
            if getattr(self, key) == "":
                setattr(self, key, value)

        # Save config.
        self.save_config_to_file()

        # Start Scheduler
        thread = threading.Thread(target=self.schedule_checker, name="Schedule_Thread")
        thread.daemon = True
        thread.start()

    def save_config_to_file(self):
        try:
            with open(self.settings_config_file, "w") as json_file:
                json.dump(
                    {
                        "readarr_address": self.readarr_address,
                        "readarr_api_key": self.readarr_api_key,
                        "sleep_interval": self.sleep_interval,
                        "sync_schedule": self.sync_schedule,
                        "minimum_match_ratio": self.minimum_match_ratio,
                        "selected_path_type": self.selected_path_type,
                        "search_type": self.search_type,
                        "library_scan_on_completion": self.library_scan_on_completion,
                        "request_timeout": self.request_timeout,
                        "thread_limit": self.thread_limit,
                        "selected_language": self.selected_language,
                        "preferred_extensions_fiction": self.preferred_extensions_fiction,
                        "preferred_extensions_non_fiction": self.preferred_extensions_non_fiction,
                        "search_last_name_only": self.search_last_name_only,
                        "search_shortened_title": self.search_shortened_title,
                    },
                    json_file,
                    indent=4,
                )

        except Exception as e:
            self.general_logger.error(f"Error Saving Config: {str(e)}")

    def connect(self):
        socketio.emit("readarr_update", {"status": self.readarr_status, "data": self.readarr_items})
        socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})
        self.clients_connected_counter += 1

    def disconnect(self):
        self.clients_connected_counter = max(0, self.clients_connected_counter - 1)

    def schedule_checker(self):
        try:
            while True:
                current_hour = time.localtime().tm_hour
                within_time_window = any(t == current_hour for t in self.sync_schedule)

                if within_time_window:
                    self.general_logger.warning(f"Time to Start - as in a time window: {self.sync_schedule}")
                    self.get_wanted_list_from_readarr()
                    if self.readarr_items:
                        x = list(range(len(self.readarr_items)))
                        self.add_items_to_download(x)
                    else:
                        self.general_logger.warning("No Missing Items")

                    self.general_logger.warning("Big sleep for 1 Hour")
                    time.sleep(3600)
                    self.general_logger.warning(f"Checking every 10 minutes as not in a sync time window: {self.sync_schedule}")
                else:
                    time.sleep(600)

        except Exception as e:
            self.general_logger.error(f"Error in Scheduler: {str(e)}")
            self.general_logger.error(f"Scheduler Stopped")

    @staticmethod
    def language_name(value):
        text = str(value).strip()
        if not text or text.lower() in ("null", "unknown"):
            return ""
        for attempt in (text, text.title(), text.split("-")[0]):
            try:
                return iso639.Lang(attempt).name.lower()
            except Exception:
                continue
        return ""

    def fetch_profile_languages(self, profile_id):
        endpoint = f"{self.readarr_address}/api/v1/metadataprofile/{profile_id}"
        params = {"apikey": self.readarr_api_key}
        response = requests.get(endpoint, params=params, timeout=self.request_timeout)
        if response.status_code != 200:
            self.general_logger.error(f"Readarr MetadataProfile API Error Code: {response.status_code} (profile {profile_id})")
            return []
        names = []
        for value in str(response.json().get("allowedLanguages") or "").split(","):
            name = self.language_name(value)
            if name and name not in names:
                names.append(name)
        return names

    def get_author_languages(self, author, cache):
        author = author or {}
        profile_id = next((author.get(key) for key in ("ebookMetadataProfileId", "metadataProfileId", "audiobookMetadataProfileId") if author.get(key)), None)
        if profile_id is None:
            return []
        if profile_id not in cache:
            cache[profile_id] = self.fetch_profile_languages(profile_id)
        return cache[profile_id]

    def get_wanted_list_from_readarr(self):
        try:
            self.general_logger.warning(f"Accessing Readarr API")
            self.readarr_status = "busy"
            self.readarr_stop_event.clear()
            self.readarr_items = []
            page = 1
            profile_languages = {}
            while True:
                if self.readarr_stop_event.is_set():
                    return
                endpoint = f"{self.readarr_address}/api/v1/wanted/missing"
                params = {"apikey": self.readarr_api_key, "page": page, "includeAuthor": True, "mediaType": "ebook"}
                response = requests.get(endpoint, params=params, timeout=self.request_timeout)
                if response.status_code == 200:
                    wanted_missing_items = response.json()
                    if not wanted_missing_items["records"]:
                        break
                    for item in wanted_missing_items["records"]:
                        if self.readarr_stop_event.is_set():
                            break

                        title = item["title"]
                        author_and_title = item["authorTitle"]
                        series = item["seriesTitle"]
                        author_reversed = author_and_title.replace(title, "")
                        author_with_sep = author_reversed.split(", ")
                        author = "".join(reversed(author_with_sep)).title()
                        year = item["releaseDate"][:4]

                        allowed_languages = self.get_author_languages(item.get("author"), profile_languages)
                        if not allowed_languages:
                            self.general_logger.warning(f"No language found in metadata profile for author: {author}. Using default.")
                            allowed_languages = [l.lower().strip() for l in self.selected_language.split(",")]

                        new_item = {"author": author, "book_name": title, "series": series, "checked": True, "status": "", "year": year, "allowed_languages": allowed_languages}
                        self.readarr_items.append(new_item)
                    page += 1
                else:
                    self.general_logger.error(f"Readarr Wanted API Error Code: {response.status_code}")
                    self.general_logger.error(f"Readarr Wanted API Error Text: {response.text}")
                    socketio.emit("new_toast_msg", {"title": f"Readarr API Error: {response.status_code}", "message": response.text})
                    break

            self.readarr_items.sort(key=lambda x: (x["author"], x["book_name"]))
            self.readarr_status = "stopped" if self.readarr_stop_event.is_set() else "complete"

        except Exception as e:
            self.general_logger.error(f"Error Getting Missing Books: {str(e)}")
            self.readarr_status = "error"
            socketio.emit("new_toast_msg", {"title": "Error Getting Missing Books", "message": str(e)})

        finally:
            socketio.emit("readarr_update", {"status": self.readarr_status, "data": self.readarr_items})

    def trigger_readarr_scan(self):
        try:
            endpoint = "/api/v1/rootfolder"
            headers = {"X-Api-Key": self.readarr_api_key}
            root_folder_list = []
            response = requests.get(f"{self.readarr_address}{endpoint}", headers=headers)
            endpoint = "/api/v1/command"
            if response.status_code == 200:
                root_folders = response.json()
                for folder in root_folders:
                    root_folder_list.append(folder["path"])
            else:
                self.general_logger.warning(f"No Readarr root folders found")

            if root_folder_list:
                data = {"name": "RescanFolders", "folders": root_folder_list}
                headers = {"X-Api-Key": self.readarr_api_key, "Content-Type": "application/json"}
                response = requests.post(f"{self.readarr_address}{endpoint}", json=data, headers=headers)
                if response.status_code != 201:
                    self.general_logger.warning(f"Failed to start readarr library scan")

        except Exception as e:
            self.general_logger.error(f"Readarr library scan failed: {str(e)}")

        else:
            self.general_logger.warning(f"Readarr library scan started")

    def add_items_to_download(self, data):
        try:
            self.libgen_stop_event.clear()
            if self.libgen_status == "complete" or self.libgen_status == "stopped":
                self.libgen_items = []
                self.percent_completion = 0
            for i in range(len(self.readarr_items)):
                if i in data:
                    self.readarr_items[i]["status"] = "Queued"
                    self.readarr_items[i]["checked"] = True
                    self.libgen_items.append(self.readarr_items[i])
                else:
                    self.readarr_items[i]["checked"] = False

            if self.libgen_in_progress_flag == False:
                self.index = 0
                self.libgen_in_progress_flag = True
                thread = threading.Thread(target=self.master_queue, name="Queue_Thread")
                thread.daemon = True
                thread.start()

        except Exception as e:
            self.general_logger.error(f"Error Adding Items to Download: {str(e)}")
            socketio.emit("new_toast_msg", {"title": "Error adding new items", "message": str(e)})

        finally:
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})
            socketio.emit("new_toast_msg", {"title": "Download Queue Updated", "message": "New Items added to Queue"})

    def master_queue(self):
        try:
            while not self.libgen_stop_event.is_set() and self.index < len(self.libgen_items):
                self.libgen_status = "running"
                with concurrent.futures.ThreadPoolExecutor(max_workers=self.thread_limit) as executor:
                    self.libgen_futures = []
                    start_position = self.index
                    for req_item in self.libgen_items[start_position:]:
                        if self.libgen_stop_event.is_set():
                            break
                        self.libgen_futures.append(executor.submit(self.find_link_and_download, req_item))
                    concurrent.futures.wait(self.libgen_futures)

            if self.libgen_stop_event.is_set():
                self.libgen_status = "stopped"
                self.general_logger.warning("Downloading Stopped")
                self.libgen_in_progress_flag = False
            else:
                self.libgen_status = "complete"
                self.general_logger.warning("Downloading Finished")
                self.libgen_in_progress_flag = False
                if self.library_scan_on_completion:
                    self.trigger_readarr_scan()

        except Exception as e:
            self.general_logger.error(f"Error in Master Queue: {str(e)}")
            self.libgen_status = "failed"
            socketio.emit("new_toast_msg", {"title": "Error in Master Queue", "message": str(e)})

        finally:
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})
            socketio.emit("new_toast_msg", {"title": "End of Session", "message": f"Downloading {self.libgen_status.capitalize()}"})

    def find_link_and_download(self, req_item):
        found = False
        ret = "No Link Found"
        try:
            req_item["status"] = "Searching..."
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})
            for candidate in self._link_finder(req_item):
                if self.libgen_stop_event.is_set():
                    return
                if not found:
                    found = True
                    req_item["status"] = "Link Found"
                    socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})
                ret = self.download_from_source(req_item, candidate)
                if ret == "Success":
                    req_item["status"] = "Download Complete"
                    break
                elif ret == "Already Exists":
                    req_item["status"] = "File Already Exists"
                    break
            else:
                if self.libgen_stop_event.is_set():
                    return
                req_item["status"] = ret if found else "No Link Found"

        except Exception as e:
            self.general_logger.error(f"Error Downloading: {str(e)}")
            req_item["status"] = "Download Error"

        finally:
            self.index += 1
            self.percent_completion = 100 * (self.index / len(self.libgen_items)) if self.libgen_items else 0
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})

    def _link_finder(self, req_item):
        author = req_item["author"]
        book_name = req_item["book_name"]
        self.general_logger.warning(f'Searching for Book: {author} - {book_name} - Allowed Languages: {",".join(req_item["allowed_languages"])}')

        non_fiction = self.search_type.lower() == "non-fiction"
        wanted = Wanted(
            title=book_name,
            author=author,
            languages=list(req_item["allowed_languages"]) if self.selected_language.lower() != "all" else ["all"],
            extensions=self.preferred_extensions_non_fiction if non_fiction else self.preferred_extensions_fiction,
            min_ratio=self.minimum_match_ratio,
            average_mode=non_fiction,
            query_title=book_name.split(":")[0] if self.search_shortened_title else book_name,
            query_author=author.split(" ")[-1] if self.search_last_name_only else author,
        )
        yield from engine_find(wanted, self.libgen_stop_event)

    @staticmethod
    def clean_segment(value, fallback="Unknown"):
        """Turn any value into ONE safe path segment: no separators, control characters or dot-only names ('.', '..')."""
        text = re.sub(r"[\x00-\x1f]", "", str(value if value is not None else ""))
        text = re.sub(r"\s{2,}", " ", re.sub(r'[\\/*?:"<>|]', " - ", text.replace("/", "+"))).strip()
        if not text.strip("."):
            return fallback
        return text

    def ensure_within_download_folder(self, file_path):
        """Raise if file_path resolves to anywhere outside the download folder."""
        base = os.path.abspath(self.download_folder)
        target = os.path.abspath(file_path)
        try:
            inside = os.path.commonpath([base, target]) == base and target != base
        except ValueError:  # e.g. different drives on Windows
            inside = False
        if not inside:
            raise ValueError(f"Refusing to write outside the download folder: {file_path}")
        return file_path

    def build_file_path(self, req_item, file_type):
        cleaned_author_name = self.clean_segment(req_item["author"], "Unknown")
        cleaned_book_name = self.clean_segment(req_item["book_name"], "Unknown")
        cleaned_year = self.clean_segment(req_item["year"], "")

        if self.selected_path_type == "file":
            file_path = os.path.join(self.download_folder, f"{cleaned_author_name} - {cleaned_book_name} ({cleaned_year}){file_type}")
            return self.ensure_within_download_folder(file_path)

        path_elements = [self.download_folder, cleaned_author_name]

        if req_item["series"]:
            raw_series_string = req_item["series"].split(";")[0] if ";" in req_item["series"] else req_item["series"]

            if " #" in raw_series_string:
                series_name, series_number = raw_series_string.split(" #", maxsplit=1)
                cleaned_series_name = self.clean_segment(series_name, "Unknown Series")
                cleaned_series_number = self.clean_segment(series_number, "")
                path_elements.append(cleaned_series_name)
                path_elements.append(f"{cleaned_series_number} - {cleaned_book_name} ({cleaned_year})")
                path_elements.append(f"{cleaned_series_number} - {cleaned_series_name} - {cleaned_author_name} - {cleaned_book_name} ({cleaned_year}){file_type}")

            else:
                cleaned_series_name = self.clean_segment(raw_series_string, "Unknown Series")
                path_elements.append(cleaned_series_name)
                path_elements.append(f"{cleaned_book_name} ({cleaned_year})")
                path_elements.append(f"{cleaned_series_name} - {cleaned_author_name} - {cleaned_book_name} ({cleaned_year}){file_type}")

        else:
            path_elements.append(f"{cleaned_book_name} ({cleaned_year})")
            path_elements.append(f"{cleaned_author_name} - {cleaned_book_name} ({cleaned_year}){file_type}")

        return self.ensure_within_download_folder(os.path.join(*path_elements))

    def download_from_source(self, req_item, candidate):
        non_fiction = self.search_type.lower() == "non-fiction"
        valid_extensions = self.preferred_extensions_non_fiction if non_fiction else self.preferred_extensions_fiction
        file_type = candidate.ext
        if not file_type or file_type not in [("." + e.strip().lstrip(".")).lower() for e in valid_extensions]:
            return "Wrong File Type"

        file_path = self.build_file_path(req_item, file_type)
        if os.path.exists(file_path):
            self.general_logger.info("File already exists: " + file_path)
            req_item["status"] = "File Already Exists"
            return "Already Exists"
        os.makedirs(os.path.dirname(file_path), exist_ok=True)

        if self.libgen_stop_event.is_set():
            raise Exception("Cancelled")

        req_item["status"] = "Checking Link"
        socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})

        progress_state = {"next": 0}

        def on_progress(percent):
            if percent >= progress_state["next"]:
                self.general_logger.info(f"Downloading: {os.path.basename(file_path)} - Progress: {percent:.0f}%")
                progress_state["next"] = (int(percent) // 10 + 1) * 10

        def on_status(state, message):
            if message:
                self.general_logger.info(f"{candidate.label}: {message}")
            new_status = "Downloading" if state == "downloading" else "Checking Link" if state == "resolving" else None
            if new_status and req_item["status"] != new_status:
                req_item["status"] = new_status
                socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})

        staging_folder = tempfile.mkdtemp(prefix="bookbounty-")
        staged_path = Path(staging_folder) / f"book{file_type}"
        try:
            downloaded = engine_download(candidate, staged_path, on_progress, self.libgen_stop_event, on_status)
            if self.libgen_stop_event.is_set():
                raise Exception("Cancelled")
            if not downloaded:
                return "Download Failed"
            self.general_logger.info(f"Moving {staged_path} to final location: {file_path}")
            shutil.move(str(staged_path), file_path)
        finally:
            shutil.rmtree(staging_folder, ignore_errors=True)

        if os.path.exists(file_path):
            self.general_logger.info(f"Downloaded: {candidate.label} to {file_path}")
            return "Success"
        return "Failed"

    def reset_readarr(self):
        self.readarr_stop_event.set()
        for future in self.readarr_futures:
            if not future.done():
                future.cancel()
        self.readarr_items = []

    def stop_libgen(self):
        try:
            self.libgen_stop_event.set()
            for future in self.libgen_futures:
                if not future.done():
                    future.cancel()
            for x in self.libgen_items[self.index :]:
                x["status"] = "Download Stopped"

        except Exception as e:
            self.general_logger.error(f"Error Stopping libgen: {str(e)}")

        finally:
            self.libgen_status = "stopped"
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})

    def reset_libgen(self):
        try:
            self.libgen_stop_event.set()
            for future in self.libgen_futures:
                if not future.done():
                    future.cancel()
            self.libgen_items = []
            self.percent_completion = 0

        except Exception as e:
            self.general_logger.error(f"Error Resetting libgen: {str(e)}")

        else:
            self.general_logger.warning("Reset Complete")

        finally:
            socketio.emit("libgen_update", {"status": self.libgen_status, "data": self.libgen_items, "percent_completion": self.percent_completion})

    def update_settings(self, data):
        try:
            self.readarr_address = data["readarr_address"]
            self.readarr_api_key = data["readarr_api_key"]
            self.search_type = data["search_type"]
            self.sleep_interval = float(data["sleep_interval"])
            self.sync_schedule = self.parse_sync_schedule(data["sync_schedule"])
            self.minimum_match_ratio = float(data["minimum_match_ratio"])

        except Exception as e:
            self.general_logger.error(f"Failed to update settings: {str(e)}")

    def parse_sync_schedule(self, input_string):
        try:
            ret = []
            if input_string != "":
                raw_sync_schedule = [int(re.sub(r"\D", "", start_time.strip())) for start_time in input_string.split(",")]
                temp_sync_schedule = [0 if x < 0 or x > 23 else x for x in raw_sync_schedule]
                cleaned_sync_schedule = sorted(list(set(temp_sync_schedule)))
                ret = cleaned_sync_schedule

        except Exception as e:
            self.general_logger.error(f"Time not in correct format: {str(e)}")
            self.general_logger.error(f"Schedule Set to {ret}")

        return ret

    def load_settings(self):
        data = {
            "readarr_address": self.readarr_address,
            "readarr_api_key": self.readarr_api_key,
            "search_type": self.search_type,
            "sleep_interval": self.sleep_interval,
            "sync_schedule": self.sync_schedule,
            "minimum_match_ratio": self.minimum_match_ratio,
        }
        socketio.emit("settings_loaded", data)


app = Flask(__name__)
app.secret_key = "secret_key"
socketio = SocketIO(app)
data_handler = DataHandler()


@app.route("/")
def home():
    return render_template("base.html")


@socketio.on("readarr_get_wanted")
def readarr():
    thread = threading.Thread(target=data_handler.get_wanted_list_from_readarr, name="Readarr_Thread")
    thread.daemon = True
    thread.start()


@socketio.on("stop_readarr")
def stop_readarr():
    data_handler.readarr_stop_event.set()


@socketio.on("reset_readarr")
def reset_readarr():
    data_handler.reset_readarr()


@socketio.on("stop_libgen")
def stop_libgen():
    data_handler.stop_libgen()


@socketio.on("reset_libgen")
def reset_libgen():
    data_handler.reset_libgen()


@socketio.on("add_to_download_list")
def add_to_download_list(data):
    data_handler.add_items_to_download(data)


@socketio.on("connect")
def connection():
    data_handler.connect()


@socketio.on("disconnect")
def disconnect():
    data_handler.disconnect()


@socketio.on("load_settings")
def load_settings():
    data_handler.load_settings()


@socketio.on("update_settings")
def update_settings(data):
    data_handler.update_settings(data)
    data_handler.save_config_to_file()


if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000)

