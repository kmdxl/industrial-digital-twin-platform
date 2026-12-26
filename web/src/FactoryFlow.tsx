import { memo, useCallback, useEffect, useMemo, useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type EdgeChangeset,
  type Node,
  type NodeChangeset,
  type NodeProps,
  type NodeTypes
} from "@xyflow/react";

type AssetFlowData = {
  kind: "station" | "buffer";
  code: string;
  name: string;
  machineCount: number;
  bufferCapacity: number | null;
  isLineEntry: boolean;
  language: "ar" | "en";
};

type AssetFlowNode = Node<AssetFlowData, "factoryAsset">;

const AssetNode = memo(function AssetNode({ data, selected }: NodeProps<AssetFlowNode>) {
  const isBuffer = data.kind === "buffer";
  const ar = data.language === "ar";
  const kindLabel = ar
    ? (isBuffer ? "مخزن وسيط" : "محطة إنتاج")
    : (isBuffer ? "BUFFER" : "STATION");
  const detail = isBuffer
    ? (data.bufferCapacity == null
        ? (ar ? "السعة غير محددة" : "Capacity not set")
        : (ar ? `السعة ${data.bufferCapacity}` : `Capacity ${data.bufferCapacity}`))
    : (ar ? `${data.machineCount} آلة نشطة` : `${data.machineCount} active machines`);

  return (
    <article className={`asset-flow-node ${isBuffer ? "is-buffer" : "is-station"} ${selected ? "is-selected" : ""}`} dir={ar ? "rtl" : "ltr"}>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <div className="asset-flow-heading">
        <span className="asset-flow-kind">{kindLabel}</span>
        <span className="asset-flow-status" aria-hidden="true" />
      </div>
      <strong className="asset-flow-code">{data.code}</strong>
      <span className="asset-flow-name" title={data.name}>{data.name}</span>
      <div className="asset-flow-footer">
        <span>{detail}</span>
        {data.isLineEntry ? <span className="asset-flow-entry">{ar ? "مدخل الخط" : "LINE ENTRY"}</span> : null}
      </div>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </article>
  );
});

const nodeTypes: NodeTypes = { factoryAsset: AssetNode };

function FitOnLayout({ lineId, nodeCount }: { lineId: string; nodeCount: number }) {
  const { fitView } = useReactFlow();

  useEffect(() => {
    if (!nodeCount) return;
    const element = document.getElementById("react-flow-root");
    if (!element) return;
    let hasFitted = false;
    const observer = new ResizeObserver(() => {
      if (hasFitted || element.clientWidth < 1 || element.clientHeight < 1) return;
      hasFitted = true;
      void fitView({ padding: 28, duration: 180 });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [fitView, lineId, nodeCount]);

  return null;
}

export function FactoryFlow() {
  const [nodes, setNodes] = useState<AssetFlowNode[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [editable, setEditable] = useState(false);
  const [language, setLanguage] = useState<"ar" | "en">("ar");
  const [lineId, setLineId] = useState("");
  const [loadFailed, setLoadFailed] = useState(false);

  const onNodesChange = useCallback((changes: NodeChangeset<AssetFlowNode>) => {
    setNodes(current => changes.applyTo(current));
  }, []);

  const onEdgesChange = useCallback((changes: EdgeChangeset<Edge>) => {
    setEdges(current => changes.applyTo(current));
  }, []);

  const onNodeClick = useCallback((_event: ReactMouseEvent, node: AssetFlowNode) => {
    window.IDTPModelBoard?.selectAsset(node.id);
  }, []);

  const onNodeDragStop = useCallback((_event: MouseEvent | TouchEvent, node: AssetFlowNode) => {
    const updated = window.IDTPModelBoard?.updatePosition(
      node.id,
      node.position.x,
      node.position.y
    );
    if (updated !== true) {
      const snapshot = window.IDTPModelBoard?.getSnapshot();
      if (snapshot) {
        setNodes(snapshot.nodes.map(item => ({
          id: item.id,
          type: "factoryAsset" as const,
          position: item.position,
          width: item.width,
          height: item.height,
          draggable: snapshot.editable,
          connectable: false,
          deletable: false,
          selected: item.id === snapshot.selectedAssetId,
          data: {
            kind: item.kind,
            code: item.code,
            name: item.name,
            machineCount: item.machineCount,
            bufferCapacity: item.bufferCapacity,
            isLineEntry: item.isLineEntry,
            language: snapshot.language
          }
        })));
      }
    }
  }, []);

  useEffect(() => {
    const sync = () => {
      const snapshot = window.IDTPModelBoard?.getSnapshot();
      if (!snapshot) {
        setLoadFailed(true);
        return;
      }

      setLoadFailed(false);
      setEditable(snapshot.editable);
      setLanguage(snapshot.language);
      setLineId(snapshot.lineId || "");
      setNodes(snapshot.nodes.map(item => ({
        id: item.id,
        type: "factoryAsset" as const,
        position: item.position,
        width: item.width,
        height: item.height,
        draggable: snapshot.editable,
        connectable: false,
        deletable: false,
        selected: item.id === snapshot.selectedAssetId,
        data: {
          kind: item.kind,
          code: item.code,
          name: item.name,
          machineCount: item.machineCount,
          bufferCapacity: item.bufferCapacity,
          isLineEntry: item.isLineEntry,
          language: snapshot.language
        }
      })));
      setEdges(snapshot.edges.map(item => ({
        id: item.id,
        source: item.source,
        target: item.target,
        type: "smoothstep",
        selectable: false,
        deletable: false,
        markerEnd: { type: MarkerType.ArrowClosed, color: "#8dbb7d" },
        style: { stroke: "#789889", strokeWidth: 1.8 }
      })));
    };

    window.addEventListener("idtp:model-board-updated", sync);
    sync();
    return () => window.removeEventListener("idtp:model-board-updated", sync);
  }, []);

  const emptyText = useMemo(() => language === "ar"
    ? (loadFailed ? "تعذر قراءة بيانات النموذج." : "لا توجد عناصر في خط الإنتاج المحدد.")
    : (loadFailed ? "The model state is unavailable." : "No assets in the selected production line."),
  [language, loadFailed]);

  return (
    <div className="factory-flow-shell">
      {!nodes.length ? <div className="factory-flow-empty">{emptyText}</div> : null}
      <ReactFlowProvider>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          nodeOrigin={[0.5, 0.5]}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onNodeClick={onNodeClick}
          onNodeDragStop={onNodeDragStop}
          nodesDraggable={editable}
          nodesConnectable={false}
          nodesDeletable={false}
          edgesReconnectable={false}
          deleteKeyCode={null}
          fitView
          fitViewOptions={{ padding: 28 }}
          forceColorMode="dark"
          minZoom={0.25}
          maxZoom={1.8}
          panOnScroll
          zoomOnScroll={false}
          proOptions={{ hideAttribution: false }}
        >
          <FitOnLayout lineId={lineId} nodeCount={nodes.length} />
          <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#29483c" />
          <Controls showInteractive={false} position="bottom-left" />
          <MiniMap pannable zoomable position="bottom-right" nodeColor={node => node.className?.includes("is-buffer") ? "#b8a06a" : "#6aa2dc"} maskColor="rgba(4, 13, 11, .72)" />
        </ReactFlow>
      </ReactFlowProvider>
    </div>
  );
}