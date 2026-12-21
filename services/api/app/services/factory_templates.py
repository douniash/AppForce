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

NEW_MOBILE_FACTORY_NODES: list[dict] = [
    {
        "key": "api_contract",
        "agent_key": "architect",
        "title": "API contract & ADR",
        "depends_on": [],
        "ownership_globs": [],
    },
    {
        "key": "screen_contract",
        "agent_key": "architect",
        "title": "Screen contract & ADR",
        "depends_on": ["api_contract"],
        "ownership_globs": [],
    },
    {
        "key": "mobile_impl",
        "agent_key": "mobile_developer",
        "title": "Mobile implementation",
        "depends_on": ["screen_contract"],
        "ownership_globs": ["apps/mobile/**"],
    },
    {
        "key": "qa_mobile",
        "agent_key": "qa",
        "title": "Mobile build",
        "depends_on": ["mobile_impl"],
        "ownership_globs": ["apps/mobile/**"],
    },
    {
        "key": "review",
        "agent_key": "reviewer",
        "title": "Code review",
        "depends_on": ["qa_mobile"],
        "ownership_globs": [],
    },
]

NEW_MOBILE_TEMPLATE = {
    "key": "new_mobile",
    "name": "New mobile application",
    "profile_keys": ["mobile-flutter"],
    "definition": {
        "nodes": NEW_MOBILE_FACTORY_NODES,
        "gates": [
            {"after": "api_contract", "approval_type": "architecture"},
            {"after": "screen_contract", "approval_type": "architecture"},
            {"after": "review", "approval_type": "merge"},
        ],
    },
}

EXISTING_CHANGE_NODES: list[dict] = [
    {
        "key": "repo_intel",
        "agent_key": "architect",
        "title": "Repository intelligence",
        "depends_on": [],
        "ownership_globs": [],
    },
    {
        "key": "change_impl",
        "agent_key": "developer",
        "title": "Change implementation",
        "depends_on": ["repo_intel"],
        "ownership_globs": ["**"],
    },
    {
        "key": "qa_change",
        "agent_key": "qa",
        "title": "Change tests",
        "depends_on": ["change_impl"],
        "ownership_globs": ["**"],
    },
    {
        "key": "review",
        "agent_key": "reviewer",
        "title": "Code review",
        "depends_on": ["qa_change"],
        "ownership_globs": [],
    },
]

EXISTING_CHANGE_TEMPLATE = {
    "key": "existing_change",
    "name": "Change an existing repository",
    "profile_keys": [],
    "definition": {
        "nodes": EXISTING_CHANGE_NODES,
        "gates": [
            {"after": "review", "approval_type": "merge"},
        ],
    },
}

TICKET_CHANGE_TEMPLATE = {
    "key": "ticket_change",
    "name": "Carry out a maintenance ticket",
    "profile_keys": [],
    "definition": {
        "nodes": [
            {
                "key": "ticket_apply",
                "agent_key": "ticket_agent",
                "title": "Apply the ticket",
                "depends_on": [],
                "ownership_globs": ["**"],
            }
        ],
        "gates": [],
    },
}