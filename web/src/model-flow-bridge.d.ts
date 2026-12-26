export {};

declare global {
  interface IDTPModelBoardNode {
    id: string;
    kind: "station" | "buffer";
    code: string;
    name: string;
    position: { x: number; y: number };
    width: number;
    height: number;
    machineCount: number;
    bufferCapacity: number | null;
    isLineEntry: boolean;
  }

  interface IDTPModelBoardSnapshot {
    lineId: string | null;
    nodes: IDTPModelBoardNode[];
    edges: Array<{ id: string; source: string; target: string }>;
    editable: boolean;
    selectedAssetId: string | null;
    language: "ar" | "en";
  }

  interface Window {
    IDTPModelBoard?: {
      getSnapshot: () => IDTPModelBoardSnapshot | null;
      selectAsset: (assetId: string) => boolean;
      updatePosition: (assetId: string, x: number, y: number) => boolean;
    };
  }
}
