import test from "node:test";
import assert from "node:assert/strict";
import {
  computeFallbackPositions,
  getBoardBounds,
  getFlowNodes,
  resolveNodePositions
} from "../assets/model-board.mjs";

function asset(id, kind, parentId, extra) {
  return Object.assign({
    id: id,
    kind: kind,
    code: id,
    name: id,
    parent_id: parentId,
    status: "active",
    is_line_entry: false,
    layout_x: null,
    layout_y: null
  }, extra || {});
}

test("fallback places nodes downstream from explicit entry in left-to-right order", function () {
  const assets = [
    asset("ST-01", "station", "LINE-01", { is_line_entry: true }),
    asset("BUF-01", "buffer", "LINE-01"),
    asset("ST-02", "station", "LINE-01"),
    asset("BUF-02", "buffer", "LINE-01"),
    asset("ST-03", "station", "LINE-01")
  ];
  const links = [
    { source_asset_id: "ST-01", target_asset_id: "BUF-01" },
    { source_asset_id: "BUF-01", target_asset_id: "ST-02" },
    { source_asset_id: "ST-02", target_asset_id: "BUF-02" },
    { source_asset_id: "BUF-02", target_asset_id: "ST-03" }
  ];
  const positions = computeFallbackPositions(assets, links);
  assert.ok(positions.get("ST-01").x < positions.get("BUF-01").x);
  assert.ok(positions.get("BUF-01").x < positions.get("ST-02").x);
  assert.ok(positions.get("ST-02").x < positions.get("BUF-02").x);
  assert.ok(positions.get("BUF-02").x < positions.get("ST-03").x);
});

test("fallback is deterministic for cycles, self links and isolated nodes", function () {
  const assets = [
    asset("ST-B", "station", "LINE", { is_line_entry: true }),
    asset("ST-A", "station", "LINE"),
    asset("BUF-A", "buffer", "LINE"),
    asset("ST-Z", "station", "LINE")
  ];
  const links = [
    { source_asset_id: "ST-B", target_asset_id: "BUF-A" },
    { source_asset_id: "BUF-A", target_asset_id: "ST-A" },
    { source_asset_id: "ST-A", target_asset_id: "ST-B" },
    { source_asset_id: "ST-A", target_asset_id: "ST-A" }
  ];
  const first = computeFallbackPositions(assets, links);
  const second = computeFallbackPositions(assets.slice().reverse(), links.slice().reverse());
  assert.deepEqual(Array.from(first.entries()), Array.from(second.entries()));
  assert.ok(first.has("ST-Z"));
});


test("multiple entry nodes use bounded rows and the next layer never overlaps them", function () {
  const assets = [];
  const links = [];
  for (let index = 0; index < 12; index += 1) {
    const id = "ST-" + String(index).padStart(2, "0");
    assets.push(asset(id, "station", "LINE", { is_line_entry: true }));
    links.push({ source_asset_id: id, target_asset_id: "BUF-NEXT" });
  }
  assets.push(asset("BUF-NEXT", "buffer", "LINE"));
  const positions = computeFallbackPositions(assets, links);
  const entryPositions = assets
    .filter(function (node) { return node.kind === "station"; })
    .map(function (node) { return positions.get(node.id); });
  const coordinateKeys = entryPositions.map(function (pos) { return pos.x + ":" + pos.y; });
  assert.equal(new Set(coordinateKeys).size, entryPositions.length);
  assert.ok(
    positions.get("BUF-NEXT").x > Math.max.apply(null, entryPositions.map(function (pos) { return pos.x; }))
  );
  assert.ok(new Set(entryPositions.map(function (pos) { return pos.y; })).size <= 6);
});

test("overlapping stored template coordinates are separated into distinct lanes", function () {
  const assets = [];
  const links = [];
  for (let index = 1; index <= 8; index += 1) {
    const stationId = "ST-" + String(index).padStart(2, "0");
    assets.push(asset(stationId, "station", "LINE-01", {
      is_line_entry: index === 1,
      layout_x: 160 + (index - 1) * 220,
      layout_y: 240
    }));
    if (index < 8) {
      const bufferId = "BUF-" + String(index).padStart(2, "0");
      assets.push(asset(bufferId, "buffer", "LINE-01", {
        layout_x: 160 + (index - 1) * 220 + 110,
        layout_y: 240
      }));
      links.push(
        { source_asset_id: stationId, target_asset_id: bufferId },
        { source_asset_id: bufferId, target_asset_id: "ST-" + String(index + 1).padStart(2, "0") }
      );
    }
  }

  const positions = resolveNodePositions(assets, links);
  const dimensions = {
    station: { width: 188, height: 116 },
    buffer: { width: 150, height: 82 }
  };
  const nodes = getFlowNodes(assets);

  for (let leftIndex = 0; leftIndex < nodes.length; leftIndex += 1) {
    for (let rightIndex = leftIndex + 1; rightIndex < nodes.length; rightIndex += 1) {
      const left = nodes[leftIndex];
      const right = nodes[rightIndex];
      const leftPosition = positions.get(left.id);
      const rightPosition = positions.get(right.id);
      const leftSize = dimensions[left.kind];
      const rightSize = dimensions[right.kind];
      const overlaps =
        Math.abs(leftPosition.x - rightPosition.x) <
          (leftSize.width + rightSize.width) / 2 + 24 &&
        Math.abs(leftPosition.y - rightPosition.y) <
          (leftSize.height + rightSize.height) / 2 + 24;
      assert.equal(overlaps, false, left.code + " overlaps " + right.code);
    }
  }

  assert.equal(positions.get("ST-01").y, 240);
  assert.equal(positions.get("BUF-01").y, 380);
  assert.equal(positions.get("BUF-01").stored, true);
  assert.equal(positions.get("BUF-01").layoutAdjusted, true);
  assert.equal(positions.get("ST-02").y, 240);
});

test("stored coordinates override fallback coordinates independently for each node", function () {
  const assets = [
    asset("ST-01", "station", "LINE", {
      is_line_entry: true,
      layout_x: 510,
      layout_y: 330
    }),
    asset("BUF-01", "buffer", "LINE")
  ];
  const positions = resolveNodePositions(assets, [
    { source_asset_id: "ST-01", target_asset_id: "BUF-01" }
  ]);
  assert.deepEqual(positions.get("ST-01"), { x: 510, y: 330, stored: true });
  assert.equal(positions.get("BUF-01").stored, false);
});

test("non-flow assets and archived nodes are excluded from board topology", function () {
  const assets = [
    asset("ST-01", "station", "LINE"),
    asset("M-01", "machine", "ST-01"),
    asset("BUF-01", "buffer", "LINE", { status: "archived" })
  ];
  assert.deepEqual(getFlowNodes(assets).map(function (node) { return node.id; }), ["ST-01"]);
});

test("empty models receive a stable minimum viewport", function () {
  assert.deepEqual(getBoardBounds([], new Map()), {
    x: 0,
    y: 0,
    width: 920,
    height: 480
  });
});

test("fallback handles the documented 5,000-asset model limit without recursion", function () {
  const lineId = "LINE-01";
  const assets = [asset(lineId, "production_line", null)];
  const links = [];
  for (let index = 0; index < 4999; index += 1) {
    const id = "NODE-" + String(index).padStart(4, "0");
    assets.push(asset(id, index % 2 ? "buffer" : "station", lineId, {
      is_line_entry: index === 0
    }));
    if (index > 0) {
      links.push({
        source_asset_id: "NODE-" + String(index - 1).padStart(4, "0"),
        target_asset_id: id
      });
    }
  }
  const positions = computeFallbackPositions(assets, links);
  assert.equal(positions.size, 4999);
  assert.ok(positions.get("NODE-0000").x < positions.get("NODE-4998").x);
});
