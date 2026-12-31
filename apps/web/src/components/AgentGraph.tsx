"use client";

import { useMemo } from "react";
import { Background, Controls, Edge, Node, Position, ReactFlow } from "@xyflow/react";
import type { StreamNodeCounts } from "@/lib/types";

export type NodeStageStatus = "idle" | "running" | "done" | "error";

export interface AgentPipelineStatus {
  parse_policy: NodeStageStatus;
  ast_inspector: NodeStageStatus;
  runtime_sniffer: NodeStageStatus;
  judge_drift: NodeStageStatus;
  generate_patches: NodeStageStatus;
}

interface AgentGraphProps {
  statuses: AgentPipelineStatus;
  counts: StreamNodeCounts;
}

function statusColors(status: NodeStageStatus): { border: string; bg: string; badge: string; text: string } {
  switch (status) {
    case "running":
      return {
        border: "#22d3ee",
        bg: "#083344",
        badge: "RUNNING",
        text: "#67e8f9",
      };
    case "done":
      return {
        border: "#10b981",
        bg: "#052e22",
        badge: "COMPLETE",
        text: "#6ee7b7",
      };
    case "error":
      return {
        border: "#f43f5e",
        bg: "#3b0a18",
        badge: "FAILED",
        text: "#fda4af",
      };
    default:
      return {
        border: "#3f3f46",
        bg: "#18181b",
        badge: "IDLE",
        text: "#a1a1aa",
      };
  }
}

export function AgentGraph({ statuses, counts }: AgentGraphProps) {
  const nodes: Node[] = useMemo(() => {
    const specs: Array<{
      id: string;
      title: string;
      subtitle: string;
      metric: string;
      status: NodeStageStatus;
      x: number;
      y: number;
    }> = [
      {
        id: "parse_policy",
        title: "Agent 1: PolicyParser",
        subtitle: "Legal Claim Extractor",
        metric: `${counts.obligations} obligations`,
        status: statuses.parse_policy,
        x: 20,
        y: 95,
      },
      {
        id: "ast_inspector",
        title: "Agent 2: Tree-sitter AST",
        subtitle: "Static Code Inspector",
        metric: `${counts.code_findings} code hits`,
        status: statuses.ast_inspector,
        x: 290,
        y: 20,
      },
      {
        id: "runtime_sniffer",
        title: "Agent 3: Playwright",
        subtitle: "Live Browser Sniffer",
        metric: `${counts.runtime_findings} runtime signals`,
        status: statuses.runtime_sniffer,
        x: 290,
        y: 170,
      },
      {
        id: "judge_drift",
        title: "Agent 4: Drift Judge",
        subtitle: "LangGraph Cross-Verifier",
        metric: `${counts.violations} violations`,
        status: statuses.judge_drift,
        x: 560,
        y: 95,
      },
      {
        id: "generate_patches",
        title: "Agent 5: Remediator",
        subtitle: "Unified Diff & PR Engine",
        metric: `${counts.patches} patches`,
        status: statuses.generate_patches,
        x: 820,
        y: 95,
      },
    ];

    return specs.map((item) => {
      const style = statusColors(item.status);
      return {
        id: item.id,
        position: { x: item.x, y: item.y },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        draggable: false,
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold tracking-wide text-zinc-100">{item.title}</span>
                <span
                  className="rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wider"
                  style={{ color: style.text, border: `1px solid ${style.border}` }}
                >
                  {style.badge}
                </span>
              </div>
              <div className="mt-0.5 text-[10px] text-zinc-400">{item.subtitle}</div>
              <div className="mt-1.5 font-mono text-[11px] font-medium" style={{ color: style.text }}>
                {item.metric}
              </div>
            </div>
          ),
        },
        style: {
          width: 225,
          borderRadius: 12,
          padding: 10,
          background: style.bg,
          border: `1.5px solid ${style.border}`,
          boxShadow: item.status === "running" ? `0 0 18px ${style.border}55` : "none",
        },
      };
    });
  }, [statuses, counts]);

  const edges: Edge[] = useMemo(() => {
    const mkEdge = (id: string, source: string, target: string, active: boolean): Edge => ({
      id,
      source,
      target,
      animated: active,
      style: {
        stroke: active ? "#22d3ee" : "#52525b",
        strokeWidth: active ? 2.2 : 1.5,
      },
    });
    return [
      mkEdge("e1-2", "parse_policy", "ast_inspector", statuses.ast_inspector === "running"),
      mkEdge("e1-3", "parse_policy", "runtime_sniffer", statuses.runtime_sniffer === "running"),
      mkEdge("e2-4", "ast_inspector", "judge_drift", statuses.judge_drift === "running"),
      mkEdge("e3-4", "runtime_sniffer", "judge_drift", statuses.judge_drift === "running"),
      mkEdge("e4-5", "judge_drift", "generate_patches", statuses.generate_patches === "running"),
    ];
  }, [statuses]);

  return (
    <div className="h-[290px] w-full overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950/90">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ padding: 0.16 }}
        zoomOnScroll={false}
        preventScrolling={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#27272a" gap={20} size={1} />
        <Controls className="!border-zinc-800 !bg-zinc-900 !text-zinc-200" showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
