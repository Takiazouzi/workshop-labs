#!/usr/bin/env python3
"""Check challenge YAML and reserve Compose host ports."""

import argparse
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import secrets
import sys

import yaml


ROOT = Path(__file__).resolve().parent
CHALLENGES = ROOT / "challenges"
RESERVATIONS = ROOT / ".port-reservations"
COMPOSE_NAMES = {"compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml"}
PORT_RANGE = range(20_000, 30_000)


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node)
            if key in keys:
                raise ValueError(f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}")
            keys.add(key)
        return super().construct_mapping(node, deep)


def read_mapping(path):
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
        if not isinstance(data, dict):
            raise ValueError("expected a YAML mapping")
        return data
    except (OSError, yaml.YAMLError, ValueError, TypeError) as error:
        raise ValueError(f"{path}: {error}") from error


def find_files(root, names):
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(
            name for name in subdirs
            if not name.startswith(".") and not (Path(directory) / name / ".git").exists()
        )
        for name in sorted(names.intersection(files)):
            yield Path(directory) / name


@contextmanager
def repository_lock():
    with (ROOT / ".challenge-tools.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def published_ports(entry):
    if isinstance(entry, dict):
        published = entry.get("published")
        if published is None:
            return range(0)
        published = str(published)
    elif type(entry) in (int, str):
        # Split from the right so a bracketed IPv6 host address stays intact.
        mapping = str(entry).split("/", 1)[0].rsplit(":", 2)
        if len(mapping) == 1 or mapping[-2] == "":
            return range(0)
        published = mapping[-2]
    else:
        raise ValueError(f"invalid port mapping {entry!r}")

    if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?", published):
        raise ValueError(f"expected a literal published port or range in {entry!r}")
    start, _, end = published.partition("-")
    first, last = int(start), int(end or start)
    if first == last == 0:
        return range(0)
    if not 1 <= first <= last <= 65535:
        raise ValueError(f"invalid published port or range {published!r}")
    return range(first, last + 1)


def scan_ports():
    owners = {}
    for path in find_files(ROOT, COMPOSE_NAMES):
        data = read_mapping(path)
        services = data.get("services", {})
        if "include" in data or not isinstance(services, dict):
            raise ValueError(f"{path}: expected inline Compose services")
        for name, service in services.items():
            try:
                if not isinstance(service, dict) or "extends" in service:
                    raise ValueError("expected an inline service definition")
                ports = service.get("ports", [])
                if not isinstance(ports, list):
                    raise ValueError("ports must be a list")
                for entry in ports:
                    for port in published_ports(entry):
                        owners.setdefault(port, []).append(f"{path.relative_to(ROOT)} ({name})")
            except ValueError as error:
                raise ValueError(f"{path} ({name}): {error}") from error
    return owners


def choose_port(used_ports):
    reserved = set()
    if RESERVATIONS.exists():
        reserved = {int(path.name) for path in RESERVATIONS.iterdir() if path.name.isdecimal()}
    unavailable = {
        port + offset for port in set(used_ports) | reserved for offset in (-1, 0, 1)
    }
    available = [port for port in PORT_RANGE if port not in unavailable]
    if not available:
        raise ValueError("no available ports in 20000–29999")
    return secrets.choice(available)


def reserve_port():
    with repository_lock():
        port = choose_port(scan_ports())
        RESERVATIONS.mkdir(exist_ok=True)
        (RESERVATIONS / str(port)).touch(exist_ok=False)
    print(port)


def release_port(port):
    with repository_lock():
        reservation = RESERVATIONS / str(port)
        if not reservation.is_file():
            raise ValueError(f"port {port} has no standalone reservation")
        reservation.unlink()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def integer(value):
    return type(value) is int and value >= 0


def check_yaml(path):
    data = read_mapping(path)
    errors = []
    for key in ("name", "author", "category", "description", "attribution"):
        if not nonempty(data.get(key)):
            errors.append(f"{key} must be a nonempty string")
    for key in ("connection_info", "version"):
        if key in data and data[key] is not None and not isinstance(data[key], str):
            errors.append(f"{key} must be a string")
    value = data.get("value")
    if not integer(value) and (data.get("type") != "dynamic" or value is not None):
        errors.append("value must be a nonnegative integer")
    if data.get("type") not in ("standard", "dynamic"):
        errors.append("type must be standard or dynamic")
    if data.get("state", "visible") not in ("hidden", "visible"):
        errors.append("state must be hidden or visible")
    if "attempts" in data and not integer(data["attempts"]):
        errors.append("attempts must be a nonnegative integer")
    extra = data.get("extra", {})
    if not isinstance(extra, dict):
        errors.append("extra must be a mapping")
    elif data.get("type") == "dynamic":
        for key in ("initial", "minimum", "decay"):
            if not integer(extra.get(key)):
                errors.append(f"extra.{key} must be a nonnegative integer")
        if integer(extra.get("decay")) and extra["decay"] == 0:
            errors.append("extra.decay must be positive")
        if all(integer(extra.get(key)) for key in ("initial", "minimum")) and extra["minimum"] > extra["initial"]:
            errors.append("extra.minimum must be at most extra.initial")

    def attachment(value):
        if not nonempty(value) or Path(value).is_absolute():
            return False
        target = (path.parent / value).resolve()
        return target.is_relative_to(path.parent.resolve()) and target.is_file()

    def flag(value):
        return nonempty(value) or (
            isinstance(value, dict)
            and value.get("type") in ("static", "regex")
            and nonempty(value.get("content"))
            and isinstance(value.get("data", ""), str)
        )

    def hint(value):
        return nonempty(value) or (
            isinstance(value, dict)
            and nonempty(value.get("content"))
            and integer(value.get("cost", 0))
        )

    validators = {
        "files": (attachment, "must point to an existing file inside this challenge"),
        "flags": (flag, "must be a string or a static/regex flag mapping"),
        "hints": (hint, "must be a string or a hint mapping with content and a nonnegative cost"),
        "tags": (nonempty, "must be a nonempty string"),
        "topics": (nonempty, "must be a nonempty string"),
    }
    for key, (validate, message) in validators.items():
        values = data.get(key, [])
        if not isinstance(values, list):
            errors.append(f"{key} must be a list")
            continue
        for index, value in enumerate(values):
            if not validate(value):
                errors.append(f"{key}[{index}] {message}")

    requirements = data.get("requirements", [])
    if isinstance(requirements, dict):
        if "anonymize" in requirements and type(requirements["anonymize"]) is not bool:
            errors.append("requirements.anonymize must be a boolean")
        requirements = requirements.get("prerequisites")
    if not isinstance(requirements, list):
        errors.append("requirements must be a list or a mapping with a prerequisites list")
    else:
        for index, requirement in enumerate(requirements):
            if not (nonempty(requirement) or (type(requirement) is int and requirement > 0)):
                errors.append(f"requirements[{index}] must be a challenge name or a positive ID")

    solution = data.get("solution")
    if isinstance(solution, dict):
        if solution.get("state", "hidden") not in ("hidden", "visible", "solved"):
            errors.append("solution.state must be hidden, visible or solved")
        solution = solution.get("path", "")
    if solution is not None and not attachment(solution):
        errors.append("solution must point to an existing file inside this challenge")
    return errors


def check(path):
    with repository_lock():
        paths = list(find_files(path, {"challenge.yml"})) if path.is_dir() else [path]
        if not paths:
            raise ValueError(f"{path}: no challenge.yml files found")
        errors = []
        for file in paths:
            try:
                errors.extend(f"{file}: {error}" for error in check_yaml(file))
            except ValueError as error:
                errors.append(str(error))
        for port, owners in sorted(scan_ports().items()):
            if len(owners) > 1:
                errors.append(f"published port {port} appears in {', '.join(owners)}")
        if errors:
            raise ValueError("\n".join(errors))
    print(f"Checked {len(paths)} challenge file(s) and repository Compose ports.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    checker = commands.add_parser("check", help="validate challenge YAML and check Compose port collisions")
    checker.add_argument("path", nargs="?", type=Path, default=CHALLENGES)
    commands.add_parser("port", help="reserve and print a random unused host port")
    release = commands.add_parser("release-port", help="remove a standalone reservation")
    release.add_argument("port", type=int)

    args = parser.parse_args()
    try:
        if args.command == "check":
            check(args.path)
        elif args.command == "port":
            reserve_port()
        else:
            release_port(args.port)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
