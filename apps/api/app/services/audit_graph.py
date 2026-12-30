import asyncio
import logging
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.config import get_settings
from app.schemas.audit import (
    AuditReport,
    CodeFinding,
    DriftViolation,
    LLMTelemetry,
    PolicyObligation,
    RemediationPatch,
    RuntimeFinding,
)
from app.services.ast_scanner import ASTCodeScanner
from app.services.drift_judge import DriftJudgeAgent
from app.services.llm_router import LLMRouter
from app.services.policy_parser import PolicyParserAgent
from app.services.remediator import RemediatorAgent
from app.services.repo_cloner import open_target_repo
from app.services.runtime_sniffer import PlaywrightRuntimeSniffer

logger = logging.getLogger("policy2code.audit_graph")


class AuditState(TypedDict, total=False):
    audit_id: str
    policy_url: Optional[str]
    policy_text: Optional[str]
    repo_url: Optional[str]
    local_path: Optional[str]
    app_url: Optional[str]
    obligations: List[PolicyObligation]
    code_findings: List[CodeFinding]
    runtime_findings: List[RuntimeFinding]
    file_contents: Dict[str, str]
    violations: List[DriftViolation]
    compliance_score: int
    summary: str
    patches: List[RemediationPatch]
    telemetry: List[LLMTelemetry]
    warnings: List[str]


class AuditOrchestrator:
    """LangGraph-powered 4-stage multi-agent compliance audit pipeline."""

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or LLMRouter()
        self.policy_agent = PolicyParserAgent(router=self.router)
        self.ast_scanner = ASTCodeScanner()
        self.runtime_sniffer = PlaywrightRuntimeSniffer()
        self.drift_judge = DriftJudgeAgent(router=self.router)
        self.remediator = RemediatorAgent(router=self.router)
        self.graph = self._compile_graph()

    def _compile_graph(self):
        builder = StateGraph(AuditState)
        builder.add_node("parse_policy", self._node_parse_policy)
        builder.add_node("inspect_targets", self._node_inspect_targets)
        builder.add_node("judge_drift", self._node_judge_drift)
        builder.add_node("generate_patches", self._node_generate_patches)

        builder.add_edge(START, "parse_policy")
        builder.add_edge("parse_policy", "inspect_targets")
        builder.add_edge("inspect_targets", "judge_drift")
        builder.add_edge("judge_drift", "generate_patches")
        builder.add_edge("generate_patches", END)
        return builder.compile()

    async def _node_parse_policy(self, state: AuditState) -> Dict[str, Any]:
        _, obligations, telemetry = await self.policy_agent.extract(
            policy_url=state.get("policy_url"),
            policy_text=state.get("policy_text"),
        )
        return {
            "obligations": obligations,
            "telemetry": [*state.get("telemetry", []), telemetry],
        }

    async def _scan_code_and_cache_files(
        self,
        repo_url: Optional[str],
        local_path: Optional[str],
    ) -> tuple[List[CodeFinding], Dict[str, str]]:
        if not repo_url and not local_path:
            return [], {}
        settings = get_settings()
        async with open_target_repo(
            repo_url=repo_url,
            local_path=local_path,
            max_size_mb=settings.max_clone_size_mb,
        ) as (repo_dir, _):
            scan_res = self.ast_scanner.scan_directory(repo_dir)
            contents: Dict[str, str] = {}
            for cf in scan_res.findings:
                if cf.file_path not in contents:
                    target = (repo_dir / cf.file_path).resolve()
                    if target.is_file():
                        contents[cf.file_path] = target.read_text(encoding="utf-8", errors="replace")
            return scan_res.findings, contents

    async def _node_inspect_targets(self, state: AuditState) -> Dict[str, Any]:
        warnings = list(state.get("warnings", []))

        async def run_code():
            return await self._scan_code_and_cache_files(
                repo_url=state.get("repo_url"),
                local_path=state.get("local_path"),
            )

        async def run_runtime():
            app_url = state.get("app_url")
            if not app_url:
                return []
            snap = await self.runtime_sniffer.inspect(app_url=app_url, wait_ms=1500)
            return snap.findings

        code_res, runtime_res = await asyncio.gather(
            run_code(), run_runtime(), return_exceptions=True
        )

        code_findings: List[CodeFinding] = []
        file_contents: Dict[str, str] = {}
        if isinstance(code_res, Exception):
            warnings.append(f"Static code scan skipped: {code_res}")
        else:
            code_findings, file_contents = code_res

        runtime_findings: List[RuntimeFinding] = []
        if isinstance(runtime_res, Exception):
            warnings.append(f"Runtime browser inspection skipped: {runtime_res}")
        else:
            runtime_findings = runtime_res

        return {
            "code_findings": code_findings,
            "file_contents": file_contents,
            "runtime_findings": runtime_findings,
            "warnings": warnings,
        }

    async def _node_judge_drift(self, state: AuditState) -> Dict[str, Any]:
        violations, score, summary, telemetry = await self.drift_judge.adjudicate(
            obligations=state.get("obligations", []),
            code_findings=state.get("code_findings", []),
            runtime_findings=state.get("runtime_findings", []),
        )
        telemetries = list(state.get("telemetry", []))
        if telemetry is not None:
            telemetries.append(telemetry)
        return {
            "violations": violations,
            "compliance_score": score,
            "summary": summary,
            "telemetry": telemetries,
        }

    async def _node_generate_patches(self, state: AuditState) -> Dict[str, Any]:
        patches, patch_telemetries = await self.remediator.generate_patches(
            violations=state.get("violations", []),
            file_contents=state.get("file_contents", {}),
        )
        return {
            "patches": patches,
            "telemetry": [*state.get("telemetry", []), *patch_telemetries],
        }

    def _build_initial_state(
        self,
        policy_url: Optional[str] = None,
        policy_text: Optional[str] = None,
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
        app_url: Optional[str] = None,
    ) -> AuditState:
        return AuditState(
            audit_id=uuid.uuid4().hex[:10].upper(),
            policy_url=policy_url,
            policy_text=policy_text,
            repo_url=repo_url,
            local_path=local_path,
            app_url=app_url,
            obligations=[],
            code_findings=[],
            runtime_findings=[],
            file_contents={},
            violations=[],
            compliance_score=100,
            summary="",
            patches=[],
            telemetry=[],
            warnings=[],
        )

    @staticmethod
    def _to_report(state: AuditState) -> AuditReport:
        return AuditReport(
            audit_id=state["audit_id"],
            compliance_score=state.get("compliance_score", 100),
            obligations=state.get("obligations", []),
            code_findings=state.get("code_findings", []),
            runtime_findings=state.get("runtime_findings", []),
            violations=state.get("violations", []),
            patches=state.get("patches", []),
            telemetry=state.get("telemetry", []),
            summary=state.get("summary", ""),
        )

    async def run(
        self,
        policy_url: Optional[str] = None,
        policy_text: Optional[str] = None,
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
        app_url: Optional[str] = None,
    ) -> AuditReport:
        """Execute full LangGraph audit pipeline and return final AuditReport."""
        initial = self._build_initial_state(policy_url, policy_text, repo_url, local_path, app_url)
        final_state = await self.graph.ainvoke(initial)
        return self._to_report(final_state)

    async def stream(
        self,
        policy_url: Optional[str] = None,
        policy_text: Optional[str] = None,
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
        app_url: Optional[str] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream live node transitions and final AuditReport for SSE UI updates."""
        state = self._build_initial_state(policy_url, policy_text, repo_url, local_path, app_url)
        yield {"event": "audit_started", "audit_id": state["audit_id"], "node": "start"}

        merged: Dict[str, Any] = dict(state)
        async for update in self.graph.astream(state, stream_mode="updates"):
            for node_name, node_payload in update.items():
                merged.update(node_payload)
                yield {
                    "event": "node_completed",
                    "audit_id": state["audit_id"],
                    "node": node_name,
                    "counts": {
                        "obligations": len(merged.get("obligations", [])),
                        "code_findings": len(merged.get("code_findings", [])),
                        "runtime_findings": len(merged.get("runtime_findings", [])),
                        "violations": len(merged.get("violations", [])),
                        "patches": len(merged.get("patches", [])),
                    },
                    "warnings": merged.get("warnings", []),
                }

        report = self._to_report(merged)  # type: ignore[arg-type]
        yield {
            "event": "audit_complete",
            "audit_id": state["audit_id"],
            "report": report.model_dump(mode="json"),
        }
