# BookBounty

![Build Status](https://github.com/TheWicklowWolf/BookBounty/actions/workflows/main.yml/badge.svg)
![Docker Pulls](https://img.shields.io/docker/pulls/thewicklowwolf/bookbounty.svg)

<img src="/src/static/bookbounty.png" alt="image">

BookBounty is a tool for finding missing Readarr books.

**Chaptarr Compatibility:** BookBounty works with both Readarr and Chaptarr. Throughout this documentation, references to `Readarr` or `readarr` are retained for compatibility with the existing code and configuration. Wherever Readarr is mentioned, Chaptarr can be used as an alternative. No changes to existing environment variable names, configuration keys or code references are required.

Search and download are powered by [Shelfmark](https://github.com/calibrain/shelfmark) by CaliBrain (MIT licensed, copy in `src/engine/LICENSE.shelfmark`), vendored under `src/engine`. Thank you to CaliBrain and the Shelfmark contributors for the engine: direct downloads from LibGen and OceanofPDF (Anna's Archive is off by default), mirror failover and Cloudflare / DDoS-Guard bypass.

## Run using docker-compose

```yaml
services:
  bookbounty:
    image: thewicklowwolf/bookbounty:latest
    container_name: bookbounty
    ports:
      - 5000:5000
    volumes:
      - /path/to/config:/bookbounty/config
      - /path/to/downloads:/bookbounty/downloads
      - /etc/localtime:/etc/localtime:ro
    shm_size: 1gb
    restart: unless-stopped
```

---

## Configuration via environment variables

Certain values can be set via environment variables:

* **PUID**: The user ID to run the app with. Defaults to `1000`.
* **PGID**: The group ID to run the app with. Defaults to `1000`.
* **readarr_address**: The URL for Readarr. Defaults to `http://192.168.1.2:8787`.
* **readarr_api_key**: The API key for Readarr. Defaults to ` `.
* **sleep_interval**: Interval to sleep between downloads (seconds). Defaults to `0`.
* **sync_schedule**: Scheduled hours to run e.g. 14 for 2pm (comma separated values in 24hr). Defaults to ` `.
* **minimum_match_ratio**: Minimum percentage for a match. Defaults to `90`.
* **selected_path_type**: Select Download Structure (file or folder). Defaults to `file`.
* **search_type**: Select Search Type (fiction or non-fiction). Defaults to `fiction`.
* **library_scan_on_completion**: Whether to scan Readarr Library on completion. Defaults to `True`.
* **request_timeout**: Timeout for requests (seconds). Defaults to `120`.
* **thread_limit**: Max number of threads to use. Defaults to `1`.
* **selected_language**: Filter download by languages (specific languages or all). Defaults to `English`. This is used if BookBounty is unable to get the languages from the Readarr Metadata Profile.
* **preferred_extensions_fiction**: Filter fiction download by extension (comma separated). Defaults to `.epub, .mobi, .azw3, .djvu`.
* **preferred_extensions_non_fiction**: Filter non-fiction download by extension (comma separated). Defaults to `.pdf .epub, .mobi, .azw3, .djvu`.
* **search_last_name_only**: Use only the author's last name in searches. Defaults to `False`.
* **search_shortened_title**: Use shortened title when searching (remove everything after `:`). Defaults to `False`.

## Download engine

| Variable | Default | Purpose |
| --- | --- | --- |
| `DOWNLOAD_SOURCES` | `annas_archive,libgen,oceanofpdf` | Sources to search, in order. Later sources are only queried when earlier ones have no usable result. To turn OceanofPDF off, set this to `annas_archive,libgen`. |
| `AA_ENABLED` | `false` | Anna's Archive shut down in December 2026, so it is not searched or contacted unless you set this to `true` and give `AA_MIRROR_URLS`. Beware of copycat sites. |
| `AA_MIRROR_URLS` | `https://annas-archive.gl,https://annas-archive.pk,https://annas-archive.vg,https://annas-archive.gd,https://annas-archive.is` | Anna's Archive mirrors (comma separated), tried in order until one works. |
| `LIBGEN_MIRROR_URLS` | `https://libgen.bz,https://libgen.la,https://libgen.gl,https://libgen.vg` | LibGen mirrors (comma separated), tried in order until one works. |
| `OCEANOFPDF_MIRROR_URLS` | `https://oceanofpdf.com` | OceanofPDF address. Only the first one is used. Needs `USE_CF_BYPASS=true`. Its results carry no language, so the language filter cannot apply to them. |
| `ZLIB_MIRROR_URLS` | empty | Z-Library mirrors (comma separated). Extra download option for books found on Anna's Archive. Also add `zlib` to `SOURCE_PRIORITY`. Needs `USE_CF_BYPASS=true`. |
| `WELIB_MIRROR_URLS` | empty | Welib mirrors (comma separated). Extra download option for books found on Anna's Archive. Also add `welib` to `SOURCE_PRIORITY`. Needs `USE_CF_BYPASS=true`. |
| `AA_BASE_URL` | `auto` | Pin one Anna's Archive URL instead of automatic mirror selection. |
| `AA_DONATOR_KEY` | empty | Enables Anna's Archive fast partner downloads. |
| `FAST_SOURCES_DISPLAY` | `aa-fast,libgen` | Fast download sources, in order. |
| `SOURCE_PRIORITY` | `aa-slow-nowait,aa-slow-wait,oceanofpdf` | Slow download sources, in order. If you set this yourself, keep `oceanofpdf` in it or OceanofPDF stays off. |
| `USE_CF_BYPASS` | `true` | Solve Cloudflare / DDoS-Guard challenges. Required for the slow download sources. |
| `USING_EXTERNAL_BYPASSER` | `false` | Use a FlareSolverr compatible service instead of the built-in Chromium bypasser. |
| `EXT_BYPASSER_URL` | `http://flaresolverr:8191` | External bypasser address. |
| `EXT_BYPASSER_PATH` | `/v1` | External bypasser API path. |
| `EXT_BYPASSER_TIMEOUT` | `60000` | External bypasser timeout (milliseconds). |
| `BYPASS_BROWSER_SANDBOX` | `false` | Run the built-in browser with its sandbox. See Shelfmark's browser sandbox notes. |
| `CUSTOM_DNS`, `USE_DOH`, `PROXY_MODE`, `HTTP_PROXY`, `HTTPS_PROXY`, `SOCKS5_PROXY` | see Shelfmark | Network settings, read by the vendored Shelfmark code under the same names. |

The container needs `shm_size: 1gb` or more when the built-in bypasser is used.

To enable Z-Library and Welib:

```yaml
environment:
  ZLIB_MIRROR_URLS: "https://your-zlib-mirror"
  WELIB_MIRROR_URLS: "https://your-welib-mirror"
  SOURCE_PRIORITY: "welib,zlib,oceanofpdf"
```

## Updating the engine from Shelfmark

`src/engine/shelfmark` holds unmodified Shelfmark files. `src/engine/VENDORED.json` records the sha256 of each one. BookBounty-owned code is limited to the shims listed below and the facade in `src/engine/*.py`.

```
python3.14 scripts/sync_shelfmark.py path/to/shelfmark-main.zip --dry-run
python3.14 scripts/sync_shelfmark.py path/to/shelfmark-main.zip
python3.14 scripts/check_engine.py path/to/shelfmark-main.zip
pytest
```

* `sync_shelfmark.py` follows Shelfmark's imports from the entry points, copies the files it needs and reports what was added, changed or removed. It also lists upstream files that `src/engine/direct.py` mirrors by hand, so you know when to re-read them.
* `check_engine.py` imports every vendored module, compares the shims with upstream and lists configuration keys the vendored code reads that the shim has no default for.

* Shims (BookBounty-owned, never overwritten): `core/config.py`, `config/settings.py`, `core/settings_registry.py`, `core/user_db.py`, `core/request_policy.py`, `release_sources/__init__.py`, `release_sources/direct_download/__init__.py`, `release_sources/libgen/__init__.py`.

Tests run against fake Anna's Archive, LibGen and FlareSolverr servers built from Shelfmark's own fixtures.

## Sync Schedule

Use a comma-separated list of hours to start sync (e.g. `2, 20` will initiate a sync at 2 AM and 8 PM).

> Note: There is a deadband of up to 10 minutes from the scheduled start time.

## Readarr / Chaptarr Integration

You have two choices to integrate BookBounty with Readarr / Chaptarr:

1. Directly map `/bookbounty/downloads` to your main Readarr folder and configure `selected_path_type=folder`.

   This method will attempt to create the correct folder structure (`/author/book/filename.ext`, etc.) before downloading files directly into their respective folders.

2. Alternatively, map `/bookbounty/downloads` to an `_unprocessed` folder and set `selected_path_type=file`.

   This method downloads all files into a single folder. After a library scan in Readarr, some files may remain unmapped and require manual import.

   After importing, you can use the "**Rename Files**" function in Readarr to organize the files into the correct folders.

For both methods, setting `library_scan_on_completion=True` automates the import process in Readarr.

**Note:** Readarr does not automatically rename files upon import. These instructions also apply to Chaptarr.

---

<img src="/src/static/dark.png" alt="image">

---

<img src="/src/static/light.png" alt="image">

---

https://hub.docker.com/r/thewicklowwolf/bookbounty
