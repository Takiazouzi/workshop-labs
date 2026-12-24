# Workshop Labs — Cloud CTF with Floci

Hands-on cloud security challenges you can run entirely on your own machine. Each challenge uses [Floci](https://floci.io) as a local AWS emulator, so you do not need an AWS account or any real cloud credentials.

## What you will practice

| Challenge | Slug | Local endpoint | Focus |
| --- | --- | --- | --- |
| Public Shelf | `public-shelf` | `http://localhost:23467` | Anonymous S3 access and public bucket policies |
| Filed Away | `filed-away` | `http://localhost:28379` | S3 object metadata |
| Role Call | `role-call` | `http://localhost:29662` | S3, IAM roles, and STS AssumeRole |

Every challenge is self-contained: Docker Compose starts a Floci AWS emulator, seeds it with the challenge data, and exposes only the player-facing gateway.

## Requirements

Use Linux, macOS, or WSL with:

- Git
- Docker Engine with Docker Compose v2
- Python 3.10+ (for the setup helper and validation scripts)
- AWS CLI v2

Check your tools:

```sh
docker --version
docker compose version
python3 --version
aws --version
```

Make sure Docker is running before starting the lab (`docker ps` should work without `sudo`). Internet access is needed the first time to pull the Floci and gateway container images.

## Setup

Clone the repository and install the Python helper dependency:

```sh
git clone https://github.com/Takiazouzi/workshop-labs.git
cd workshop-labs

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

From the repository root, verify the environment:

```sh
python3 challenge.py check
python3 host.py list
```

`host.py list` shows the available Compose challenges and their local endpoints.

## Start the workshop

Start all three cloud challenges:

```sh
python3 host.py up cloud
```

The script builds and starts each stack, waits for it to become ready, and prints the local endpoint:

```text
Starting public-shelf...
  ready: http://localhost:23467
Starting filed-away...
  ready: http://localhost:28379
Starting role-call...
  ready: http://localhost:29662
```

The first run may take a little longer while container images are downloaded and Floci seeds the challenge data.

### Run a single challenge

```sh
python3 host.py up public-shelf
python3 host.py down public-shelf
```

You can also pass several slugs, a category, or `all`:

```sh
python3 host.py up public-shelf filed-away
python3 host.py down all
```

### Run with Docker Compose directly

```sh
docker compose -f challenges/cloud/public-shelf/compose.yml up -d --build
docker compose -f challenges/cloud/public-shelf/compose.yml down
```

## Player quick start

Before using the AWS CLI, clear any personal AWS credentials and set a region:

```sh
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE
export AWS_DEFAULT_REGION=us-east-1
```

Each challenge page description explains whether anonymous access or temporary credentials are used. Always point the AWS CLI at the challenge endpoint with `--endpoint-url`, for example:

```sh
aws s3 ls --endpoint-url http://localhost:23467 --no-sign-request
```

Do not use real AWS endpoints or your own AWS account for these challenges.

## Stop the lab

```sh
python3 host.py down cloud
```

This stops and removes the challenge containers and their local networks.

## For workshop organizers

### Use custom flags

Each cloud challenge uses its original flag by default. Override the seeded flag before starting:

```sh
PUBLIC_SHELF_FLAG='Workshop{demo_shelf_flag}' python3 host.py up public-shelf
FILED_AWAY_FLAG='Workshop{demo_metadata_flag}' python3 host.py up filed-away
ROLE_CALL_FLAG='Workshop{demo_role_flag}' python3 host.py up role-call
```

### Validate challenge files

```sh
python3 challenge.py check
```

The checker reports YAML syntax errors, duplicate keys, invalid fields, missing attachments, and published port collisions.

### Add a challenge

Challenges live under `challenges/<category>/<slug>/`. A Docker-based challenge needs:

```text
challenges/cloud/<slug>/
├── challenge.yml      # title, description, flag, connection_info, metadata
├── compose.yml        # services, ports, networks
└── challenge/         # gateway and Floci seed files
```

New challenges can follow the existing cloud stacks. If you change a published port, reserve a free host port and update both `compose.yml` and `connection_info` in `challenge.yml`:

```sh
python3 challenge.py port
```

### Troubleshooting

- **Port already in use**: stop existing stacks with `python3 host.py down all`, then start again.
- **First start is slow**: image pulls and Floci seeding can take some time; wait for the `ready:` line from `host.py`.
- **AWS CLI uses your real credentials**: unset `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, and `AWS_PROFILE`, then use `--no-sign-request` or the temporary credentials from the challenge.
- **Floci did not become ready**: check Docker is running and inspect logs with `docker compose -f challenges/cloud/public-shelf/compose.yml logs`.
- **Remote deployment**: `challenge.yml` uses `localhost` endpoints for local hosting. If you deploy a stack on a server, update `connection_info` to the public address players will use.
