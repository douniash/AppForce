"""Factory-stage nodes for `new_web_api` (post–plan-approval). See docs/spec/05-orchestration.md §5.11."""

NEW_WEB_API_FACTORY_NODES: list[dict] = [
    {
        "key": "api_contract",
        "agent_key": "architect",
        "title": "API contract & ADR",
        "depends_on": [],
        "ownership_globs": [],
    },
    {
        "key": "database",
        "agent_key": "developer",
        "title": "Database schema",
        "depends_on": ["api_contract"],
        "ownership_globs": ["db/**"],
    },
    {
        "key": "api_impl",
        "agent_key": "developer",
        "title": "API implementation",
        "depends_on": ["database"],
        "ownership_globs": ["apps/api/**"],
    },
    {
        "key": "web_impl",
        "agent_key": "developer",
        "title": "Web implementation",
        "depends_on": ["api_contract"],
        "ownership_globs": ["apps/web/**"],
    },
    {
        "key": "qa_api",
        "agent_key": "qa",
        "title": "API tests",
        "depends_on": ["api_impl"],
        "ownership_globs": ["apps/api/tests/**"],
    },
    {
        "key": "qa_web",
        "agent_key": "qa",
        "title": "Web tests",
        "depends_on": ["web_impl"],
        "ownership_globs": ["apps/web/**/*.test.*"],
    },
    {
        "key": "review",
        "agent_key": "reviewer",
        "title": "Code review",
        "depends_on": ["qa_api", "qa_web"],
        "ownership_globs": [],
    },
]

NEW_WEB_API_TEMPLATE = {
    "key": "new_web_api",
    "name": "New web + API application",
    "profile_keys": ["web-next", "rest-fastapi"],
    "definition": {
        "nodes": NEW_WEB_API_FACTORY_NODES,
        "gates": [
            {"after": "api_contract", "approval_type": "architecture"},
            {"after": "review", "approval_type": "merge"},
        ],
    },
}