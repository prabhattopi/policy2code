from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas.audit import CodeFinding
from app.services.ast_scanner import ASTCodeScanner
from app.services.repo_cloner import RepoAccessError

router = APIRouter(prefix="/api/v1/code", tags=["code"])


class CodeScanRequest(BaseModel):
    """Request payload for Agent 2 (Tree-sitter AST Code Inspector)."""

    repo_url: Optional[str] = Field(default=None, description="Public HTTPS GitHub/GitLab repository URL")
    local_path: Optional[str] = Field(default=None, description="Local repository path for sandboxed/demo scans")


class CodeScanResponse(BaseModel):
    """AST-level code findings detected in target repository."""

    target: str
    files_scanned: int
    finding_count: int
    findings: List[CodeFinding]


@router.post("/scan", response_model=CodeScanResponse)
async def scan_repository_ast(payload: CodeScanRequest) -> CodeScanResponse:
    """Run Agent 2 (ASTCodeScanner) across a public Git repo or local folder."""
    scanner = ASTCodeScanner()
    try:
        result = await scanner.scan(repo_url=payload.repo_url, local_path=payload.local_path)
    except RepoAccessError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CodeScanResponse(
        target=result.target,
        files_scanned=result.files_scanned,
        finding_count=len(result.findings),
        findings=result.findings,
    )
