import os

from mcp.server.fastmcp import FastMCP

import approval

mcp = FastMCP("oracle-actions")


@mcp.tool()
def propose_issue(title: str, body: str, citations: list[str]) -> dict:
    """Draft a GitHub issue. Stores a proposal only; never calls GitHub."""
    return approval.propose_issue(title, body, citations)


@mcp.tool()
def create_issue(proposal_id: str, token: str) -> dict:
    """Create the issue only if the human-approved token is valid."""
    session = os.getenv("ORACLE_SESSION", "default")
    return approval.create_issue(proposal_id, token, session)


# issue_approval_token is deliberately NOT exposed: only the UI may call it.

if __name__ == "__main__":
    mcp.run()