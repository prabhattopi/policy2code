"use client";

import { useEffect, useMemo } from "react";
import {
  Background,
  Controls,
  Edge,
  Handle,
  Node,
  NodeProps,
  Position,
  ReactFlow,
  useNodesState,
} from "@xyflow/react";
import type { StreamNodeCounts } from "@/lib/types";

export type NodeStageStatus = "idle" | "running" | "done" | "error";

export interface AgentPipelineStatus {
  parse_policy: NodeStageStatus;
  ast_inspector: NodeStageStatus;
  runtime_sniffer: NodeStageStatus;
  judge_drift: NodeStageStatus;
  generate_patches: NodeStageStatus;
}

interface AgentNodeData extends Record<string, unknown> {
  title: string;
  subtitle: string;
  metric: string;
  status: NodeStageStatus;
}

type AgentFlowNode = Node<AgentNodeData, "agentNode">;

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

function AgentNodeCard({ data }: NodeProps<AgentFlowNode>) {
  const style = statusColors(data.status);
  return (
    <div
      className="w-[225px] rounded-xl p-2.5 text-left transition-colors"
      style={{
        background: style.bg,
        border: `1.5px solid ${style.border}`,
        boxShadow: data.status === "running" ? `0 0 18px ${style.border}55` : "none",
      }}
    >
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-zinc-900 !bg-zinc-400" />
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold tracking-wide text-zinc-100">{data.title}</span>
        <span
          className="rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wider"
          style={{ color: style.text, border: `1px solid ${style.border}` }}
        >
          {style.badge}
        </span>
      </div>
      <div className="mt-0.5 text-[10px] text-zinc-400">{data.subtitle}</div>
      <div className="mt-1.5 font-mono text-[11px] font-medium" style={{ color: style.text }}>
        {data.metric}
      </div>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-zinc-900 !bg-zinc-400" />
    </div>
  );
}

const NODE_TYPES = { agentNode: AgentNodeCard };

function buildNodeSpecs(statuses: AgentPipelineStatus, counts: StreamNodeCounts) {
  return [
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
}

const INITIAL_NODES: AgentFlowNode[] = buildNodeSpecs(
  {
    parse_policy: "idle",
    ast_inspector: "idle",
    runtime_sniffer: "idle",
    judge_drift: "idle",
    generate_patches: "idle",
  },
  {
    obligations: 0,
    code_findings: 0,
    runtime_findings: 0,
    violations: 0,
    patches: 0,
  },
).map((item) => ({
  id: item.id,
  type: "agentNode",
  position: { x: item.x, y: item.y },
  draggable: false,
  data: {
    title: item.title,
    subtitle: item.subtitle,
    metric: item.metric,
    status: item.status,
  },
}));

export function AgentGraph({ statuses, counts }: AgentGraphProps) {
  const [nodes, setNodes, onNodesChange] = useNodesState<AgentFlowNode>(INITIAL_NODES);

  useEffect(() => {
    const specsById = new Map(buildNodeSpecs(statuses, counts).map((s) => [s.id, s]));
    setNodes((prev) =>
      prev.map((node) => {
        const spec = specsById.get(node.id);
        if (!spec) return node;
        return {
          ...node,
          data: {
            title: spec.title,
            subtitle: spec.subtitle,
            metric: spec.metric,
            status: spec.status,
          },
        };
      }),
    );
  }, [statuses, counts, setNodes]);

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
        nodeTypes={NODE_TYPES}
        onNodesChange={onNodesChange}
        fitView
        fitViewOptions={{ padding: 0.16 }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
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
