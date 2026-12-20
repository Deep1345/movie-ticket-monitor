"""Document the standard error format in the OpenAPI schema (shown in /api/docs/).

drf-spectacular builds the schema from views and serializers, but it can't see which errors a view
may return. This "postprocessing hook" runs on the finished schema, adds one shared `Error`
schema, and lists the possible error responses on every operation.
"""

ERROR_SCHEMA = {
    "type": "object",
    "description": "Every API error has this shape (see core/exceptions.py).",
    "properties": {
        "error": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Stable machine-readable code.",
                    "example": "validation_error",
                },
                "message": {
                    "type": "string",
                    "description": "One human-readable sentence.",
                    "example": "Some fields are invalid.",
                },
                "fields": {
                    "type": "object",
                    "description": "Per-field messages for validation errors; empty otherwise.",
                    "additionalProperties": {"type": "array", "items": {"type": "string"}},
                    "example": {"password": ["This password is too short."]},
                },
            },
            "required": ["code", "message", "fields"],
        }
    },
    "required": ["error"],
}

DESCRIPTIONS = {
    "400": "Invalid input (validation_error, parse_error).",
    "401": "Not logged in (not_authenticated).",
    "403": "Not allowed, or missing CSRF token (permission_denied).",
    "404": "No such object (not_found).",
    "429": "Too many requests (throttled). See the Retry-After header.",
    "500": "Unexpected server error (server_error).",
}


def add_error_responses(result, generator, request, public):
    """Add the Error schema and error responses to every operation. Called by drf-spectacular."""
    result.setdefault("components", {}).setdefault("schemas", {})["Error"] = ERROR_SCHEMA
    error_content = {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}

    for path, operations in result.get("paths", {}).items():
        for operation in operations.values():
            codes = ["400", "403", "429", "500"]
            # An empty entry {} in "security" means "works without logging in". Without it,
            # the endpoint requires a login and can answer 401.
            if {} not in operation.get("security", [{}]):
                codes.append("401")
            # Paths with a parameter (/api/movies/{id}/) can point at something that doesn't exist.
            if "{" in path:
                codes.append("404")
            for code in sorted(codes):
                operation.setdefault("responses", {}).setdefault(
                    code, {"description": DESCRIPTIONS[code], "content": error_content}
                )
    return result
