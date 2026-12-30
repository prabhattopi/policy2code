import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import tree_sitter_javascript as tsjavascript
import tree_sitter_python as tspython
import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Node, Parser

from app.core.config import get_settings
from app.schemas.audit import CodeFinding, ObligationCategory
from app.services.repo_cloner import open_target_repo

_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "out",
    ".pytest_cache",
}

_LANGUAGES: Dict[str, Language] = {
    ".py": Language(tspython.language()),
    ".js": Language(tsjavascript.language()),
    ".jsx": Language(tsjavascript.language()),
    ".mjs": Language(tsjavascript.language()),
    ".ts": Language(tstypescript.language_typescript()),
    ".tsx": Language(tstypescript.language_tsx()),
}

_TRACKER_KEYWORDS = (
    "posthog",
    "mixpanel",
    "gtag",
    "google-analytics",
    "googletagmanager",
    "@analytics",
    "segment",
    "amplitude",
    "plausible",
    "clarity",
    "fbq",
    "hotjar",
    "heap",
    "sentry",
)

_COOKIE_PATTERNS = (
    "document.cookie",
    "cookies.set",
    "set_cookie",
    "cookies().set",
)

_LOG_FUNCTIONS = (
    "console.log",
    "console.info",
    "console.debug",
    "console.warn",
    "logger.info",
    "logger.debug",
    "logger.warning",
    "logger.error",
    "logging.info",
    "logging.debug",
    "print",
)

_PII_IDENTIFIERS = re.compile(
    r"\b(email|user_email|password|passwd|pwd|phone|mobile|ssn|ip_address|client_ip|credit_card|card_number|token|secret)\b",
    re.IGNORECASE,
)

_NETWORK_CALLS = (
    "fetch",
    "axios.post",
    "axios.get",
    "axios.put",
    "requests.post",
    "requests.get",
    "httpx.post",
    "urllib.request.urlopen",
)

_EXTERNAL_URL_RE = re.compile(r"https?://[^\s'\"`)]+", re.IGNORECASE)
_LOCAL_HOST_RE = re.compile(r"https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)", re.IGNORECASE)
_SHARE_DOMAIN_HINT_RE = re.compile(
    r"(adbroker|doubleclick|facebook|analytics|posthog|mixpanel|segment|amplitude|ads|marketing|webhook|ingest)",
    re.IGNORECASE,
)
_OUTBOUND_WRITE_RE = re.compile(r"(\.post|\.put|sendBeacon|method\s*:\s*['\"]post['\"]|json\s*=|body\s*:)", re.IGNORECASE)

_COMMENT_NODE_TYPES = {"comment"}
_IMPORT_NODE_TYPES = {"import_statement", "import_from_statement"}
_CALL_NODE_TYPES = {"call_expression", "call"}
_ASSIGN_NODE_TYPES = {"assignment_expression", "assignment"}


@dataclass(frozen=True)
class ScanResult:
    """Output of Agent 2 static AST repository scan."""

    target: str
    files_scanned: int
    findings: List[CodeFinding]


def _node_text(node: Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_snippet(source_lines: List[str], line_start: int, line_end: int) -> str:
    start_idx = max(0, line_start - 1)
    end_idx = min(len(source_lines), line_end)
    snippet = "\n".join(source_lines[start_idx:end_idx]).strip()
    return snippet[:320]


def _is_inside_comment(node: Node) -> bool:
    curr: Optional[Node] = node
    while curr is not None:
        if curr.type in _COMMENT_NODE_TYPES:
            return True
        curr = curr.parent
    return False


def _match_prefix(target: str, candidates: Tuple[str, ...]) -> Optional[str]:
    lowered = target.lower()
    for item in candidates:
        if item in lowered:
            return item
    return None


class ASTCodeScanner:
    """Agent 2: Static AST Code Inspector powered by Tree-sitter.

    Walks JS/TS/TSX/Python syntax trees (ignoring comments) to extract verifiable
    compliance findings with exact file paths and 1-based line numbers.
    """

    def scan_directory(self, root_dir: Path) -> ScanResult:
        findings: List[CodeFinding] = []
        files_scanned = 0
        seen_keys: set[tuple[str, int, str]] = set()

        for file_path in sorted(root_dir.rglob("*")):
            if not file_path.is_file():
                continue
            if any(part in _SKIP_DIRS for part in file_path.parts):
                continue
            lang = _LANGUAGES.get(file_path.suffix.lower())
            if lang is None:
                continue

            try:
                source_bytes = file_path.read_bytes()
            except OSError:
                continue

            if len(source_bytes) > 512_000:
                continue

            files_scanned += 1
            rel_path = file_path.relative_to(root_dir).as_posix()
            file_findings = self._scan_source(rel_path, source_bytes, lang)

            for item in file_findings:
                dedup_key = (item.file_path, item.line_start, item.category.value)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                findings.append(item)

        # Assign sequential deterministic IDs
        numbered = [
            item.model_copy(update={"id": f"CODE-{idx:02d}"})
            for idx, item in enumerate(findings, start=1)
        ]
        return ScanResult(target=str(root_dir), files_scanned=files_scanned, findings=numbered)

    def _scan_source(self, rel_path: str, source_bytes: bytes, lang: Language) -> List[CodeFinding]:
        parser = Parser(lang)
        tree = parser.parse(source_bytes)
        source_lines = source_bytes.decode("utf-8", errors="replace").splitlines()
        results: List[CodeFinding] = []

        stack: List[Node] = [tree.root_node]
        while stack:
            node = stack.pop()
            if node.type in _COMMENT_NODE_TYPES:
                continue

            line_start = node.start_point.row + 1
            line_end = node.end_point.row + 1
            text = _node_text(node, source_bytes)

            if node.type in _IMPORT_NODE_TYPES:
                tracker = _match_prefix(text, _TRACKER_KEYWORDS)
                if tracker:
                    results.append(
                        CodeFinding(
                            id="CODE-00",
                            category=ObligationCategory.ANALYTICS_TRACKING,
                            file_path=rel_path,
                            line_start=line_start,
                            line_end=line_end,
                            symbol_or_call=f"import:{tracker}",
                            snippet=_extract_snippet(source_lines, line_start, line_end),
                            confidence=0.96,
                        )
                    )

            elif node.type in _ASSIGN_NODE_TYPES:
                lhs = _node_text(node.children[0], source_bytes) if node.children else text
                cookie_hit = _match_prefix(lhs, _COOKIE_PATTERNS)
                if cookie_hit and not _is_inside_comment(node):
                    results.append(
                        CodeFinding(
                            id="CODE-00",
                            category=ObligationCategory.COOKIES_CONSENT,
                            file_path=rel_path,
                            line_start=line_start,
                            line_end=line_end,
                            symbol_or_call=cookie_hit,
                            snippet=_extract_snippet(source_lines, line_start, line_end),
                            confidence=0.95,
                        )
                    )

            elif node.type in _CALL_NODE_TYPES and node.children:
                callee = _node_text(node.children[0], source_bytes)
                self._inspect_call(
                    rel_path=rel_path,
                    callee=callee,
                    full_call=text,
                    line_start=line_start,
                    line_end=line_end,
                    source_lines=source_lines,
                    results=results,
                )

            # Traverse children in reverse so stack pops top-to-bottom order
            for child in reversed(node.children):
                if child.type not in _COMMENT_NODE_TYPES:
                    stack.append(child)

        return results

    def _inspect_call(
        self,
        rel_path: str,
        callee: str,
        full_call: str,
        line_start: int,
        line_end: int,
        source_lines: List[str],
        results: List[CodeFinding],
    ) -> None:
        snippet = _extract_snippet(source_lines, line_start, line_end)

        tracker = _match_prefix(callee, _TRACKER_KEYWORDS)
        if tracker:
            results.append(
                CodeFinding(
                    id="CODE-00",
                    category=ObligationCategory.ANALYTICS_TRACKING,
                    file_path=rel_path,
                    line_start=line_start,
                    line_end=line_end,
                    symbol_or_call=callee[:120],
                    snippet=snippet,
                    confidence=0.97,
                )
            )
            return

        cookie_call = _match_prefix(callee, _COOKIE_PATTERNS)
        if cookie_call:
            results.append(
                CodeFinding(
                    id="CODE-00",
                    category=ObligationCategory.COOKIES_CONSENT,
                    file_path=rel_path,
                    line_start=line_start,
                    line_end=line_end,
                    symbol_or_call=callee[:120],
                    snippet=snippet,
                    confidence=0.95,
                )
            )
            return

        log_call = _match_prefix(callee, _LOG_FUNCTIONS)
        if log_call and _PII_IDENTIFIERS.search(full_call):
            results.append(
                CodeFinding(
                    id="CODE-00",
                    category=ObligationCategory.PII_LOGGING,
                    file_path=rel_path,
                    line_start=line_start,
                    line_end=line_end,
                    symbol_or_call=callee[:120],
                    snippet=snippet,
                    confidence=0.92,
                )
            )
            return

        net_call = _match_prefix(callee, _NETWORK_CALLS)
        if net_call:
            urls = _EXTERNAL_URL_RE.findall(full_call)
            external_urls = [u for u in urls if not _LOCAL_HOST_RE.match(u)]
            if external_urls:
                target_url = external_urls[0]
                if target_url.lower().startswith("http://"):
                    category = ObligationCategory.ENCRYPTION_SECURITY
                elif _SHARE_DOMAIN_HINT_RE.search(target_url) or (
                    _OUTBOUND_WRITE_RE.search(full_call) and _PII_IDENTIFIERS.search(full_call)
                ):
                    category = ObligationCategory.THIRD_PARTY_SHARING
                else:
                    return
                results.append(
                    CodeFinding(
                        id="CODE-00",
                        category=category,
                        file_path=rel_path,
                        line_start=line_start,
                        line_end=line_end,
                        symbol_or_call=f"{callee} -> {target_url[:80]}",
                        snippet=snippet,
                        confidence=0.90,
                    )
                )

    async def scan(
        self,
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
    ) -> ScanResult:
        """Scan either a local codebase directory or a cloned public Git repository."""
        settings = get_settings()
        async with open_target_repo(
            repo_url=repo_url,
            local_path=local_path,
            max_size_mb=settings.max_clone_size_mb,
        ) as (repo_path, target_label):
            result = self.scan_directory(repo_path)
            return ScanResult(
                target=target_label,
                files_scanned=result.files_scanned,
                findings=result.findings,
            )
