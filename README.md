# CTF author starter kit

Each challenge lives in `challenges/<category>/<slug>/`, following the top-level [CyberTEK 3.0 layout](https://github.com/Securinets-TEKUP/Cybertek-3.0).

## Set up

From the repository root, use Python 3.10+ on Linux, macOS, or WSL.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Add a challenge

Create a folder under the appropriate category in `challenges/` and add a `challenge.yml`. Use `dist/` for player downloads and `challenge/` for source files and author notes. List each download in `files` using a path relative to `challenge.yml`.

For a Docker challenge, add a `compose.yml`, reserve a host port with `python challenge.py port`, and set `connection_info` to the address players will use.

## Check and test

```sh
python challenge.py check
python challenge.py check challenges/cloud/public-shelf
docker compose -f challenges/cloud/public-shelf/compose.yml config --quiet
docker compose -f challenges/cloud/public-shelf/compose.yml up -d --build
```

Open the address in `connection_info` for local testing, then stop the stack with `docker compose -f challenges/cloud/public-shelf/compose.yml down`.

The offline checker reports YAML syntax and duplicate keys, invalid fields for standard and dynamic challenges, missing attachments, and published port collisions. After pulling or merging teammates’ changes, rerun `python challenge.py check` on the combined checkout.

## Host challenges locally

Any challenge with a Compose stack can be hosted on your own machine. Use `host.py` from the repository root:

```sh
python3 host.py list
python3 host.py up public-shelf
python3 host.py down public-shelf
```

You can pass several slugs, a category, or `all`:

```sh
python3 host.py up cloud
python3 host.py down cloud
```

The script builds and starts the stack, then prints the local address once the service is ready. It replaces `chal.securinets.com` with `localhost` in the displayed address. To run a single stack manually instead:

```sh
docker compose -f challenges/cloud/public-shelf/compose.yml up -d --build
docker compose -f challenges/cloud/public-shelf/compose.yml down
```

### Cloud challenges with Floci

The cloud challenges are self-contained: each stack builds a local Floci AWS emulator, seeds it, and exposes only the player-facing gateway.

| Challenge | Local endpoint |
| --- | --- |
| Public Shelf | `http://localhost:23467` |
| Filed Away | `http://localhost:28379` |
| Role Call | `http://localhost:29662` |

Start all three with `python3 host.py up cloud`. Each challenge uses its original flag by default; set `PUBLIC_SHELF_FLAG`, `FILED_AWAY_FLAG`, or `ROLE_CALL_FLAG` to override it when hosting:

```sh
PUBLIC_SHELF_FLAG='MyCTF{custom_flag}' \
  docker compose -f challenges/cloud/public-shelf/compose.yml up -d --build
```

The `challenge.yml` files use `localhost` endpoints for local hosting. If you deploy a stack on a remote server, update its `connection_info` to the public address players will use.

## Reserve a port for an existing challenge

```sh
python challenge.py port
```

The allocator picks randomly from 20000–29999, leaving at least one port between each new allocation and any used or reserved port. It scans `compose.yml`, `compose.yaml`, `docker-compose.yml`, and `docker-compose.yaml` throughout the checkout, including short and long port syntax and ranges. Use literal published ports and inline services so the scan can resolve them.

The standalone command prints and reserves a port. Put it in Compose and update `connection_info`, then run `python challenge.py release-port <port>` with that number to remove the standalone reservation. You can also release an unused reservation.

The lock coordinates concurrent runs in the same checkout. Separate clones can still pick the same port, and host processes are outside the repository scan. If a merged checkout reports a collision, reserve a fresh port for one challenge and update both its Compose mapping and player connection address.

