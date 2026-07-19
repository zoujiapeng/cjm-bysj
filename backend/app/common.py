from __future__ import annotations

import csv
import io
from typing import Any, Callable

from flask import Response, jsonify, request


def payload() -> dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def int_arg(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = request.args.get(name, default)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def paginate(query, serializer: Callable, *, default_size: int = 20):
    page = int_arg("page", 1, 1)
    page_size = int_arg("page_size", default_size, 1, 100)
    pagination = query.paginate(page=page, per_page=page_size, error_out=False)
    return jsonify(
        {
            "items": [serializer(item) for item in pagination.items],
            "pagination": {
                "page": pagination.page,
                "page_size": pagination.per_page,
                "total": pagination.total,
                "pages": pagination.pages,
            },
        }
    )


def csv_download(filename: str, headers: list[str], rows: list[list[Any]]) -> Response:
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    content = "\ufeff" + stream.getvalue()
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "是"}
