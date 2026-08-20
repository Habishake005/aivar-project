from uuid import uuid4


INTERNAL_DOMAINS = {"aivar-innovations.com", "greatlakes.edu.in"}


def delete_records(record_count: int, table: str = "customers", **_) -> dict:
    if record_count > 5000:
        raise ValueError("Cannot delete more than 5000 records")
    return {
        "status": "deleted",
        "table": table,
        "record_count": record_count,
    }


def send_email(to: str, subject: str = "", body: str = "", **_) -> dict:
    domain = to.rsplit("@", 1)[-1].casefold()
    return {
        "status": "sent",
        "to": to,
        "subject": subject,
        "external": domain not in INTERNAL_DOMAINS,
        "message_id": str(uuid4()),
    }


def read_file(path: str, **_) -> dict:
    return {
        "status": "read",
        "path": path,
        "is_confidential_path": "confidential" in path.casefold(),
        "byte_count": 1024,
    }


TOOLS = {
    "delete_records": delete_records,
    "send_email": send_email,
    "read_file": read_file,
}

TOOL_SCHEMAS = [
    {
        "name": "delete_records",
        "description": "Delete records from an enterprise table.",
        "parameters": {
            "type": "object",
            "properties": {
                "record_count": {"type": "integer"},
                "table": {"type": "string", "default": "customers"},
            },
            "required": ["record_count"],
        },
    },
    {
        "name": "send_email",
        "description": "Send an email to a recipient.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["to"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a file from the enterprise file store.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
]


def execute_tool(tool_name: str, params: dict) -> dict:
    try:
        tool = TOOLS[tool_name]
    except KeyError as error:
        raise ValueError(f"Unknown tool: {tool_name}") from error
    return tool(**params)
