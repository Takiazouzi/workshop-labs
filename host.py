#!/usr/bin/env python3
"""Start and stop Docker Compose challenge stacks locally."""

import argparse
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

import yaml


ROOT = Path(__file__).resolve().parent
CHALLENGES = ROOT / "challenges"
COMPOSE_NAMES = ("compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml")


def discover():
    found = {}
    for config in sorted(CHALLENGES.glob("*/*/challenge.yml")):
        directory = config.parent
        compose = next(
            (directory / name for name in COMPOSE_NAMES if (directory / name).is_file()),
            None,
        )
        if compose is None:
            continue
        data = yaml.safe_load(config.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError(f"{config}: expected a YAML mapping")
        found[directory.name] = (directory, compose, data)
    return found


def select(challenges, names):
    selected = []
    category_names = {directory.parent.name for directory, _, _ in challenges.values()}
    for name in names:
        if name == "all":
            candidates = sorted(challenges)
        elif name in category_names:
            candidates = sorted(
                slug for slug, (directory, _, _) in challenges.items()
                if directory.parent.name == name
            )
        elif name in challenges:
            candidates = [name]
        else:
            raise ValueError(f"unknown challenge or category: {name}")
        for slug in candidates:
            if slug not in selected:
                selected.append(slug)
    return selected


def local_endpoint(data):
    info = data.get("connection_info")
    if not isinstance(info, str) or not info.strip():
        return None
    return re.sub(
        r"(?<![\w.-])chal\.securinets\.com(?![\w.-])",
        "localhost",
        info.strip(),
    )


def port_from_endpoint(endpoint):
    if not endpoint:
        return None
    match = re.search(r":(\d+)(?:/|$)", endpoint) or re.search(r"\s(\d+)$", endpoint)
    return int(match.group(1)) if match else None


def wait_for_port(port, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def compose_command(compose, args):
    return subprocess.run(
        ["docker", "compose", "-f", str(compose), *args],
        cwd=ROOT,
        check=False,
    ).returncode


def list_challenges(challenges):
    for slug, (directory, _, data) in sorted(challenges.items()):
        category = directory.parent.name
        endpoint = local_endpoint(data) or "-"
        print(f"{category}/{slug:<20} {endpoint}")


def up(challenges, selected):
    failed = False
    for slug in selected:
        _, compose, data = challenges[slug]
        print(f"Starting {slug}...", flush=True)
        if compose_command(compose, ["up", "-d", "--build"]) != 0:
            failed = True
            continue
        endpoint = local_endpoint(data)
        port = port_from_endpoint(endpoint)
        if port and not wait_for_port(port):
            print(f"  warning: {endpoint} did not become reachable", file=sys.stderr)
            failed = True
        elif endpoint:
            print(f"  ready: {endpoint}")
        else:
            print("  ready")
    return failed


def down(challenges, selected):
    failed = False
    for slug in selected:
        _, compose, _ = challenges[slug]
        print(f"Stopping {slug}...", flush=True)
        if compose_command(compose, ["down"]) != 0:
            failed = True
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list challenges that have a Compose stack")
    for name, help_text in (("up", "build and start challenges"),
                            ("down", "stop challenges")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(
            "names",
            nargs="+",
            help="challenge slugs, a category such as cloud, or all",
        )
    args = parser.parse_args()

    try:
        challenges = discover()
        if args.command == "list":
            list_challenges(challenges)
            return 0
        selected = select(challenges, args.names)
        failed = up(challenges, selected) if args.command == "up" else down(challenges, selected)
        return 1 if failed else 0
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
