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

function flowNodeSize(node, dimensions) {
  return node.kind === "buffer"
    ? { width: dimensions.bufferWidth, height: dimensions.bufferHeight }
    : { width: dimensions.stationWidth, height: dimensions.stationHeight };
}

function overlapsWithGap(leftNode, leftPosition, rightNode, rightPosition, dimensions, gap) {
  const leftSize = flowNodeSize(leftNode, dimensions);
  const rightSize = flowNodeSize(rightNode, dimensions);
  return (
    Math.abs(leftPosition.x - rightPosition.x) <
      (leftSize.width + rightSize.width) / 2 + gap &&
    Math.abs(leftPosition.y - rightPosition.y) <
      (leftSize.height + rightSize.height) / 2 + gap
  );
}

function positionCellKey(column, row) {
  return column + ":" + row;
}

function findPositionCollision(node, position, cells, cellWidth, cellHeight, dimensions, gap) {
  const column = Math.floor(position.x / cellWidth);
  const row = Math.floor(position.y / cellHeight);
  for (let columnOffset = -1; columnOffset <= 1; columnOffset += 1) {
    for (let rowOffset = -1; rowOffset <= 1; rowOffset += 1) {
      const bucket = cells.get(positionCellKey(column + columnOffset, row + rowOffset)) || [];
      for (const placed of bucket) {
        if (overlapsWithGap(node, position, placed.node, placed.position, dimensions, gap)) {
          return true;
        }
      }
    }
  }
  return false;
}

function registerPosition(node, position, cells, cellWidth, cellHeight) {
  const column = Math.floor(position.x / cellWidth);
  const row = Math.floor(position.y / cellHeight);
  const key = positionCellKey(column, row);
  if (!cells.has(key)) cells.set(key, []);
  cells.get(key).push({ node: node, position: position });
}

export function resolveNodePositions(assets, links, options) {
  const settings = Object.assign(
    {
      stationWidth: 188,
      stationHeight: 116,
      bufferWidth: 150,
      bufferHeight: 82,
      nodeGap: 24
    },
    options || {}
  );
  const fallback = computeFallbackPositions(assets, links, settings);
  const candidates = new Map();
  const orderedNodes = getFlowNodes(assets).slice();

  orderedNodes.forEach(function (node) {
    const id = String(node.id);
    const hasStoredPosition =
      Number.isFinite(node.layout_x) && Number.isFinite(node.layout_y);
    candidates.set(
      id,
      hasStoredPosition
        ? { x: node.layout_x, y: node.layout_y, stored: true }
        : Object.assign({}, fallback.get(id), { stored: false })
    );
  });

  // Process nodes in their intended horizontal order. A small spatial grid keeps
  // collision checks bounded even when a model contains thousands of nodes.
  orderedNodes.sort(function (left, right) {
    const leftPosition = candidates.get(String(left.id));
    const rightPosition = candidates.get(String(right.id));
    return (
      leftPosition.x - rightPosition.x ||
      leftPosition.y - rightPosition.y ||
      compareCode(left, right)
    );
  });

  const cellWidth = Math.max(settings.stationWidth, settings.bufferWidth) + settings.nodeGap;
  const cellHeight = Math.max(settings.stationHeight, settings.bufferHeight) + settings.nodeGap;
  const verticalStep = cellHeight;
  const horizontalStep = cellWidth;
  const cells = new Map();
  const positions = new Map();

  orderedNodes.forEach(function (node) {
    const id = String(node.id);
    const original = candidates.get(id);
    let position = { x: original.x, y: original.y, stored: original.stored };
    let adjusted = false;

    if (findPositionCollision(
      node, position, cells, cellWidth, cellHeight, settings, settings.nodeGap
    )) {
      let available = null;

      // Prefer a vertical lane first. This keeps the production path readable:
      // stations remain on the main lane and colliding intermediate buffers move
      // to a parallel lane instead of being hidden behind station cards.
      for (let ring = 1; ring <= orderedNodes.length && !available; ring += 1) {
        const dx = horizontalStep * ring;
        const dy = verticalStep * ring;
        const offsets = [
          { x: 0, y: dy },
          { x: 0, y: -dy },
          { x: dx, y: 0 },
          { x: -dx, y: 0 },
          { x: dx, y: dy },
          { x: -dx, y: dy },
          { x: dx, y: -dy },
          { x: -dx, y: -dy }
        ];
        for (const offset of offsets) {
          const candidate = { x: original.x + offset.x, y: original.y + offset.y };
          if (!findPositionCollision(
            node, candidate, cells, cellWidth, cellHeight, settings, settings.nodeGap
          )) {
            available = candidate;
            break;
          }
        }
      }

      // A finite model always has an available point outside the occupied area.
      // Keep a deterministic last-resort placement rather than returning overlap.
      if (!available) {
        available = {
          x: original.x + horizontalStep * (orderedNodes.length + 1),
          y: original.y + verticalStep * (orderedNodes.length + 1)
        };
      }
      position = {
        x: available.x,
        y: available.y,
        stored: original.stored,
        layoutAdjusted: true
      };
      adjusted = true;
    }

    positions.set(id, position);
    registerPosition(node, position, cells, cellWidth, cellHeight);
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
