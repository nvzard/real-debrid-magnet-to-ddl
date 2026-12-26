# Real-Debrid Magnet to Direct Download Link

A dependency-free Python 3 script ([magnet_to_ddl.py](magnet_to_ddl.py)) that converts a magnet link into direct download URL(s) using the Real-Debrid API, ready to paste or pipe into a download manager.

## Requirements

- Python 3.10+ (uses only the Python standard library; no `pip` installs needed)
- A Real-Debrid API token configured in `.env` as `RD_API_TOKEN` (or overridden via environment variable / `--token`)

## Usage

Pass the magnet link as an argument:

```bash
python3 magnet_to_ddl.py "magnet:?xt=urn:btih:..."
```

Or run without arguments to be prompted interactively:

```bash
python3 magnet_to_ddl.py
```

Status and progress messages are printed to `stderr`, while direct download URL(s) are printed to `stdout` (one per line), so you can easily copy or pipe the output:

```bash
python3 magnet_to_ddl.py "magnet:?xt=urn:btih:..." | pbcopy
```

## Options

| Option | Description | Default |
| --- | --- | --- |
| `magnet` | Magnet link to convert (prompts interactively if omitted) | — |
| `--token` | Real-Debrid API token | `RD_API_TOKEN` from env or `.env` |
| `--poll-interval` | Seconds between status polls | `2` |
| `--max-wait` | Maximum seconds to wait for conversion/download | `600` |

### Overriding the API token

```bash
RD_API_TOKEN="YOUR_TOKEN" python3 magnet_to_ddl.py "magnet:?xt=urn:btih:..."
```

or:

```bash
python3 magnet_to_ddl.py --token "YOUR_TOKEN" "magnet:?xt=urn:btih:..."
```

## Notes

- For multi-file torrents, the script selects all files (`files=all`), so Real-Debrid may bundle them into a single `.rar` archive.
- `.env` is listed in `.gitignore` so your API token is not accidentally committed.
