const FLOW_NODE_KINDS = new Set(["station", "buffer"]);

function compareCode(left, right) {
  const a = String(left.code || left.id);
  const b = String(right.code || right.id);
  return a < b ? -1 : a > b ? 1 : 0;
}

export function getFlowNodes(assets) {
  return (assets || [])
    .filter(function (asset) {
      return asset && asset.status === "active" && FLOW_NODE_KINDS.has(asset.kind);
    })
    .slice()
    .sort(compareCode);
}

export function computeFallbackPositions(assets, links, options) {
  const settings = Object.assign(
    { columnSpacing: 260, rowSpacing: 146, marginX: 150, marginY: 118, rowsPerColumn: 6 },
    options || {}
  );
  const nodes = getFlowNodes(assets);
  const byId = new Map(nodes.map(function (node) { return [String(node.id), node]; }));
  const adjacency = new Map(nodes.map(function (node) { return [String(node.id), new Set()]; }));

  (links || []).forEach(function (link) {
    const source = String(link.source_asset_id);
    const target = String(link.target_asset_id);
    if (source !== target && byId.has(source) && byId.has(target)) {
      adjacency.get(source).add(target);
    }
  });

  const depth = new Map();
  const queue = [];
  nodes.filter(function (node) { return node.is_line_entry === true; })
    .sort(compareCode)
    .forEach(function (node) {
      const id = String(node.id);
      if (!depth.has(id)) {
        depth.set(id, 0);
        queue.push(id);
      }
    });

  for (let cursor = 0; cursor < queue.length; cursor += 1) {
    const source = queue[cursor];
    const neighbors = Array.from(adjacency.get(source) || []);
    neighbors.sort(function (left, right) {
      return compareCode(byId.get(left), byId.get(right));
    });
    neighbors.forEach(function (target) {
      if (!depth.has(target)) {
        depth.set(target, depth.get(source) + 1);
        queue.push(target);
      }
    });
  }

  const unreachable = nodes.filter(function (node) {
    return !depth.has(String(node.id));
  }).sort(compareCode);
  let maximumDepth = depth.size ? Math.max.apply(null, Array.from(depth.values())) : -1;
  unreachable.forEach(function (node, index) {
    depth.set(
      String(node.id),
      maximumDepth + 1 + Math.floor(index / settings.rowsPerColumn)
    );
  });

  const rowsByDepth = new Map();
  nodes.forEach(function (node) {
    const id = String(node.id);
    const layer = depth.get(id) || 0;
    if (!rowsByDepth.has(layer)) rowsByDepth.set(layer, []);
    rowsByDepth.get(layer).push(node);
  });

  const positions = new Map();
  let nextColumn = 0;
  Array.from(rowsByDepth.keys()).sort(function (a, b) { return a - b; })
    .forEach(function (layer) {
      const items = rowsByDepth.get(layer).slice().sort(compareCode);
      items.forEach(function (node, index) {
        const columnOffset = Math.floor(index / settings.rowsPerColumn);
        const row = index % settings.rowsPerColumn;
        positions.set(String(node.id), {
          x: settings.marginX + (nextColumn + columnOffset) * settings.columnSpacing,
          y: settings.marginY + row * settings.rowSpacing
        });
      });
      nextColumn += Math.max(1, Math.ceil(items.length / settings.rowsPerColumn));
    });

  return positions;
}

export function resolveNodePositions(assets, links, options) {
  const fallback = computeFallbackPositions(assets, links, options);
  const positions = new Map();
  getFlowNodes(assets).forEach(function (node) {
    const id = String(node.id);
    const hasStoredPosition =
      Number.isFinite(node.layout_x) && Number.isFinite(node.layout_y);
    positions.set(
      id,
      hasStoredPosition
        ? { x: node.layout_x, y: node.layout_y, stored: true }
        : Object.assign({}, fallback.get(id), { stored: false })
    );
  });
  return positions;
}

export function getBoardBounds(assets, positions, dimensions) {
  const size = Object.assign(
    { stationWidth: 188, stationHeight: 116, bufferWidth: 150, bufferHeight: 82, padding: 90 },
    dimensions || {}
  );
  const nodes = getFlowNodes(assets);
  if (!nodes.length) return { x: 0, y: 0, width: 920, height: 480 };

  const edges = nodes.map(function (node) {
    const pos = positions.get(String(node.id));
    const width = node.kind === "buffer" ? size.bufferWidth : size.stationWidth;
    const height = node.kind === "buffer" ? size.bufferHeight : size.stationHeight;
    return {
      left: pos.x - width / 2,
      right: pos.x + width / 2,
      top: pos.y - height / 2,
      bottom: pos.y + height / 2
    };
  });
  const minX = Math.min.apply(null, edges.map(function (edge) { return edge.left; })) - size.padding;
  const maxX = Math.max.apply(null, edges.map(function (edge) { return edge.right; })) + size.padding;
  const minY = Math.min.apply(null, edges.map(function (edge) { return edge.top; })) - size.padding;
  const maxY = Math.max.apply(null, edges.map(function (edge) { return edge.bottom; })) + size.padding;
  return {
    x: minX,
    y: minY,
    width: Math.max(640, maxX - minX),
    height: Math.max(380, maxY - minY)
  };
}
