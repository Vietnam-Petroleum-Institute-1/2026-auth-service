"""Create or update a linked app (service) from the server shell.

From Canvas/backend:
    .venv/bin/python scripts/register_service.py vpinsights "VPInsights" \
        https://portal.example.vn --default-role viewer

A developer's local copy of an app (http://localhost:<port>) is refused outside development
unless --allow-local is given, so a production server only links to a laptop on purpose.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import get_args
from urllib.parse import urlsplit

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.database import get_db  # noqa: E402
from src.models.access import ServiceModel  # noqa: E402
from src.modules.access.repository import AccessRepository  # noqa: E402
from src.modules.access.schemas import ServiceInput, ServiceRole  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("service_id")
    parser.add_argument("name")
    parser.add_argument("launch_url")
    parser.add_argument("--default-role", choices=get_args(ServiceRole))
    parser.add_argument("--disabled", action="store_true")
    parser.add_argument("--allow-local", action="store_true")
    return parser.parse_args(argv)


def validated(args: argparse.Namespace) -> ServiceInput:
    fields = {
        "name": args.name,
        "launch_url": args.launch_url,
        "enabled": not args.disabled,
        "default_role": args.default_role,
    }
    try:
        return ServiceInput(**fields)
    except ValidationError:
        address = urlsplit(args.launch_url)
        if not (args.allow_local and address.scheme == "http" and address.hostname in LOCAL_HOSTS):
            raise
        # The development-only localhost rule is the one being waived here; nothing else is.
        return ServiceInput.model_construct(**fields)


async def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        body = validated(args)
    except ValidationError as exc:
        errors = exc.errors(include_url=False, include_context=False)
        print(json.dumps({"event": "service.refused", "errors": errors}))
        return 1
    async for session in get_db():
        repository = AccessRepository(session)
        model = await repository.service(args.service_id) or ServiceModel(id=args.service_id)
        model.name, model.launch_url, model.enabled = body.name, body.launch_url, body.enabled
        model.default_role = body.default_role
        await repository.save(
            model, "script:register_service", "service.saved", args.service_id, str(body.enabled)
        )
    print(json.dumps({"event": "service.saved", "serviceId": args.service_id}))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
