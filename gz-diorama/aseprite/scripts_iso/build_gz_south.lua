-- build_gz_south.lua — Guangzhou New Central Axis (South & Pearl River Landmarks)
--
-- Crafts the 9 iconic Pearl River, bridge, cultural waterfront & southern Guangzhou
-- New Central Axis landmarks for the Year-End Tribute Afterbloom Paper Diorama:
--   1. gz_opera_house   (128x88,  anchor  64,80)  — Zaha Hadid twin faceted river pebbles
--   2. gd_museum        (128x88,  anchor  64,80)  — Cantilevered lacquered openwork treasure box
--   3. haixinsha        (224x112, anchor 112,102) — Ship-shaped island + 4 towering LED sails
--   4. gz_bridge        (128x96,  anchor  64,84)  — Classic western Pearl River concrete arch bridge
--   5. haixin_bridge    (176x112, anchor  88,98)  — Sweeping white curved skewed-arch footbridge
--   6. liede_bridge     (176x144, anchor  88,128) — Iconic "Pearl River Clam Shell" cable-stayed bridge
--   7. canton_tower     (128x240, anchor  64,232) — 600m twisted steel hyperboloid & rainbow Year-End LEDs
--   8. gz_art_museum    (128x88,  anchor  64,80)  — Blooming kapok flower in reflecting pool
--   9. party_pier       (144x88,  anchor  72,78)  — Red-brick malt silos, brewery lofts & riverside lights

local here = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
local G = dofile(app.fs.joinPath(here, "gz_lib.lua"))
local _, C = G.init()

-- ============================================================================
-- Local Drawing Helpers (Occluding-Safe Emit + Crisp Faceted/Curved Primitives)
-- ============================================================================

-- Horizontally centered footprint origin:
--   * Footprint center (spanU/2, spanV/2) aligns horizontally to anchorX (W/2).
--   * Footprint South tip (spanU, spanV) aligns vertically to anchorY.
local function centeredOrigin(ax, ay, spanU, spanV)
  local ox = ax - math.floor((spanU - spanV) / 2)
  local oy = ay - math.floor((spanU + spanV) / 2)
  return ox, oy
end

-- Occlusion-safe pixel write: always clears stale emit pixels behind foreground surfaces
-- unless an explicit emitCol is provided for the new pixel.
local function putPx(triple, sx, sy, col, normCol, emitCol)
  if col == nil then return end
  sx, sy = math.floor(sx + 0.5), math.floor(sy + 0.5)
  G.px(triple.day, sx, sy, col)
  if normCol ~= nil then
    G.px(triple.norm, sx, sy, normCol)
  end
  if emitCol ~= nil then
    G.px(triple.emit, sx, sy, emitCol)
  else
    G.px(triple.emit, sx, sy, G.TRANSPARENT)
  end
end

-- Emit-only painter (only writes on already-opaque non-ink pixels)
local function putEmitOnly(triple, sx, sy, emitCol)
  if not emitCol then return end
  sx, sy = math.floor(sx + 0.5), math.floor(sy + 0.5)
  local dc = G.getPx(triple.day, sx, sy)
  if G.isOpaque(dc) and dc ~= C.ink and dc ~= C.ink_deep then
    G.px(triple.emit, sx, sy, emitCol)
  end
end

-- Crisp integer Bresenham line with optional thickness (1 or 2) and occlusion-safe emit
local function drawStroke(triple, x0, y0, x1, y1, col, normCol, emitCol, thick)
  x0, y0 = math.floor(x0 + 0.5), math.floor(y0 + 0.5)
  x1, y1 = math.floor(x1 + 0.5), math.floor(y1 + 0.5)
  thick = thick or 1
  local dx = math.abs(x1 - x0)
  local sx = x0 < x1 and 1 or -1
  local dy = -math.abs(y1 - y0)
  local sy = y0 < y1 and 1 or -1
  local err = dx + dy
  while true do
    putPx(triple, x0, y0, col, normCol, emitCol)
    if thick >= 2 then
      putPx(triple, x0 + 1, y0, col, normCol, emitCol)
      putPx(triple, x0, y0 + 1, col, normCol, emitCol)
    end
    if thick >= 3 then
      putPx(triple, x0 - 1, y0, col, normCol, emitCol)
      putPx(triple, x0, y0 - 1, col, normCol, emitCol)
    end
    if x0 == x1 and y0 == y1 then break end
    local e2 = 2 * err
    if e2 >= dy then err = err + dy; x0 = x0 + sx end
    if e2 <= dx then err = err + dx; y0 = y0 + sy end
  end
end

-- Scanline triangle rasterizer with optional shader(x, y) -> col, normCol, emitCol
local function fillTri(triple, x0, y0, x1, y1, x2, y2, col, normCol, emitCol, shader)
  local minX = math.max(0, math.floor(math.min(x0, x1, x2)))
  local maxX = math.min(triple.w - 1, math.ceil(math.max(x0, x1, x2)))
  local minY = math.max(0, math.floor(math.min(y0, y1, y2)))
  local maxY = math.min(triple.h - 1, math.ceil(math.max(y0, y1, y2)))
  local denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
  if math.abs(denom) < 1e-4 then return end
  for py = minY, maxY do
    for px = minX, maxX do
      local w0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / denom
      local w1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / denom
      local w2 = 1.0 - w0 - w1
      if w0 >= -0.002 and w1 >= -0.002 and w2 >= -0.002 then
        if shader then
          local sc, sn, se = shader(px, py, w0, w1, w2)
          if sc then putPx(triple, px, py, sc, sn or normCol, se) end
        else
          putPx(triple, px, py, col, normCol, emitCol)
        end
      end
    end
  end
end

-- Convex polygon fan fill (pts = { {x,y}, ... })
local function fillPoly(triple, pts, col, normCol, emitCol, shader)
  if #pts < 3 then return end
  for i = 2, #pts - 1 do
    fillTri(triple,
      pts[1][1], pts[1][2],
      pts[i][1], pts[i][2],
      pts[i + 1][1], pts[i + 1][2],
      col, normCol, emitCol, shader)
  end
end

-- 3D isometric polygon helper: converts {u,v,z} vertices to 2D and fills
local function fillIsoPoly(triple, ox, oy, uvzPts, col, normCol, emitCol, shader)
  local pts = {}
  for i, p in ipairs(uvzPts) do
    local sx, sy = G.proj(ox, oy, p[1], p[2], p[3])
    pts[i] = { sx, sy }
  end
  fillPoly(triple, pts, col, normCol, emitCol, shader)
end

-- Stroke a 3D isometric polyline
local function strokeIsoLine(triple, ox, oy, u0, v0, z0, u1, v1, z1, col, normCol, emitCol, thick)
  local x0, y0 = G.proj(ox, oy, u0, v0, z0)
  local x1, y1 = G.proj(ox, oy, u1, v1, z1)
  drawStroke(triple, x0, y0, x1, y1, col, normCol, emitCol, thick)
end

-- Filled 2:1 isometric disc / ellipse with optional shader
local function fillDisc(triple, cx, cy, rx, ry, col, normCol, emitCol, shader)
  local x0, x1 = math.floor(cx - rx - 1), math.ceil(cx + rx + 1)
  local y0, y1 = math.floor(cy - ry - 1), math.ceil(cy + ry + 1)
  for y = y0, y1 do
    for x = x0, x1 do
      local nx = (x - cx) / math.max(rx, 0.5)
      local ny = (y - cy) / math.max(ry, 0.5)
      local r2 = nx * nx + ny * ny
      if r2 <= 1.0 then
        if shader then
          local sc, sn, se = shader(x, y, nx, ny, math.sqrt(r2))
          if sc then putPx(triple, x, y, sc, sn or normCol, se) end
        else
          putPx(triple, x, y, col, normCol, emitCol)
        end
      end
    end
  end
end

-- Occlusion-safe isometric box (replaces stale emit on solid walls & fills 2:1 South chamfer cleanly)
local function cleanBox(triple, ox, oy, u0, v0, u1, v1, z0, z1, opts)
  opts = opts or {}
  local ch = opts.chamfer or 0
  local origSw, origSe, origTop = opts.sw, opts.se, opts.top
  G.box(triple, ox, oy, u0, v0, u1, v1, z0, z1, opts)

  -- Fill the 1px horizontal gaps left by G.box's 2px-step South chamfer loop
  if ch > 0 then
    local chMat = opts.chamferFace or opts.sw or C.stone_light
    local chNorm = G.packNormal(0.0, 0.08, 0.99)
    for i = 0, ch - 1 do
      local u = u1 - ch + i
      local v = v1 - i
      local sx, sy0 = G.proj(ox, oy, u, v, 0)
      for z = z0, z1 do
        local sy = sy0 - z
        local col, emitCol, normCol
        if type(chMat) == "function" then
          col, emitCol, normCol = chMat(i, z - z0, u, v, z, sx + 1, sy)
          normCol = normCol or chNorm
        else
          col, emitCol, normCol = chMat, nil, chNorm
        end
        if col then
          putPx(triple, sx + 1, sy, col, normCol, emitCol)
        end
      end
    end
  end

  -- Strip any leftover emit inside solid non-glowing faces if material was flat color
  if type(origSw) ~= "function" then
    for u = u0 + ch, u1 - ch do
      local sx, sy0 = G.proj(ox, oy, u, v1, 0)
      for z = z0, z1 do G.px(triple.emit, sx, sy0 - z, G.TRANSPARENT) end
    end
  end
  if type(origSe) ~= "function" then
    for v = v0 + ch, v1 - ch do
      local sx, sy0 = G.proj(ox, oy, u1, v, 0)
      for z = z0, z1 do G.px(triple.emit, sx, sy0 - z, G.TRANSPARENT) end
    end
  end
  if type(origTop) ~= "function" then
    for u = u0, u1 do
      for v = v0, v1 do
        local sx, sy = G.proj(ox, oy, u, v, z1)
        G.px(triple.emit, sx, sy, G.TRANSPARENT)
      end
    end
  end
end

-- ============================================================================
-- 1. GUANGZHOU OPERA HOUSE (广州大剧院) — Zaha Hadid Twin Faceted Pebbles
--    Canvas: 128x88, Anchor: (64, 80), Footprint: [4, 3], Grid: [18, 29]
-- ============================================================================
local function buildOperaHouse()
  local W, H = 128, 88
  local ax, ay = 64, 80
  local spanU, spanV = 56, 42
  local ox, oy = centeredOrigin(ax, ay, spanU, spanV)
  local t = G.newTriple(W, H)

  -- 1. Stepped limestone waterfront plaza plinth (with subtle reflecting moat strip)
  cleanBox(t, ox, oy, 0, 0, spanU, spanV, 0, 2, {
    sw = C.stone_mid,
    se = C.stone_shade,
    top = function(uRel, vRel)
      -- Subtle reflecting water strip along north/west edge
      if vRel <= 4 and uRel >= 6 and uRel <= spanU - 6 then
        return (uRel % 5 == 0) and C.water_bright or C.water_sun, nil, G.NORM_TOP
      end
      local checker = ((math.floor(uRel / 6) + math.floor(vRel / 6)) % 2 == 0)
      return checker and C.stone_crown or C.stone_sun, nil, G.NORM_TOP
    end,
    chamfer = 4,
  })

  -- Soft ground contact shadow under the two pebbles
  local cxBig, cyBig = G.proj(ox, oy, 20, 24, 2)
  local cxSml, cySml = G.proj(ox, oy, 41, 14, 2)
  fillDisc(t, cxBig + 1, cyBig + 2, 23, 12, C.stone_mortar, G.NORM_TOP)
  fillDisc(t, cxSml + 1, cySml + 2, 14, 7.5, C.stone_mortar, G.NORM_TOP)

  -- 2. SMALLER PEBBLE (East-North Recital Hall — Pale Warm-White Faceted Granite)
  -- Painted first (further north / back) so the larger black pebble cleanly overlaps in front
  do
    -- Local 3D vertices (u, v, z) of the sculptural pale-ivory faceted pebble (height ~14px)
    local pN  = { 35,  6,  2 }  -- North base
    local pNE = { 49,  7,  2 }  -- East-North base
    local pE  = { 54, 17,  2 }  -- East prow base
    local pSE = { 47, 26,  2 }  -- South-East base
    local pSW = { 34, 24,  2 }  -- South-West base
    local pNW = { 29, 14,  2 }  -- West base

    -- Crisp origami asymmetric ridge (sculptural Zaha Hadid pebble silhouette!)
    local rW  = { 35, 14, 12 }  -- Upper ridge West shoulder
    local rN  = { 42, 11, 15 }  -- Upper ridge Apex (height ~13px above plinth)
    local rE  = { 49, 16, 10 }  -- Upper ridge East fold
    local rS  = { 42, 21, 11 }  -- Upper ridge South prow

    -- Back/Top sunlit pale ivory facets
    fillIsoPoly(t, ox, oy, { pNW, pN, rN, rW }, C.paper_ivory, G.NORM_ROOF_SW)
    fillIsoPoly(t, ox, oy, { pN, pNE, rE, rN }, C.paper_cream, G.NORM_ROOF_SE)
    fillIsoPoly(t, ox, oy, { rW, rN, rE, rS }, C.paper_ivory, G.NORM_TOP)

    -- Sunlit SW faceted wall (warm cream-ivory)
    fillIsoPoly(t, ox, oy, { pNW, pSW, rS, rW }, C.stone_crown, G.NORM_WALL_SW)
    -- Cool SE faceted walls (distinct cooler limestone step)
    fillIsoPoly(t, ox, oy, { pSW, pSE, rS }, C.stone_sun, G.NORM_WALL_SE)
    fillIsoPoly(t, ox, oy, { pSE, pE, rE, rS }, C.stone_mid, G.NORM_WALL_SE)
    fillIsoPoly(t, ox, oy, { pNE, pE, rE }, C.stone_light, G.NORM_ROOF_SE)

    -- Recessed triangular glass crevice on the small white pebble (glowing warm gold at night!)
    local g1 = { 36, 23, 3 }
    local g2 = { 44, 24, 3 }
    local g3 = { 42, 19, 10 }
    fillIsoPoly(t, ox, oy, { g1, g2, g3 }, C.window_glass, G.NORM_WALL_SW, C.emit_gold)
    -- Secondary diagonal glass seam slice
    strokeIsoLine(t, ox, oy, 46, 24, 4, 49, 17, 10, C.glass_tint, G.NORM_WALL_SE, C.emit_orange, 1)
    strokeIsoLine(t, ox, oy, 38, 15, 12, 46, 17, 10, C.glass_tint, G.NORM_TOP, C.emit_core, 1)

    -- Crisp origami ridge highlights & dark crease accents
    strokeIsoLine(t, ox, oy, rW[1], rW[2], rW[3], rN[1], rN[2], rN[3], C.paper_ivory, G.NORM_TOP)
    strokeIsoLine(t, ox, oy, rN[1], rN[2], rN[3], rE[1], rE[2], rE[3], C.stone_crown, G.NORM_TOP)
    strokeIsoLine(t, ox, oy, rW[1], rW[2], rW[3], rS[1], rS[2], rS[3], C.stone_shade, G.NORM_WALL_SW)
    strokeIsoLine(t, ox, oy, rS[1], rS[2], rS[3], rE[1], rE[2], rE[3], C.stone_mortar, G.NORM_WALL_SE)
  end

  -- 3. LARGER MAIN OPERA HALL PEBBLE (West-South — Charcoal Black Granite + Gold Glass Seams)
  do
    local bNW = {  5, 17,  2 }
    local bN  = { 17,  9,  2 }
    local bNE = { 31, 14,  2 }
    local bE  = { 38, 26,  2 }
    local bS  = { 27, 37,  2 }
    local bSW = { 10, 34,  2 }
    local bW  = {  3, 25,  2 }

    -- Sculpted asymmetric double-peaked faceted crown (height ~21px above ground)
    local tW  = { 10, 21, 18 }
    local tN  = { 20, 15, 22 }  -- Highest peak (z=22)
    local tE  = { 30, 21, 19 }
    local tS  = { 22, 29, 17 }
    local tSW = { 13, 29, 13 }  -- Overhanging prow lip

    -- Roof facets (cool granite top catching sky light)
    fillIsoPoly(t, ox, oy, { bNW, bN, tN, tW }, C.steel_dark, G.NORM_ROOF_SW)
    fillIsoPoly(t, ox, oy, { bN, bNE, tE, tN }, C.coal_mid, G.NORM_ROOF_SE)
    fillIsoPoly(t, ox, oy, { tW, tN, tE, tS }, C.steel_dark, G.NORM_TOP, nil, function(px, py)
      -- Subtle triangulated granite panel texture
      local seam = ((px + py * 2) % 9 == 0)
      return seam and C.opera_charcoal or C.steel_dark, G.NORM_TOP, nil
    end)

    -- Sunlit SW granite facets
    fillIsoPoly(t, ox, oy, { bW, bNW, tW }, C.coal_mid, G.NORM_WALL_SW)
    fillIsoPoly(t, ox, oy, { bW, bSW, tSW, tW }, C.opera_charcoal, G.NORM_WALL_SW)
    fillIsoPoly(t, ox, oy, { bSW, bS, tS, tSW }, C.coal_mid, G.NORM_WALL_SW)

    -- Cool shaded SE granite facets
    fillIsoPoly(t, ox, oy, { bS, bE, tE, tS }, C.coal_deep, G.NORM_WALL_SE)
    fillIsoPoly(t, ox, oy, { bNE, bE, tE }, C.opera_charcoal, G.NORM_WALL_SE)

    -- Signature Zaha Hadid ANGULAR TRIANGULAR GLASS SEAM CREVICES!
    -- (a) Dramatic grand triangular glass atrium carved into SW front facade
    local glSW1 = { 14, 33,  3 }
    local glSW2 = { 26, 35,  3 }
    local glSW3 = { 22, 30, 15 }
    local glSW4 = { 15, 29, 11 }
    fillIsoPoly(t, ox, oy, { glSW1, glSW2, glSW3, glSW4 }, C.window_glass, G.NORM_WALL_SW, nil, function(px, py)
      local isRib = ((px - py) % 5 == 0) or ((px + py) % 7 == 0)
      if isRib then
        return C.opera_silver, G.NORM_WALL_SW, nil
      end
      local core = ((px + py) % 3 == 0)
      return C.glass_tint, G.NORM_WALL_SW, core and C.emit_core or C.emit_gold
    end)

    -- (b) Angular triangular glass slash cutting across the SE granite face
    local glSE1 = { 28, 34,  4 }
    local glSE2 = { 35, 27,  5 }
    local glSE3 = { 29, 23, 17 }
    fillIsoPoly(t, ox, oy, { glSE1, glSE2, glSE3 }, C.window_glass, G.NORM_WALL_SE, nil, function(px, py)
      local isRib = ((px + py * 2) % 6 == 0)
      if isRib then return C.steel_mid, G.NORM_WALL_SE, nil end
      return C.window_glass, G.NORM_WALL_SE, ((py % 2 == 0) and C.emit_orange or C.emit_gold)
    end)

    -- (c) Folded skylight crevice slashing diagonally across the dark roof deck
    local sk1 = { 14, 21, 19 }
    local sk2 = { 24, 17, 21 }
    local sk3 = { 22, 23, 19 }
    fillIsoPoly(t, ox, oy, { sk1, sk2, sk3 }, C.glass_tint, G.NORM_TOP, C.emit_gold)

    -- Crisp silvery-granite triangulated fold ridges (instant Zaha Hadid readability!)
    strokeIsoLine(t, ox, oy, tW[1], tW[2], tW[3], tN[1], tN[2], tN[3], C.opera_silver, G.NORM_TOP)
    strokeIsoLine(t, ox, oy, tN[1], tN[2], tN[3], tE[1], tE[2], tE[3], C.steel_light, G.NORM_TOP)
    strokeIsoLine(t, ox, oy, tW[1], tW[2], tW[3], tSW[1], tSW[2], tSW[3], C.steel_mid, G.NORM_WALL_SW)
    strokeIsoLine(t, ox, oy, tSW[1], tSW[2], tSW[3], tS[1], tS[2], tS[3], C.opera_silver, G.NORM_WALL_SW)
    strokeIsoLine(t, ox, oy, tS[1], tS[2], tS[3], tE[1], tE[2], tE[3], C.steel_mid, G.NORM_WALL_SE)
    strokeIsoLine(t, ox, oy, tN[1], tN[2], tN[3], tS[1], tS[2], tS[3], C.steel_mid, G.NORM_TOP)
    strokeIsoLine(t, ox, oy, bS[1], bS[2], bS[3], tS[1], tS[2], tS[3], C.opera_silver, G.NORM_CAMERA)
  end

  -- Accent tiny plaza trees on the south-west & east terrace corners
  local tr1x, tr1y = G.proj(ox, oy, 5, 36, 2)
  G.tropicalTree(t, tr1x, tr1y, "banyan", { scale = 0.42, seed = 11 })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gz_opera_house", ax, ay, {
    footprint = { 4, 3 },
    grid = { 18, 29 },
  })
end

-- ============================================================================
-- 2. GUANGDONG MUSEUM (广东省博物馆) — Authentic "Moonlight Treasure Box" (月光宝盒)
--    Charcoal-slate outer shell + deep vermilion-lacquer recessed openwork cutouts
--    + square roof courtyard skylight, glowing warm amber/crimson at night!
--    Canvas: 128x88, Anchor: (64, 80), Footprint: [4, 3], Grid: [26, 29]
-- ============================================================================
local function buildGdMuseum()
  local W, H = 128, 88
  local ax, ay = 64, 80
  local spanU, spanV = 56, 42
  local ox, oy = centeredOrigin(ax, ay, spanU, spanV)
  local t = G.newTriple(W, H)

  -- 1. Broad pale granite civic podium terrace
  cleanBox(t, ox, oy, 0, 0, spanU, spanV, 0, 2, {
    sw = C.stone_mid,
    se = C.stone_shade,
    top = function(uRel, vRel)
      local border = (uRel <= 2 or vRel <= 2 or uRel >= spanU - 2 or vRel >= spanV - 2)
      return border and C.stone_sun or C.stone_crown, nil, G.NORM_TOP
    end,
    chamfer = 2,
  })

  -- 2. Recessed dark glass ground-floor plinth (creates unmistakable floating cantilever!)
  cleanBox(t, ox, oy, 9, 8, spanU - 9, spanV - 7, 2, 8, {
    sw = function(rel, zRel)
      local isPillar = (rel % 7 == 0)
      if isPillar then return C.opera_charcoal, nil, G.NORM_WALL_SW end
      local isLit = (zRel >= 1 and zRel <= 4)
      return C.window_glass, isLit and C.emit_orange or nil, G.NORM_WALL_SW
    end,
    se = function(rel, zRel)
      local isPillar = (rel % 7 == 0)
      if isPillar then return C.coal_deep, nil, G.NORM_WALL_SE end
      local isLit = (zRel >= 1 and zRel <= 4)
      return C.steel_dark, isLit and C.emit_orange or nil, G.NORM_WALL_SE
    end,
    top = C.coal_deep,
  })

  -- Dark cast shadow under the floating cantilever onto the granite plaza
  for u = 4, spanU - 4 do
    for v = 4, spanV - 3 do
      if u < 9 or u > spanU - 9 or v < 8 or v > spanV - 7 then
        local sx, sy = G.proj(ox, oy, u, v, 2)
        if not G.isOpaque(G.getPx(t.day, sx, sy - 1)) then
          putPx(t, sx, sy, C.stone_mortar, G.NORM_TOP)
        end
      end
    end
  end

  -- 3. Cantilevered Underside Soffit (z = 8..9) — charcoal-slate ceiling with vermilion recess hint
  cleanBox(t, ox, oy, 4, 4, spanU - 4, spanV - 3, 8, 9, {
    sw = C.coal_mid,
    se = C.coal_deep,
    top = C.coal_deep,
  })

  -- 4. MAIN CANTILEVERED "MOONLIGHT TREASURE BOX" (z = 9..25)
  --    Authentic charcoal-slate outer aluminum cladding + deep vermilion-lacquer recessed cutouts!
  local function isMuseumWindow(rel, zRel, isSW)
    if zRel <= 1 or zRel >= 14 or rel <= 2 then return false end
    local b1 = (rel >= 4 and rel <= 11 and zRel >= 3 and zRel <= 6)
    local b2 = (rel >= 8 and rel <= 15 and zRel >= 9 and zRel <= 12)
    local b3 = (rel >= 17 and rel <= 25 and zRel >= 4 and zRel <= 10)
    local b4 = (rel >= 28 and rel <= 34 and zRel >= 2 and zRel <= 5)
    local b5 = (rel >= 27 and rel <= 36 and zRel >= 8 and zRel <= 12)
    local b6 = (rel >= 39 and rel <= 44 and zRel >= 4 and zRel <= 9)
    if isSW then
      return b1 or b2 or b3 or b4 or b5 or b6
    else
      local e1 = (rel >= 4 and rel <= 11 and zRel >= 4 and zRel <= 9)
      local e2 = (rel >= 14 and rel <= 22 and zRel >= 2 and zRel <= 6)
      local e3 = (rel >= 15 and rel <= 24 and zRel >= 9 and zRel <= 12)
      local e4 = (rel >= 26 and rel <= 31 and zRel >= 4 and zRel <= 10)
      return e1 or e2 or e3 or e4
    end
  end

  local function boxFaceShader(isSW)
    return function(rel, zRel)
      local win = isMuseumWindow(rel, zRel, isSW)
      if win then
        -- Inner vermilion-lacquer openwork lattice reveal & glowing amber/crimson glass
        local isVermilionReveal = not isMuseumWindow(rel - 1, zRel, isSW)
          or not isMuseumWindow(rel, zRel + 1, isSW)
        if isVermilionReveal then
          return isSW and C.lacquer_red or C.lacquer_deep, C.festive_crimson
        end
        local mullion = (rel % 4 == 0 and zRel % 3 == 0)
        if mullion then
          return C.lacquer_deep, nil
        end
        local brightCore = (zRel == 5 or zRel == 10) and (rel % 2 == 1)
        local em = brightCore and C.emit_core or (isSW and C.emit_gold or C.emit_orange)
        if (rel + zRel) % 6 == 0 then em = C.festive_crimson end
        return isSW and C.lacquer_red or C.lacquer_deep, em
      end
      -- Deep vermilion-lacquer recessed outer chamfer border framing every carved cutout!
      local adj = isMuseumWindow(rel - 1, zRel, isSW) or isMuseumWindow(rel + 1, zRel, isSW)
        or isMuseumWindow(rel, zRel - 1, isSW) or isMuseumWindow(rel, zRel + 1, isSW)
      if adj then
        return isSW and C.lacquer_red or C.lacquer_deep, nil
      end
      -- Authentic charcoal-slate / dark-grey carved aluminum box cladding (K3.2)
      local panelSeam = (zRel == 7) or (rel % 9 == 0)
      if isSW then
        if zRel == 15 then return C.steel_mid, nil end
        return panelSeam and C.opera_charcoal or C.steel_dark, nil
      else
        if zRel == 15 then return C.opera_charcoal, nil end
        return panelSeam and C.coal_deep or C.opera_charcoal, nil
      end
    end
  end

  cleanBox(t, ox, oy, 4, 4, spanU - 4, spanV - 3, 9, 25, {
    sw = boxFaceShader(true),
    se = boxFaceShader(false),
    top = function(uRel, vRel)
      local uMax, vMax = spanU - 8, spanV - 7
      local isParapet = (uRel <= 1 or vRel <= 1 or uRel >= uMax - 1 or vRel >= vMax - 1)
      if isParapet then
        return (uRel <= 1 or vRel <= 1) and C.steel_light or C.steel_mid, nil, G.NORM_TOP
      end
      -- Authentic square central roof courtyard & glass skylight framed in vermilion-lacquer!
      local inCourt = (uRel >= 13 and uRel <= uMax - 13 and vRel >= 8 and vRel <= vMax - 8)
      local isCourtRim = (uRel >= 11 and uRel <= uMax - 11 and vRel >= 6 and vRel <= vMax - 6) and not inCourt
      if isCourtRim then
        return C.lacquer_red, nil, G.NORM_TOP
      end
      if inCourt then
        local gridBar = ((uRel - 13) % 5 == 0) or ((vRel - 8) % 5 == 0)
        if gridBar then return C.steel_dark, nil, G.NORM_TOP end
        return C.window_glass, C.emit_gold, G.NORM_TOP
      end
      local coffer = ((uRel % 6 == 0) or (vRel % 6 == 0))
      return coffer and C.coal_mid or C.steel_dark, nil, G.NORM_TOP
    end,
    cornerCol = C.steel_mid,
  })

  -- Crisp warm lantern glow accents along the recessed lobby floor
  for u = 11, spanU - 11, 5 do
    local lx, ly = G.proj(ox, oy, u, spanV - 6, 3)
    putEmitOnly(t, lx, ly, C.festive_gold)
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gd_museum", ax, ay, {
    footprint = { 4, 3 },
    grid = { 26, 29 },
  })
end

-- ============================================================================
-- 3. HAIXINSHA ASIAN GAMES PARK (海心沙亚运公园) — Real OSM Hull (way/29167398)
--    Slender 988m Olive/Ship Island (Prow East) + Warm Orange-Gold Grandstand & Silver Canopy
--    + 4 Tall Steel Masts / LED Sail Screens Aligned North-South Facing West!
--    Canvas: 256x160, Anchor: (116, 88) -> aligns 1:1 with OSM hero world (-245.8, 127.5)
-- ============================================================================
local function buildHaixinsha()
  local W, H = 256, 160
  local ax, ay = 116, 88
  local t = G.newTriple(W, H)

  -- Exact real OSM Haixinsha Island polygon (way/29167398) relative to hero world (-245.8, 127.5),
  -- gently inset by ~1px so the quay hugs the terrain island cleanly with zero water overhang!
  local osmHull = {
    {  107,  60 }, {  112,  60 }, {  125,  53 }, {  116,  45 },
    {   89,  26 }, {   50,   2 }, {   10, -22 }, {  -61, -56 },
    {  -74, -59 }, {  -99, -51 }, {  -98, -48 }, {  -84, -32 },
    {  -77, -16 }, {  -48,  -2 }, {  -26,   9 }, {   20,  28 },
  }
  local function pointInHull(rx, ry)
    local inside = false
    local n = #osmHull
    local j = n
    for i = 1, n do
      local xi, yi = osmHull[i][1], osmHull[i][2]
      local xj, yj = osmHull[j][1], osmHull[j][2]
      if ((yi > ry) ~= (yj > ry)) and (rx < (xj - xi) * (ry - yi) / (yj - yi + 1e-9) + xi) then
        inside = not inside
      end
      j = i
    end
    return inside
  end

  -- Local island coordinate frame along the real NW->SE Haixinsha axis (origin at anchor ax, ay):
  --   +u moves East along island (+1, +0.47), +v moves South across island (-1, +0.52)
  local function islProj(u, v, z)
    local rx = u - v
    local ry = u * 0.48 + v * 0.50
    return math.floor(ax + rx + 0.5), math.floor(ay + ry - (z or 0) + 0.5)
  end

  -- 1. Rasterize the exact OSM Haixinsha quay deck & subtle 3px stone embankment rim
  for ry = -62, 64 do
    for rx = -104, 130 do
      if pointInHull(rx, ry) then
        local sx, sy = ax + rx, ay + ry
        local edgeS = (not pointInHull(rx, ry + 1)) or (not pointInHull(rx, ry + 2))
        local edgeRim = edgeS or (not pointInHull(rx, ry - 1)) or (not pointInHull(rx - 1, ry)) or (not pointInHull(rx + 1, ry))
        -- Invert (rx, ry) into along-island coordinate u (~ -110 West stern .. +120 East bow)
        -- and across-island coordinate v (~ -24 North .. +24 South)
        local u = (rx + 2.0 * ry) * 0.5
        local v = (2.0 * ry - rx) * 0.5

        -- Stone quay wall (3px vertical thickness on south/front edge)
        if edgeS then
          for z = 0, 2 do
            local col = (z == 0) and C.pearl_jade_deep or ((z == 1) and C.stone_shade or C.stone_mid)
            putPx(t, sx, sy + (2 - z), col, G.NORM_WALL_SW)
          end
        end

        -- Deck surface zones matching authentic real-world Haixinsha layout:
        --   East park & prow (u >= 58): emerald subtropical park lawn
        --   Central waterfront performance stage (u in -4..52, v in -12..14): turquoise stage basin
        --   West grandstand apron & Star Avenue promenade: warm archival limestone
        local col, em
        if edgeRim then
          col = C.stone_crown
        elseif u >= 58 then
          local gNoise = G.hash(rx, ry, 23) % 10
          col = (gNoise < 3) and C.grass_sun or C.grass_mid
        elseif u >= -4 and u <= 50 and v >= -11 and v <= 13 then
          local isStageRim = (u <= -2 or u >= 48 or v <= -9 or v >= 11)
          if isStageRim then
            col = C.paper_ivory
            em = ((rx + ry) % 5 == 0) and C.neon_cyan or nil
          else
            col = ((rx + ry) % 6 == 0) and C.water_bright or C.water_sun
            em = ((rx + ry) % 9 == 0) and C.crystal_hi or nil
          end
        else
          col = (((rx + ry) % 8 == 0) and C.stone_sun or C.stone_light)
        end
        putPx(t, sx, sy - 2, col, G.NORM_TOP, em)
      end
    end
  end

  -- 2. Sweeping Asian Games Grandstand Bowl (West section, u in -86..-34)
  --    K3.2 authentic WARM ORANGE-GOLD SEATS beneath a SILVER-GREY CANTILEVERED CANOPY!
  for tier = 0, 14 do
    local uOuter = -82 + tier * 3.1
    local zTier = 13 - math.floor(tier * 0.55)
    local halfSpanV = 15.5 - tier * 0.30
    for dv = -math.floor(halfSpanV * 2), math.floor(halfSpanV * 2) do
      local dvf = dv * 0.5
      local curvU = uOuter + (dvf * dvf) / math.max(1.0, halfSpanV * halfSpanV) * 8.0
      local sx, sy0 = islProj(curvU, dvf, 2)
      if pointInHull(sx - ax, sy0 - ay + 2) then
      local zBot = (tier == 0) and 2 or math.max(2, zTier - 2)
      for z = zBot, zTier do
        local sy = sy0 - z
        local col, nCol, em
        if z == zTier then
          if tier <= 1 then
            col = C.steel_light
            nCol = G.NORM_TOP
            if math.abs(dv) % 6 == 0 then em = C.emit_core end
          else
            local isAisle = (math.abs(math.floor(dvf)) % 6 == 0)
            if isAisle then
              col = C.stone_crown
            elseif tier % 3 == 0 then
              col = C.ochre_light
            elseif tier % 2 == 0 then
              col = C.amber
            else
              col = C.canyon_sun
            end
            nCol = G.NORM_ROOF_SE
          end
        else
          col = (dvf > 0) and C.stone_sun or C.stone_mid
          nCol = (dvf > 0) and G.NORM_WALL_SW or G.NORM_WALL_SE
        end
        putPx(t, sx, sy, col, nCol, em)
      end
      end
    end
  end

  -- Authentic SILVER-GREY CANTILEVERED CANOPY with crisp white arched fascia rim
  for dv = -15, 15 do
    local uRoof = -86 + (dv * dv) / 225.0 * 9.0
    for du = -2, 5 do
      local sx, sy = islProj(uRoof + du, dv, 16)
      local col
      if du == -2 or du == 5 then
        col = C.paper_ivory
      elseif du <= 2 then
        col = C.steel_light
      else
        col = C.steel_mid
      end
      local em = (du == 5 and dv % 3 == 0) and C.emit_gold or nil
      putPx(t, sx, sy, col, G.NORM_TOP, em)
    end
  end

  -- 3. THE 4 ICONIC TALL STEEL MASTS / LED SAIL SCREENS ALIGNED NORTH-SOUTH FACING WEST!
  --    K3.2 OSM-verified: 4 masts stand in a crisp N-S line (`u = -12`, `v = -12, -4, +4, +12`)
  --    east of the grandstand, facing West toward the warm orange-gold audience bowl!
  local sailConfigs = {
    { u = -12, v = -12, h = 34, palette = { C.neon_cyan, C.crystal_hi, C.festive_gold } },
    { u = -12, v =  -4, h = 36, palette = { C.neon_magenta, C.festive_gold, C.emit_core } },
    { u = -12, v =   4, h = 36, palette = { C.neon_cyan, C.neon_violet, C.crystal_hi } },
    { u = -12, v =  12, h = 34, palette = { C.festive_crimson, C.festive_gold, C.emit_core } },
  }

  for idx, sc in ipairs(sailConfigs) do
    local bx, by = islProj(sc.u, sc.v, 3)
    local sailH = sc.h

    -- Authentic tall steel truss mast spine (84m masts)
    drawStroke(t, bx + 2, by, bx + 2, by - sailH - 1, C.steel_mid, G.NORM_WALL_SE, nil, 1)
    drawStroke(t, bx + 3, by, bx + 3, by - sailH,     C.steel_dark, G.NORM_WALL_SE, nil, 1)

    local pBL = { bx - 3, by - 1 }
    local pBR = { bx + 2, by + 1 }
    local pTR = { bx + 2, by - sailH + 1 }
    local pTL = { bx - 3, by - sailH - 2 }

    fillPoly(t, { pBL, pBR, pTR, pTL }, C.steel_light, G.NORM_WALL_SW, nil, function(px, py)
      local relY = by - py
      local isEdge = (px <= bx - 2.6) or (px >= bx + 1.6) or (relY <= 2) or (relY >= sailH)
      local isPlatform = (math.abs(relY - math.floor(sailH * 0.45)) <= 0.7)
        or (math.abs(relY - math.floor(sailH * 0.85)) <= 0.7)
      if isPlatform then
        return C.steel_dark, G.NORM_TOP, nil
      end
      if isEdge then
        return C.paper_ivory, G.NORM_WALL_SW, nil
      end
      local isLouver = (relY % 3 == 0)
      local dayCol = isLouver and C.steel_mid or C.steel_light
      local waveBand = math.floor((relY + idx * 3) / 5) % 3 + 1
      local emCol = (relY % 2 == 0) and sc.palette[waveBand] or nil
      if relY >= sailH - 4 and relY % 2 == 1 then emCol = C.emit_core end
      return dayCol, G.NORM_WALL_SW, emCol
    end)

    putPx(t, bx,     by - sailH - 2, C.paper_ivory, G.NORM_TOP, C.emit_core)
    putPx(t, bx + 1, by - sailH - 2, C.steel_light, G.NORM_TOP, C.festive_gold)
  end

  -- 4. Subtle low-rise East service pavilion + lush subtropical park trees toward the East prow!
  local pOx, pOy = islProj(68, -4, 2)
  cleanBox(t, pOx, pOy, 0, 0, 14, 8, 0, 5, {
    sw = C.plaster_sun,
    se = C.stone_mid,
    top = C.stone_crown,
  })
  local t1x, t1y = islProj(88, -3, 2)
  local t2x, t2y = islProj(99,  2, 2)
  local t3x, t3y = islProj(78,  7, 2)
  local t4x, t4y = islProj(108, 0, 2)
  G.tropicalTree(t, t1x, t1y, "banyan", { scale = 0.46, seed = 31 })
  G.tropicalTree(t, t3x, t3y, "kapok",  { scale = 0.44, seed = 47 })
  G.tropicalTree(t, t2x, t2y, "banyan", { scale = 0.42, seed = 63 })
  G.tropicalTree(t, t4x, t4y, "palm",   { scale = 0.44, seed = 79 })

  -- Warm promenade bollard sparkles along the south-east waterfront rim
  for u = 60, 110, 8 do
    local lx, ly = islProj(u, 11 - (u - 60) * 0.16, 2)
    putEmitOnly(t, lx, ly, C.emit_gold)
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "haixinsha", ax, ay, {
    footprint = { 8, 3 },
    grid = { 22, 33 },
  })
end

-- ============================================================================
-- 4. GUANGZHOU BRIDGE (广州大桥) — Real OSM Twin 10-Lane Concrete Crossing
--    Crosses North Bank (+100,-54) -> North Channel -> OVER Ersha Island (+55,-34..-10,+5)
--    -> South Main Channel -> South Bank (-82,+55)!
--    Canvas: 224x160, Anchor: (112, 76) -> aligns 1:1 with OSM hero world (-514.0, 43.3)
-- ============================================================================
local function buildGzBridge()
  local W, H = 224, 160
  local ax, ay = 112, 76
  local t = G.newTriple(W, H)

  -- Real OSM piecewise centerline relative to hero world (-514.0, 43.3):
  --   tau = 0.0 -> North Bank (+100, -54)
  --   tau = 0.30 -> North Ersha edge (+52, -32)
  --   tau = 0.56 -> South Ersha edge (-6, +2)
  --   tau = 1.0 -> South Bank (-84, +56)
  local ctrl = {
    { 100.0, -54.0 },
    {  52.0, -32.0 },
    {  -6.0,   2.0 },
    { -84.0,  56.0 },
  }
  local function bridgeCenter(tau)
    local segs = #ctrl - 1
    local u = G.clamp(tau, 0.0, 1.0) * segs
    local i = math.min(segs, math.floor(u) + 1)
    local f = u - (i - 1)
    local p0, p1 = ctrl[i], ctrl[i + 1]
    local px = ax + G.lerp(p0[1], p1[1], f)
    local py = ay + G.lerp(p0[2], p1[2], f)
    -- Gentle arched elevation over both river channels + clean viaduct clearance over Ersha Island
    local z
    if tau < 0.28 then
      -- North branch arch
      local k = math.sin((tau / 0.28) * math.pi)
      z = 3.5 + 3.8 * k
    elseif tau < 0.58 then
      -- Viaduct crossing cleanly over Ersha Island
      z = 5.5
    else
      -- Wide south main Pearl River channel arch
      local k = math.sin(((tau - 0.58) / 0.42) * math.pi)
      z = 3.5 + 5.2 * k
    end
    return px, py, z
  end

  -- Transverse cross-section vector perpendicular to N-S bridge (pointing SE along river: +0.52, +0.85)
  local halfW = 7.5
  local steps = 220

  -- Concrete river & Ersha viaduct piers (drawn underneath deck where solid piers touch ground/water)
  local pierTaus = { 0.04, 0.24, 0.38, 0.54, 0.72, 0.86, 0.96 }
  local function isPier(tau)
    for _, pt in ipairs(pierTaus) do
      if math.abs(tau - pt) < 0.022 then return true end
    end
    return false
  end

  -- 1. Paint twin 10-lane concrete roadway back-to-front (tau = 0 North -> tau = 1 South)
  for i = 0, steps do
    local tau = i / steps
    local px, py, z = bridgeCenter(tau)
    local onPier = isPier(tau)
    local zBot = onPier and 0.0 or math.max(1.5, z - 3.2)

    for off = -math.floor(halfW), math.floor(halfW) do
      local sx = math.floor(px + off * 0.56 + 0.5)
      local syBase = math.floor(py + off * 0.82 + 0.5)
      local isParapet = (math.abs(off) >= halfW - 1.2)
      local isMedian  = (math.abs(off) <= 0.6)
      local zTop = isParapet and (z + 2.0) or z
      local syTop = math.floor(syBase - zTop + 0.5)
      local syBot = math.floor(syBase - zBot + 0.5)

      for sy = syBot, syTop, -1 do
        local col, nCol, em
        if sy == syTop then
          if isParapet then
            col = (off < 0) and C.stone_crown or C.stone_light
          elseif isMedian then
            -- Center divider between old & new 10-lane twin carriageways
            col = (i % 5 < 3) and C.stone_sun or C.stone_mid
          else
            col = C.steel_dark
          end
          nCol = G.NORM_TOP
        else
          local isFront = (off >= halfW - 1.2)
          col = isFront and ((sy < syTop + 3) and C.stone_mid or C.stone_shade) or C.stone_mortar
          if onPier and sy == syBot and (tau < 0.25 or tau > 0.60) and tau > 0.06 and tau < 0.94 then
            col = C.water_foam
          end
          nCol = isFront and G.NORM_WALL_SE or G.NORM_WALL_SW
        end
        putPx(t, sx, sy, col, nCol, em)
        if not isParapet and sy == syTop then
          putPx(t, sx + 1, sy, col, nCol, em)
        end
      end
    end

    -- Subtle warm headlight / crimson taillight traffic glints
    if i == 35 or i == 115 or i == 175 then
      putPx(t, px - 2, py - 2 - z, C.paper_ivory, G.NORM_TOP, C.emit_core)
    end
    if i == 55 or i == 145 or i == 195 then
      putPx(t, px + 2, py + 2 - z, C.festive_crimson, G.NORM_TOP, C.festive_crimson)
    end
  end

  -- 2. Neat twin rows of classic warm amber streetlight beads along both parapets
  for k = 1, 13 do
    local tau = 0.05 + (k - 1) * (0.90 / 12.0)
    local px, py, z = bridgeCenter(tau)
    for _, side in ipairs({ -halfW + 1, halfW - 1 }) do
      local lx = math.floor(px + side * 0.56 + 0.5)
      local ly = math.floor(py + side * 0.82 - (z + 2) + 0.5)
      putPx(t, lx, ly - 1, C.steel_mid,   G.NORM_CAMERA)
      putPx(t, lx, ly - 2, C.emit_gold,   G.NORM_CAMERA, C.emit_core)
      putPx(t, lx, ly - 3, C.festive_gold, G.NORM_TOP,   C.emit_gold)
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gz_bridge", ax, ay, {
    footprint = { 2, 6 },
    grid = { 6, 35 },
  })
end

-- ============================================================================
-- 5. HAIXIN BRIDGE (海心桥) — Real OSM West-Bowing Skewed-Arch Pedestrian Bridge
--    Exact OSM curve (way/1313608038): Ersha East Tip (+46.5,-9.5) -> West Bow (-27.7,+8.7)
--    -> South Bank west of Canton Tower (+4.5,+31.5)
--    Canvas: 176x112, Anchor: (80, 68) -> aligns 1:1 with OSM hero world (-440.1, 101.4)
-- ============================================================================
local function buildHaixinBridge()
  local W, H = 176, 112
  local ax, ay = 80, 68
  local t = G.newTriple(W, H)

  -- Exact real OSM control points relative to hero world (-440.1, 101.4),
  -- interpolated smoothly via Catmull-Rom spline!
  local pts = {
    {  58.0,  -6.0 }, -- phantom pre-start tangent
    {  46.5,  -9.5 }, -- North abutment firmly on Ersha Island East Tip (I)
    {  14.0, -13.6 }, -- Upper sweep
    { -12.0,  -6.5 }, -- NW curve
    { -27.5,   8.5 }, -- Iconic west-most bow over Pearl River!
    { -20.0,  19.8 }, -- SW curve
    {   4.5,  31.5 }, -- South abutment firmly on South Bank west of Canton Tower (#)
    {  18.0,  37.0 }, -- phantom post-end tangent
  }

  local function deckCenter(tau)
    -- tau in [0..1] across the 5 active spline segments (indices 2..7)
    local nSeg = #pts - 3
    local u = G.clamp(tau, 0.0, 1.0) * nSeg
    local seg = math.min(nSeg - 1, math.floor(u))
    local f = u - seg
    local p0, p1, p2, p3 = pts[seg + 1], pts[seg + 2], pts[seg + 3], pts[seg + 4]
    local rx = G.catmullRom(p0[1], p1[1], p2[1], p3[1], f)
    local ry = G.catmullRom(p0[2], p1[2], p2[2], p3[2], f)
    local bell = math.sin(tau * math.pi)
    local z = 2.0 + 7.5 * bell
    return ax + rx, ay + ry, z
  end

  -- Iconic high SKEWED WHITE STEEL ARCH ("粤曲水袖 / 斜拱飞虹") tilted ~10 deg east
  -- rising cleanly above the sweeping west-bowing pedestrian deck!
  local function archPoint(tau)
    local dx, dy, dz = deckCenter(tau)
    local bell = math.pow(math.max(0.0, math.sin(tau * math.pi)), 0.85)
    local archRise = 26.0 * bell
    -- Authentic eastward 10-degree arch inclination over the curved river span
    local skewX = 10.0 * bell
    local skewY = -3.0 * bell
    return dx + skewX, dy + skewY - dz - archRise, dz + archRise
  end

  -- 1. Crisp stone river abutments firmly gripping Ersha East Tip & South Bank
  for _, endTau in ipairs({ 0.01, 0.99 }) do
    local ex, ey, ez = deckCenter(endTau)
    for dy = 0, 5 do
      for dx = -5, 5 do
        local col = (dx < 0) and C.stone_sun or C.stone_mid
        putPx(t, ex + dx, ey - ez + dy + 1, col, (dx < 0) and G.NORM_WALL_SW or G.NORM_WALL_SE)
      end
    end
  end

  -- 2. Sweeping Curved White Pedestrian Deck (2-pass: sculpted box-girder hull first, then pure ivory top deck!)
  local steps = 180
  for pass = 1, 2 do
    for i = 0, steps do
      local tau = i / steps
      local px, py, z = deckCenter(tau)
      local pxN, pyN = deckCenter(math.min(1.0, tau + 0.01))
      local tx, ty = pxN - px, pyN - py
      local tlen = math.max(0.001, math.sqrt(tx * tx + ty * ty))
      local nx, ny = -ty / tlen, tx / tlen
      local deckHalfW = 4.6 + 1.6 * math.sin(tau * math.pi)

      for off = -math.floor(deckHalfW * 2), math.floor(deckHalfW * 2) do
        local fOff = off * 0.5
        local sx = math.floor(px + nx * fOff + 0.5)
        local syTop = math.floor(py + ny * fOff * 0.65 - z + 0.5)
        local edgeFactor = 1.0 - (fOff / deckHalfW) * (fOff / deckHalfW)
        local girderH = math.max(1, math.floor(1.5 + 2.2 * edgeFactor + 0.5))
        if pass == 1 then
          for gy = girderH, 1, -1 do
            local col = (fOff < 0) and C.stone_light or C.steel_mid
            if gy == girderH then col = C.steel_dark end
            putPx(t, sx, syTop + gy, col, (fOff < 0) and G.NORM_WALL_SW or G.NORM_WALL_SE)
          end
        else
          local isEdge = (math.abs(fOff) >= deckHalfW - 0.9)
          local isCenter = (math.abs(fOff) <= 0.5)
          local col, em
          if isEdge then
            col = C.paper_ivory
            em = (i % 2 == 0) and C.emit_core or C.emit_gold
          elseif isCenter then
            col = C.stone_crown
            em = (i % 5 == 0) and C.crystal_hi or nil
          else
            col = (fOff < 0) and C.plaster_sun or C.stone_sun
          end
          putPx(t, sx, syTop, col, G.NORM_TOP, em)
          if isEdge then
            putPx(t, sx, syTop - 1, C.paper_cream, G.NORM_CAMERA, (i % 3 == 0) and C.emit_core or nil)
          end
        end
      end
    end
  end

  -- 3. ICONIC SKEWED WHITE STEEL ARCH RIB ("粤曲水袖 / 飞虹") soaring over open sky!
  local archSteps = 200
  for i = 0, archSteps do
    local tau = 0.02 + 0.96 * (i / archSteps)
    local axP, ayP = archPoint(tau)
    local sx, sy = math.floor(axP + 0.5), math.floor(ayP + 0.5)
    local archEm = (i % 2 == 0) and C.crystal_hi or C.neon_cyan
    putPx(t, sx,     sy + 2, C.steel_mid,   G.NORM_WALL_SE)
    putPx(t, sx + 1, sy + 2, C.steel_mid,   G.NORM_WALL_SE)
    putPx(t, sx - 1, sy + 1, C.stone_crown, G.NORM_WALL_SW, archEm)
    putPx(t, sx,     sy + 1, C.paper_cream, G.NORM_CAMERA,  C.crystal_hi)
    putPx(t, sx + 1, sy + 1, C.steel_light, G.NORM_WALL_SE)
    putPx(t, sx - 1, sy,     C.paper_ivory, G.NORM_TOP,     C.emit_core)
    putPx(t, sx,     sy,     C.paper_ivory, G.NORM_TOP,     archEm)
  end

  -- 4. Ink solid white deck & arch FIRST, then draw delicate 1px silver suspenders ("粤剧琴弦")!
  G.addOutline(t, C.ink)

  local numCables = 12
  for i = 1, numCables - 1 do
    local tau = 0.08 + (i / numCables) * 0.84
    local dx, dy, dz = deckCenter(tau)
    local axP, ayP = archPoint(tau)
    local x0, y0 = math.floor(axP + 0.5), math.floor(ayP + 3.0)
    local x1, y1 = math.floor(dx + 0.5),  math.floor(dy - dz - 2.0)
    local stepsC = math.max(1, math.max(math.abs(x1 - x0), math.abs(y1 - y0)))
    for s = 0, stepsC do
      local f = s / stepsC
      local cxP = math.floor(x0 + (x1 - x0) * f + 0.5)
      local cyP = math.floor(y0 + (y1 - y0) * f + 0.5)
      if not G.isOpaque(G.getPx(t.day, cxP, cyP)) then
        local cCol = (s % 2 == 0) and C.steel_light or C.steel_mid
        putPx(t, cxP, cyP, cCol, G.NORM_CAMERA, (s == stepsC - 1) and C.crystal_hi or nil)
      end
    end
  end

  G.saveTriple(t, "haixin_bridge", ax, ay, {
    footprint = { 5, 5 },
    grid = { 16, 36 },
  })
end

-- ============================================================================
-- 6. LIEDE BRIDGE (猎德大桥) — Real OSM Wide ~500m Eastern River Span
--    Authentic "Pearl River Clam Shell" Self-Anchored Suspension Bridge
--    North Bank (+76,-40) -> Mid-River Double-Opening Clam-Shell Pylon (0,0) -> South Bank (-68,+36)
--    Canvas: 208x160, Anchor: (96, 108) -> aligns 1:1 with OSM hero world (-84.6, 254.2)
-- ============================================================================
local function buildLiedeBridge()
  local W, H = 208, 160
  local ax, ay = 96, 108
  local t = G.newTriple(W, H)

  -- Real OSM wide eastern Pearl River span relative to Clam-Shell Pylon at anchor (96, 108):
  --   * North abutment: s = -76 -> (+76, -40) firmly on North Bank Linjiang Ave (#)!
  --   * Mid-river Clam-Shell Pylon: s = 0 -> (0, 0) standing heroically mid-river!
  --   * South abutment: s = +68 -> (-68, +36) firmly on South Bank Yuejiang Rd (#)!
  local cx, cy = ax, ay
  local sMin, sMax = -76, 68
  local Wmax = 9

  -- Match real OSM Liede Bridge bearing (dy/dx = -0.526 vs pure 0.50)
  local function projB(s, w, z)
    return math.floor(cx + (w - s) + 0.5), math.floor(cy + (w * 0.50 + s * 0.526) - z + 0.5)
  end

  local function deckZ(s)
    local span = (s < 0) and -sMin or sMax
    local f = math.abs(s) / span
    return 4.0 + 8.0 * math.max(0.0, 1.0 - f * f)
  end

  -- Authentic Double-Opening "Pearl River Clam Shell" (珠江之贝) Pylon Profile (z = 0..62)
  local zPylonTop = 62.0
  local function shellOuterW(z)
    local f = G.clamp(z / zPylonTop, 0.0, 1.0)
    local baseFlare = 13.5 + 5.5 * math.sin(f * math.pi * 0.88)
    local crownCap = math.pow(math.max(0.0, 1.0 - math.pow(f, 2.35)), 0.48)
    return baseFlare * crownCap
  end

  local function insideShellSolid(w, z)
    local wOut = shellOuterW(z)
    if math.abs(w) > wOut then return false end
    if z <= 39.5 then
      local fL = z / 39.5
      local wArch = 9.6 * math.pow(math.max(0.0, 1.0 - math.pow(fL, 1.65)), 0.68)
      if math.abs(w) < wArch then return false end
    end
    local ew = w / 5.5
    local ez = (z - 51.8) / 5.4
    if ew * ew + ez * ez < 1.0 then return false end
    return true
  end

  local function paintPylonHalf(sideFilter)
    for z = 0, math.floor(zPylonTop) do
      local wMax = math.ceil(shellOuterW(z) + 1)
      local w0 = (sideFilter < 0) and -wMax or ((z >= 39) and -wMax or 0)
      local w1 = (sideFilter < 0) and 0     or wMax
      for w = w0, w1 do
        if insideShellSolid(w, z) then
          for ds = -1, 1 do
            local sx, sy = projB(ds, w, z)
            local isOuterRim = (not insideShellSolid(w - 1, z)) or (not insideShellSolid(w + 1, z))
              or (not insideShellSolid(w, z + 1)) or (not insideShellSolid(w, z - 1))
            local isEyeRim = (z >= 45 and z <= 58 and math.abs(w) <= 7.8 and isOuterRim)
            local isSaddleSign = (z >= 41 and z <= 43 and math.abs(w) <= 3.5 and ds == 1)

            local col, nCol, em
            if isSaddleSign then
              col = C.festive_crimson
              nCol = G.NORM_CAMERA
              em = C.festive_crimson
            elseif ds < 0 then
              col = C.paper_ivory
              nCol = G.NORM_WALL_SW
              em = isOuterRim and C.festive_gold or nil
            elseif ds == 0 then
              col = (w < 0) and C.paper_ivory or C.paper_cream
              nCol = G.NORM_CAMERA
              if isEyeRim then
                em = C.emit_core
              elseif isOuterRim then
                em = (z % 3 == 0) and C.festive_crimson or C.festive_gold
              elseif z >= 39 and z <= 46 and z % 2 == 0 then
                em = C.festive_gold
              end
            else
              col = (w > 4) and C.steel_light or C.stone_crown
              nCol = G.NORM_WALL_SE
              if isOuterRim then
                em = (z % 2 == 0) and C.festive_crimson or C.emit_orange
              end
            end
            putPx(t, sx, sy, col, nCol, em)
          end
        end
      end
    end
  end

  -- 1. Draw BACK half of the Double-Opening Clam-Shell Pylon (behind roadway deck)
  paintPylonHalf(-1)

  -- 2. Draw Wide Asymmetric Bridge Deck & Concrete Support Piers (strict back-to-front s+w order!)
  for sum = sMin - Wmax, sMax + Wmax do
    for s = sMin, sMax do
      local w = sum - s
      if w >= -Wmax and w <= Wmax then
        local zd = deckZ(s)
        local isParapet = (math.abs(w) >= Wmax - 1)
        local isFront   = (w == Wmax)
        local isEnd     = (s == sMin or s == sMax)
        local isPier    = (math.abs(s) <= 3) or (s >= -58 and s <= -54) or (s >= 48 and s <= 52)
        local zTop = isParapet and (zd + 2.0) or zd
        local zBot = isPier and 0.0 or math.max(1.5, zd - 3.2)

        local sx, syTop = projB(s, w, zTop)
        local _,  syBot = projB(s, w, zBot)
        if syBot < syTop then syBot = syTop end

        for sy = syBot, syTop, -1 do
          local col, nCol, em
          if sy == syTop then
            if isParapet then
              col = (w < 0) and C.paper_ivory or C.steel_light
            else
              col = (math.abs(w) <= Wmax - 2) and C.steel_dark or C.paper_cream
            end
            nCol = G.NORM_TOP
          else
            if isFront then
              col = (sy <= syTop + 2) and C.steel_light or C.steel_mid
              nCol = G.NORM_WALL_SE
              if sy == syTop + 2 then em = C.festive_gold end
            elseif isEnd then
              col = C.steel_mid
              nCol = G.NORM_WALL_SW
            else
              col = C.steel_mid
              nCol = G.NORM_WALL_SW
            end
          end
          putPx(t, sx, sy, col, nCol, em)
        end
      end
    end
  end

  -- Smooth asphalt deck fill + crisp road lane center stripe & glowing warm deck lights
  for s = sMin + 1, sMax - 1 do
    local zd = deckZ(s)
    for w = -Wmax + 2, Wmax - 2 do
      local rx, ry = projB(s, w, zd)
      putPx(t, rx, ry, C.steel_dark, G.NORM_TOP)
      putPx(t, rx + 1, ry, C.steel_dark, G.NORM_TOP)
    end
  end
  for s = sMin + 2, sMax - 2 do
    local zd = deckZ(s)
    if math.abs(s) % 6 < 3 then
      local rx, ry = projB(s, 0, zd)
      putPx(t, rx, ry, C.stone_sun, G.NORM_TOP)
    end
    if math.abs(s) % 8 == 0 then
      local lx1, ly1 = projB(s, -Wmax + 1, zd + 2)
      local lx2, ly2 = projB(s,  Wmax - 1, zd + 2)
      putPx(t, lx1, ly1, C.paper_ivory, G.NORM_TOP, C.emit_gold)
      putPx(t, lx2, ly2, C.paper_ivory, G.NORM_TOP, C.emit_core)
    end
  end

  -- 3. Draw FRONT half + upper double-opening crown of the Clam-Shell Pylon
  paintPylonHalf(1)

  -- 4. Ink solid white clam-shell pylon & bridge deck FIRST,
  --    then draw AUTHENTIC SELF-ANCHORED SUSPENSION MAIN CABLES + VERTICAL HANGER RODS!
  G.addOutline(t, C.ink)

  local sCableN, sCableS = -68.0, 62.0
  local zSaddle = 45.5

  local function putCablePx(px, py, col, emitCol, allowOverRoad)
    local cur = G.getPx(t.day, px, py)
    if (not G.isOpaque(cur)) or (allowOverRoad and (cur == C.steel_dark or cur == C.stone_sun or cur == C.steel_mid)) then
      putPx(t, px, py, col, G.NORM_CAMERA, emitCol)
    end
  end

  local function cablePoint(s, side)
    local span = (s < 0) and -sCableN or sCableS
    local u = G.clamp(math.abs(s) / span, 0.0, 1.0)
    local zEnd = deckZ((s < 0) and sCableN or sCableS) + 1.5
    local zC = zEnd + (zSaddle - zEnd) * math.pow(1.0 - u, 1.85)
    local wC = side * (3.5 + (Wmax - 4.5) * math.pow(u, 0.72))
    return projB(s, wC, zC)
  end

  for _, side in ipairs({ -1, 1 }) do
    local isFront = (side > 0)
    local cableCol  = isFront and C.paper_cream or C.steel_light
    local hangerCol = isFront and C.steel_light or C.steel_mid

    -- (a) Vertical hanger rods dropping straight down from sweeping main cable to deck!
    local hangers = { -54, -46, -38, -30, -22, -14, -8, 8, 15, 22, 30, 38, 46, 52 }
    for _, sH in ipairs(hangers) do
      local xTop, yTop = cablePoint(sH, side)
      local xBot, yBot = projB(sH, side * (Wmax - 1), deckZ(sH) + 1.5)
      local stepsH = math.max(1, math.max(math.abs(xBot - xTop), math.abs(yBot - yTop)))
      for k = 1, stepsH - 1 do
        local f = k / stepsH
        local hx = math.floor(xTop + (xBot - xTop) * f + 0.5)
        local hy = math.floor(yTop + (yBot - yTop) * f + 0.5)
        putCablePx(hx, hy, hangerCol, nil, isFront)
      end
    end

    -- (b) Continuous sweeping catenary main suspension cable (glowing festive gold at night!)
    local prevX, prevY
    for s = sCableN, sCableS, 0.5 do
      local cxP, cyP = cablePoint(s, side)
      local em = (isFront and math.floor(math.abs(s)) % 2 == 0) and C.festive_gold
        or ((not isFront) and math.floor(math.abs(s)) % 4 == 0 and C.emit_orange or nil)
      if prevX then
        local stepsS = math.max(1, math.max(math.abs(cxP - prevX), math.abs(cyP - prevY)))
        for k = 0, stepsS do
          local f = k / stepsS
          local lx = math.floor(prevX + (cxP - prevX) * f + 0.5)
          local ly = math.floor(prevY + (cyP - prevY) * f + 0.5)
          putCablePx(lx, ly, cableCol, em, isFront)
        end
      else
        putCablePx(cxP, cyP, cableCol, em, isFront)
      end
      prevX, prevY = cxP, cyP
    end
  end

  G.saveTriple(t, "liede_bridge", ax, ay, {
    footprint = { 3, 7 },
    grid = { 34, 34 },
  })
end

-- ============================================================================
-- 7. CANTON TOWER (广州塔 · 小蛮腰) — THE CENTERPIECE!
--    600m Twisted Hyperboloid Steel Lattice + Tilted Bubble-Tram Deck + Spire
--    Signature Year-End Tribute Rainbow/Festive Multi-Band LED Glow!
--    Canvas: 128x240, Anchor: (64, 232), Footprint: [3, 3], Grid: [22, 41]
-- ============================================================================
local function buildCantonTower()
  local W, H = 128, 240
  local ax, ay = 64, 232
  local spanU, spanV = 48, 48
  local ox, oy = centeredOrigin(ax, ay, spanU, spanV)
  local t = G.newTriple(W, H)

  -- Tower base center in sprite pixels: (64, 208)
  local cx, cyBase = G.proj(ox, oy, 24, 24, 0)

  -- 1. Stepped Civic Granite & Landscaped Plaza Plinth (z = 0..5)
  cleanBox(t, ox, oy, 2, 2, 46, 46, 0, 3, {
    sw = C.stone_sun,
    se = C.stone_mid,
    top = function(uRel, vRel)
      local du, dv = uRel - 22, vRel - 22
      local r2 = du * du + dv * dv
      if r2 <= 21 * 21 and r2 >= 18 * 18 then
        return C.stone_mid, nil, G.NORM_TOP -- circular plaza ring
      end
      local isPath = (math.abs(du) <= 2 or math.abs(dv) <= 2)
      return isPath and C.stone_crown or C.stone_sun, nil, G.NORM_TOP
    end,
    chamfer = 6,
  })

  -- Raised circular glass-and-limestone entrance drum cradling the tower base (z = 3..9)
  for z = 3, 9 do
    local rDrum = 23.0 - (z - 3) * 0.25
    G.ellipticalSlice(t, cx, cyBase, z, rDrum, rDrum * 0.5, {
      shader = function(dx, dy, ang, r)
        if z == 9 then
          -- Top terrace ring with warm plaza uplights
          if r > 0.86 then
            local em = (math.floor((ang + math.pi) * 6) % 2 == 0) and C.festive_gold or nil
            return C.stone_crown, em, 0.0, 0.78, 0.62
          end
          return C.stone_sun, nil, 0.0, 0.78, 0.62
        end
        if r < 0.90 then return nil end
        local isMullion = (math.floor((ang + math.pi) * 9) % 2 == 0)
        local lit = dx < 0
        if isMullion then
          return lit and C.steel_light or C.steel_mid, nil
        end
        local em = (z >= 4 and z <= 7) and (lit and C.emit_gold or C.emit_orange) or nil
        return lit and C.glass_tint or C.window_glass, em
      end,
    })
  end

  -- 2. EXACT HYPERBOLOID GEOMETRY OF CANTON TOWER (z = 9..137, height = 128px; 134px incl. deck!)
  --    K3.2 photo-verified (canton_tower_day_lattice.jpg): slim waist pinched cleanly at ~2/3 body height (tWaist = 0.66 -> z ≈ 93)!
  local zStart = 9
  local zTop   = 137
  local bodyH  = zTop - zStart
  local tWaist = 0.66

  -- Exact C1-smooth hyperbola radii (rx, ry = rx*0.50) matching Canton Tower's slender elliptical plan
  local rMin = 6.7
  local rBot = 20.6
  local rTop = 13.8
  local kBot = math.sqrt(rBot * rBot - rMin * rMin) / tWaist
  local kTop = math.sqrt(rTop * rTop - rMin * rMin) / (1.0 - tWaist)

  local function towerRadii(z)
    local f = G.clamp((z - zStart) / bodyH, 0.0, 1.0)
    local k = (f <= tWaist) and kBot or kTop
    local dt = f - tWaist
    local rx = math.sqrt(rMin * rMin + k * k * dt * dt)
    -- Slightly elongated elliptical aspect ratio rotated as tower twists!
    local ry = rx * 0.50
    -- Iconic 45-degree twist of the elliptical plan from base to top
    local planRot = -0.35 + f * 0.95
    return rx, ry, planRot, f
  end

  -- Project a point on the twisted elliptical hyperboloid surface at height z & azimuth phi
  local function hyperPoint(z, phi, rScale)
    rScale = rScale or 1.0
    local rx, ry, rot = towerRadii(z)
    -- Slight oval eccentricity (major/minor ratio ~1.18 in plan) rotated by planRot
    local a = rx * 1.06 * rScale
    local b = rx * 0.88 * rScale
    local lx = a * math.cos(phi)
    local ly = b * math.sin(phi)
    local cr, sr = math.cos(rot), math.sin(rot)
    local wx = lx * cr - ly * sr
    local wy = lx * sr + ly * cr
    -- 2:1 isometric projection of ground plane (wx, wy) + vertical height z
    -- Note: +wy is toward viewer (front of tower), -wy is away from viewer (back)
    local sx = cx + wx
    local sy = cyBase + wy * 0.50 - z
    return sx, sy, wx, wy, a
  end

  -- Year-End Tribute Rainbow/Festive Diagonal-Ribbon LED Palette (references/canton_tower_night_lights.jpg)
  local function ledColorForZ(z, phase)
    local f = (z - zStart) / bodyH
    -- Signature bright Year-End gold/white festival collar near upper waist (matching photo's bright crown band!)
    if f >= 0.78 and f <= 0.85 then
      return (z % 2 == 0) and C.emit_core or C.festive_gold
    end
    local band = (f * 6.5 + (phase or 0.0)) % 6.0
    if band < 1.0 then return C.festive_crimson
    elseif band < 2.0 then return C.festive_gold
    elseif band < 3.0 then return C.neon_magenta
    elseif band < 4.0 then return C.neon_violet
    elseif band < 5.0 then return C.neon_cyan
    else return C.crystal_hi end
  end

  -- PASS A: BACK-HALF STEEL LATTICE EXOSKELETON (behind inner core, wy < 0)
  -- 18 ruled diagonal steel columns twisting +theta and -theta + horizontal rings
  local numCols = 18
  local twistTotal = 2.35 -- radians of helical diagrid sweep over the body
  for z = zStart, zTop - 1 do
    local f0 = (z - zStart) / bodyH
    local f1 = (z + 1 - zStart) / bodyH
    -- Back horizontal compression rings every 9px
    if (z - zStart) % 9 == 0 then
      for k = 0, 48 do
        local phi = (k / 48.0) * math.pi * 2.0
        local sx, sy, wx, wy = hyperPoint(z, phi, 1.0)
        if wy < 0 then
          putPx(t, sx, sy, C.steel_dark, G.packNormal(wx * 0.04, 0.15, 0.85))
        end
      end
    end
    -- Back helical steel struts (both clockwise and counter-clockwise)
    for c = 0, numCols - 1 do
      local basePhi = (c / numCols) * math.pi * 2.0
      for _, dir in ipairs({ 1, -1 }) do
        local phi0 = basePhi + dir * f0 * twistTotal
        local phi1 = basePhi + dir * f1 * twistTotal
        local x0, y0, wx0, wy0 = hyperPoint(z, phi0, 1.0)
        local x1, y1, _,   wy1 = hyperPoint(z + 1, phi1, 1.0)
        if wy0 < 0 and wy1 < 0 then
          local col = (wx0 < 0) and C.steel_dark or C.coal_mid
          drawStroke(t, x0, y0, x1, y1, col, G.packNormal(wx0 * 0.03, 0.12, 0.85), nil, 1)
        end
      end
    end
  end

  -- PASS B: RECESSED INNER CONCRETE CORE & FUNCTIONAL SKY PODS (adds rich 3D openwork depth!)
  -- Real Canton Tower has recessed functional blocks (lobby zones, dining halls, spider-walk core)
  local podZones = {
    { z0 = 20, z1 = 30 },
    { z0 = 46, z1 = 56 },
    { z0 = 76, z1 = 84 },
    { z0 = 104, z1 = 114 },
    { z0 = 122, z1 = 134 },
  }
  local function inPodZone(z)
    for _, pz in ipairs(podZones) do
      if z >= pz.z0 and z <= pz.z1 then return true end
    end
    return false
  end

  for z = zStart, zTop - 2 do
    local rx, _, rot = towerRadii(z)
    local isPod = inPodZone(z)
    local coreR = isPod and math.max(3.8, rx * 0.68) or math.max(2.6, rx * 0.44)
    G.ellipticalSlice(t, cx, cyBase, z, coreR, coreR * 0.48, {
      angle = rot,
      shader = function(dx, dy, ang, r)
        local lit = dx < 0
        if isPod then
          -- Glazed inner sky-atrium pods peeking softly through the open steel lattice!
          local isFloor = (z % 4 == 0)
          if isFloor then
            return lit and C.steel_mid or C.steel_dark, nil
          end
          local winLit = (math.floor(dx) % 3 == 0) and (z % 2 == 1)
          return lit and C.window_glass or C.coal_mid, winLit and C.emit_gold or nil
        else
          -- Recessed dark concrete core shaft
          return lit and C.steel_dark or C.coal_deep, nil
        end
      end,
    })
  end

  -- PASS C: FRONT-HALF CRISSCROSS STEEL-LATTICE EXOSKELETON (wy >= -1.0)
  -- Sunlit left (SW: paper_cream / stone_sun / steel_light) -> shaded right (SE: steel_mid / steel_dark)
  -- Plus signature horizontal LED ring bands & diagonal festive gradient ribbons!
  for z = zStart, zTop do
    local f0 = (z - zStart) / bodyH
    local f1 = math.min(1.0, (z + 1 - zStart) / bodyH)
    local isRing = ((z - zStart) % 7 == 0)
    local isBrightBand = ((z - zStart) % 14 == 0) or ((z - zStart) % 14 == 1)

    -- Horizontal elliptical steel compression rings (with signature glowing Year-End LED bands!)
    if isRing or isBrightBand then
      local ledCol = ledColorForZ(z, 0.0)
      for k = 0, 72 do
        local phi = (k / 72.0) * math.pi * 2.0
        local sx, sy, wx, wy, rad = hyperPoint(z, phi, 1.0)
        if wy >= -1.0 then
          local nx = G.clamp(wx / math.max(rad, 1.0), -1.0, 1.0)
          local col
          if nx < -0.35 then col = C.paper_cream
          elseif nx < 0.15 then col = C.steel_light
          elseif nx < 0.55 then col = C.steel_mid
          else col = C.steel_dark end
          local nz = math.sqrt(math.max(0.15, 1.0 - nx * nx * 0.7))
          local nCol = G.packNormal(nx * 0.78, 0.16, nz)
          local em = isBrightBand and ledCol or ((k % 3 == 0) and ledCol or nil)
          putPx(t, sx, sy, col, nCol, em)
        end
      end
    end

    -- Front crisscross diagonal steel columns (+twist and -twist)
    if z < zTop then
      for c = 0, numCols - 1 do
        local basePhi = (c / numCols) * math.pi * 2.0
        for _, dir in ipairs({ 1, -1 }) do
          local phi0 = basePhi + dir * f0 * twistTotal
          local phi1 = basePhi + dir * f1 * twistTotal
          local x0, y0, wx0, wy0, rad = hyperPoint(z, phi0, 1.0)
          local x1, y1, _,   wy1      = hyperPoint(z + 1, phi1, 1.0)
          if wy0 >= -0.8 or wy1 >= -0.8 then
            local nx = G.clamp(wx0 / math.max(rad, 1.0), -1.0, 1.0)
            local col
            if nx < -0.45 then col = C.paper_cream
            elseif nx < -0.05 then col = C.stone_sun
            elseif nx < 0.35 then col = C.steel_light
            elseif nx < 0.70 then col = C.steel_mid
            else col = C.steel_dark end

            local nz = math.sqrt(math.max(0.15, 1.0 - nx * nx * 0.7))
            local nCol = G.packNormal(nx * 0.80, 0.14, nz)

            -- Signature luminous colorful DIAGONAL LATTICE RIBBONS + Year-End gold/rainbow accent bands!
            -- (Matches references/canton_tower_night_lights.jpg where each helical steel rib carries rainbow light!)
            local ribPhase = (c / numCols) * 6.0 + dir * 0.35
            local em = nil
            if (c % 2 == 0) or (z % 3 == 0) or (math.abs(nx) > 0.72) then
              em = ledColorForZ(z, ribPhase)
            end
            drawStroke(t, x0, y0, x1, y1, col, nCol, em, 1)
          end
        end
      end
    end
  end

  -- 3. ICONIC TILTED ELLIPTICAL OPEN-AIR OBSERVATION DECK & BUBBLE TRAM (z = 136..142)
  --    Tilted ~10 deg (left/SW higher by +3px, right/SE lower by -2px) — unmistakable Canton Tower crown!
  do
    local deckRx, deckRy = 14.5, 7.2
    -- Deck rim skirt & open-air observation terrace
    for layer = 0, 3 do
      local zL = 136 + layer
      for dy = -9, 9 do
        for dx = -16, 16 do
          local nx = dx / deckRx
          local ny = dy / deckRy
          local r2 = nx * nx + ny * ny
          if r2 <= 1.0 then
            -- Iconic slanted roof tilt: left side rises +2.5px, right side dips -2.0px
            local tiltZ = -dx * 0.16
            local sx = math.floor(cx + dx + 0.5)
            local sy = math.floor(cyBase + dy - (zL + tiltZ) + 0.5)
            local isRim = (r2 >= 0.72)
            if layer < 3 then
              if isRim and dy >= -1 then
                local col = (dx < 0) and C.paper_cream or C.steel_light
                local em = (layer == 2) and C.emit_core or C.festive_gold
                putPx(t, sx, sy, col, (dx < 0) and G.NORM_WALL_SW or G.NORM_WALL_SE, em)
              end
            else
              -- Top deck surface: pale stone outer track + recessed glass sky garden
              local col, em
              if r2 >= 0.76 then
                col = (dx < 0) and C.paper_ivory or C.stone_crown
                em = (r2 >= 0.88) and C.crystal_hi or nil
              elseif r2 >= 0.36 then
                col = ((dx + dy) % 3 == 0) and C.glass_tint or C.steel_mid
                em = ((dx + dy) % 5 == 0) and C.emit_gold or nil
              else
                col = C.steel_light
              end
              putPx(t, sx, sy, col, G.NORM_TOP, em)
            end
          end
        end
      end
    end

    -- 10 Crisp Horizontal Rim Bubble-Tram Ferris Wheel Capsules (450m open-air tilted deck rim!)
    for b = 0, 9 do
      local ang = (b / 10.0) * math.pi * 2.0 + 0.15
      local bdx = math.cos(ang) * (deckRx - 0.5)
      local bdy = math.sin(ang) * (deckRy - 0.3)
      local tiltZ = -bdx * 0.16
      local bx = math.floor(cx + bdx + 0.5)
      local by = math.floor(cyBase + bdy - (140 + tiltZ) + 0.5)
      -- Crisp horizontal Ferris bubble capsule with warm-white & crystal glow
      putPx(t, bx - 1, by,     C.steel_light, G.NORM_WALL_SW, C.festive_gold)
      putPx(t, bx,     by,     C.paper_ivory, G.NORM_TOP,     C.emit_core)
      putPx(t, bx + 1, by,     C.crystal_hi,  G.NORM_CAMERA,  C.neon_cyan)
      putPx(t, bx,     by - 1, C.paper_ivory, G.NORM_TOP,     C.emit_core)
    end
  end

  -- 4. SLENDER RED-AND-WHITE RINGED ANTENNA MAST (z = 140..184 -> total height ~184px!)
  do
    local zMast0 = 140
    local zMastTop = 184
    for z = zMast0, zMastTop do
      local frac = (z - zMast0) / (zMastTop - zMast0)
      local sy = cyBase - z
      -- Alternating iconic crimson-red and ivory-white aviation bands
      local isRedBand = (math.floor((z - zMast0) / 5) % 2 == 1)
      local halfW = (frac < 0.28) and 2 or ((frac < 0.62) and 1 or 0)

      for dx = -halfW, halfW do
        local col, nCol, em
        if isRedBand then
          col = (dx <= 0) and C.festive_crimson or C.terra_deep
          em = (dx == 0 and z % 2 == 0) and C.festive_crimson or nil
        else
          col = (dx < 0) and C.paper_ivory or ((dx == 0) and C.paper_cream or C.steel_light)
          em = (dx == 0 and z % 3 == 0) and C.emit_core or nil
        end
        nCol = (dx < 0) and G.NORM_WALL_SW or ((dx > 0) and G.NORM_WALL_SE or G.NORM_CAMERA)
        putPx(t, cx + dx, sy, col, nCol, em)
      end

      -- Two crisp miniature maintenance rings along the mast
      if z == 152 or z == 165 then
        local rw = (z == 152) and 4 or 3
        for dx = -rw, rw do
          putPx(t, cx + dx, sy, (dx <= 0) and C.paper_ivory or C.steel_light, G.NORM_TOP, C.emit_core)
        end
      end
    end

    -- Crisp Aviation Beacon Tip at z = 184..185 (unmistakable glowing needle crown!)
    putPx(t, cx, cyBase - zMastTop,     C.festive_crimson, G.NORM_TOP, C.festive_crimson)
    putPx(t, cx, cyBase - zMastTop - 1, C.paper_ivory,     G.NORM_TOP, C.emit_core)
  end

  -- 5. Subtropical plaza accent greenery around the lower granite corners
  local k1x, k1y = G.proj(ox, oy, 7, 38, 3)
  local k2x, k2y = G.proj(ox, oy, 39, 36, 3)
  G.tropicalTree(t, k1x, k1y, "kapok", { scale = 0.45, seed = 71 })
  G.tropicalTree(t, k2x, k2y, "palm",  { scale = 0.50, seed = 83 })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "canton_tower", ax, ay, {
    footprint = { 3, 3 },
    grid = { 22, 41 },
  })
end

-- ============================================================================
-- 8. GUANGZHOU MUSEUM OF ART NEW HALL (广州艺术博物院新馆 · "水中木棉")
--    Layered Blooming Kapok Flower Petals Rising From a Reflecting Pool
--    Canvas: 128x88, Anchor: (64, 80), Footprint: [4, 3], Grid: [23, 45]
-- ============================================================================
local function buildGzArtMuseum()
  local W, H = 128, 88
  local ax, ay = 64, 80
  local spanU, spanV = 56, 42
  local ox, oy = centeredOrigin(ax, ay, spanU, spanV)
  local t = G.newTriple(W, H)

  -- 1. Chamfered Granite Reflecting Pool Basin ("水中")
  cleanBox(t, ox, oy, 0, 0, spanU, spanV, 0, 2, {
    sw = C.stone_mid,
    se = C.stone_shade,
    top = function(uRel, vRel)
      local rim = (uRel <= 3 or vRel <= 3 or uRel >= spanU - 3 or vRel >= spanV - 3)
      if rim then
        return (uRel <= 3 or vRel <= 3) and C.stone_crown or C.stone_sun, nil, G.NORM_TOP
      end
      -- Sleek pale-stone pedestrian entry bridge on SW edge
      if uRel >= 24 and uRel <= 32 and vRel >= spanV - 14 then
        return C.stone_crown, nil, G.NORM_TOP
      end
      -- Serene turquoise-jade reflecting pool with subtle shimmer
      local rip = ((uRel * 2 + vRel * 3) % 13 == 0)
      local col = rip and C.water_bright or (((uRel + vRel) % 5 == 0) and C.water_sun or C.pearl_jade_mid)
      return col, nil, G.NORM_TOP
    end,
    chamfer = 6,
  })

  local cx, cy = G.proj(ox, oy, spanU * 0.5, spanV * 0.5, 2)

  -- 2. Subtle shadow & low glazed base ring nestled beneath the blooming petals
  fillDisc(t, cx, cy + 1, 27, 13.5, C.pearl_jade_deep, G.NORM_TOP)
  for z = 0, 2 do
    G.ellipticalSlice(t, cx, cy, z, 20, 10.0, {
      shader = function(dx, dy, ang, r)
        if r < 0.85 and z < 2 then return nil end
        local isSeam = (math.floor((ang + math.pi) * 5) % 2 == 0)
        return isSeam and C.steel_mid or C.window_glass, (z == 1) and C.emit_orange or nil
      end,
    })
  end

  -- 3. LAYERED BLOOMING KAPOK FLOWER PETALS ("盛放的英雄木棉", z = 3..22)
  -- Helper to sculpt one outward-flaring curved kapok petal at azimuth angle `ang`
  -- Drawn back-to-front by painter's depth (sin(ang) ascending)!
  local function drawKapokPetal(ang, radiusOut, widthAng, zBase, zTip, tier)
    local ca, sa = math.cos(ang), math.sin(ang)
    local litFactor = -ca * 0.65 - sa * 0.35 -- upper-left sun!

    -- Petal vertices in 2:1 screen space (curved blooming silhouette!)
    local rInner = (tier == 1) and 9.0 or 5.5
    local aL, aR = ang - widthAng, ang + widthAng
    local aMidL, aMidR = ang - widthAng * 0.72, ang + widthAng * 0.72

    local pBaseL = { cx + math.cos(aL) * rInner,       cy + math.sin(aL) * rInner * 0.5 - zBase }
    local pBaseR = { cx + math.cos(aR) * rInner,       cy + math.sin(aR) * rInner * 0.5 - zBase }
    local pMidL  = { cx + math.cos(aMidL) * (radiusOut * 0.82), cy + math.sin(aMidL) * (radiusOut * 0.82) * 0.5 - (zBase + (zTip - zBase) * 0.58) }
    local pMidR  = { cx + math.cos(aMidR) * (radiusOut * 0.82), cy + math.sin(aMidR) * (radiusOut * 0.82) * 0.5 - (zBase + (zTip - zBase) * 0.58) }
    local pTip   = { cx + ca * radiusOut,              cy + sa * radiusOut * 0.5 - zTip }
    -- Central petal spine point (lifted slightly for lush 3D cup curvature)
    local pSpine = { cx + ca * (radiusOut * 0.55),     cy + sa * (radiusOut * 0.55) * 0.5 - (zBase + (zTip - zBase) * 0.68) }

    local nVec = G.packNormal(ca * 0.55, 0.58, math.max(0.25, 0.60 + sa * 0.25))
    -- Authentic K3.2 CHAMPAGNE IVORY-WHITE PEARLESCENT SCALED FACADE (no blue glass!)
    local colLit    = (litFactor > 0.15) and C.paper_ivory or ((litFactor > -0.25) and C.paper_cream or C.plaster_sun)
    local colShade  = (litFactor > 0.15) and C.stone_crown or ((litFactor > -0.25) and C.stone_sun or C.plaster_mid)
    local colScaleH = (litFactor > 0.0)  and C.paper_ivory or C.stone_crown
    local colScaleS = (litFactor > 0.0)  and C.stone_light or C.stone_mid

    -- Lower cupped petal body (champagne pearl fish-scale mosaic + warm amber glow from petal base!)
    fillPoly(t, { pBaseL, pMidL, pSpine, pMidR, pBaseR }, colShade, nVec, nil, function(px, py)
      -- Fine Lingnan fish-scale photovoltaic champagne-pearl tiles (21,008 scales!)
      local scaleHi  = ((px + py) % 4 == 0) and ((px - py) % 4 == 0)
      local scaleRim = ((px + py * 2) % 5 == 0)
      local ddx = px - cx
      local ddy = (py - (cy - zBase)) * 2.0
      local distCenter = math.sqrt(ddx * ddx + ddy * ddy)
      local isInnerGlow = (distCenter < rInner + 6.5) and (py > cy - zBase - 5)
      local col = scaleHi and colScaleH or (scaleRim and colScaleS or colShade)
      local em = isInnerGlow and C.emit_gold or nil
      return col, nVec, em
    end)

    -- Upper sunlit champagne-ivory petal crown flaring cleanly outward
    fillPoly(t, { pMidL, pTip, pMidR, pSpine }, colLit, G.NORM_TOP, nil, function(px, py)
      local isScale = ((px - py) % 5 == 0) and ((px + py) % 3 == 0)
      local isVein  = ((px + py) % 7 == 0)
      local col = isScale and C.paper_ivory or (isVein and C.stone_sun or colLit)
      return col, G.NORM_TOP, nil
    end)

    -- Crisp warm amber light line glowing cleanly along the recessed gap between champagne petals
    drawStroke(t, pBaseL[1], pBaseL[2], pMidL[1], pMidL[2], C.stone_sun, nVec, C.emit_orange, 1)
    drawStroke(t, pBaseR[1], pBaseR[2], pMidR[1], pMidR[2], C.stone_mid, nVec, C.emit_gold,   1)
    -- Crisp bright pearlescent ivory outer petal rim
    drawStroke(t, pMidL[1], pMidL[2], pTip[1], pTip[2], C.paper_ivory, G.NORM_TOP)
    drawStroke(t, pTip[1],  pTip[2],  pMidR[1], pMidR[2], C.paper_cream, G.NORM_TOP)
  end

  -- Build two concentric rings of 5 blooming petals, sorted strictly back-to-front by sin(ang)!
  local petals = {}
  -- Outer 5 wide petals (z = 2..16, embracing the glazed base & flaring gracefully over the water!)
  for i = 0, 4 do
    local a = -math.pi * 0.5 + i * (math.pi * 2.0 / 5.0) + 0.18
    table.insert(petals, { ang = a, r = 27.5, w = 0.62, zb = 2, zt = 16, tier = 1, sort = math.sin(a) - 0.15 })
  end
  -- Inner 5 taller blooming petals (z = 8..22, offset by 36 deg like a real kapok flower!)
  for i = 0, 4 do
    local a = -math.pi * 0.5 + (i + 0.5) * (math.pi * 2.0 / 5.0) + 0.18
    table.insert(petals, { ang = a, r = 18.5, w = 0.56, zb = 8, zt = 22, tier = 2, sort = math.sin(a) + 0.20 })
  end
  table.sort(petals, function(a, b) return a.sort < b.sort end)

  for _, p in ipairs(petals) do
    drawKapokPetal(p.ang, p.r, p.w, p.zb, p.zt, p.tier)
  end

  -- 4. Central Luminous Champagne Glass Atrium Skylight Heart (z = 18..22)
  fillDisc(t, cx, cy - 17, 7.5, 3.8, C.paper_ivory, G.NORM_TOP, C.emit_core, function(x, y, nx, ny, r)
    if r > 0.78 then return C.paper_ivory, G.NORM_TOP, C.emit_gold end
    local rib = (math.abs(nx) < 0.14 or math.abs(ny) < 0.18)
    if rib then return C.stone_sun, G.NORM_TOP, nil end
    return C.paper_cream, G.NORM_TOP, C.emit_core
  end)

  -- Subtle warm reflected glow dots on the turquoise reflecting pool water
  for i = 0, 5 do
    local a = 0.35 + i * 0.48
    local rx = math.floor(cx + math.cos(a) * 24 + 0.5)
    local ry = math.floor(cy + math.sin(a) * 12 + 0.5)
    putEmitOnly(t, rx, ry, C.emit_gold)
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gz_art_museum", ax, ay, {
    footprint = { 4, 3 },
    grid = { 23, 45 },
  })
end

-- ============================================================================
-- 9. PARTY PIER (珠江琶醍) — Red-Brick Malt Silos, Brewery Lofts & Bar Lights
--    Canvas: 144x88, Anchor: (72, 78), Footprint: [5, 2], Grid: [40, 38]
-- ============================================================================
local function buildPartyPier()
  local W, H = 144, 88
  local ax, ay = 72, 78
  local spanU, spanV = 76, 30
  local ox, oy = centeredOrigin(ax, ay, spanU, spanV)
  local t = G.newTriple(W, H)

  -- 1. Stone River Quay + Warm Riverside Timber Boardwalk Deck (z = 0..3)
  --    North edge (v = 0..10) faces the Pearl River with timber terrace bars & patio decks!
  cleanBox(t, ox, oy, 0, 0, spanU, spanV, 0, 3, {
    sw = C.stone_mid,
    se = C.stone_shade,
    top = function(uRel, vRel)
      if vRel <= 10 then
        -- Riverside timber bar deck planks facing the Pearl River
        local plank = (uRel % 3 == 0)
        return plank and C.timber_mid or C.timber_warm, nil, G.NORM_TOP
      end
      -- Cobblestone / brick courtyard behind the lofts
      local cobble = ((math.floor(uRel / 4) + math.floor(vRel / 4)) % 2 == 0)
      return cobble and C.stone_light or C.stone_mid, nil, G.NORM_TOP
    end,
    chamfer = 2,
  })

  -- 2. INDUSTRIAL-CHIC RED-BRICK MALT SILOS (West wing, u = 6..26, v = 10..26)
  --    Red-brick heritage base podium + 3 iconic cylindrical steel/brick malt silo towers!
  cleanBox(t, ox, oy, 4, 11, 28, 27, 3, 9, {
    sw = function(rel, zRel)
      local win = (zRel >= 2 and zRel <= 4 and rel % 6 >= 2 and rel % 6 <= 4)
      if win then return C.window_glass, C.emit_gold, G.NORM_WALL_SW end
      return (zRel % 2 == 0) and C.brick_warm or C.terra_mid, nil, G.NORM_WALL_SW
    end,
    se = function(rel, zRel)
      local win = (zRel >= 2 and zRel <= 4 and rel % 5 >= 2 and rel % 5 <= 3)
      if win then return C.steel_dark, C.emit_orange, G.NORM_WALL_SE end
      return (zRel % 2 == 0) and C.terra_shade or C.terra_deep, nil, G.NORM_WALL_SE
    end,
    top = C.slate_mid,
  })

  -- Three cylindrical brewery malt silos rising cleanly above the brick podium (z = 9..22)
  local silos = {
    { u = 10, v = 17, r = 5.2, h = 13, isBrick = false },
    { u = 17, v = 19, r = 5.2, h = 14, isBrick = true  },
    { u = 23, v = 21, r = 4.8, h = 12, isBrick = false },
  }
  for _, s in ipairs(silos) do
    local scx, scy = G.proj(ox, oy, s.u, s.v, 9)
    for z = 0, s.h do
      local rad = (z >= s.h - 2) and (s.r * (1.0 - (z - (s.h - 2)) * 0.28)) or s.r
      G.ellipticalSlice(t, scx, scy, z, rad, rad * 0.5, {
        shader = function(dx, dy, ang, r)
          local isTop = (z == s.h)
          local isRing = (z % 4 == 0)
          if isTop then return C.steel_light, nil, 0.0, 0.78, 0.62 end
          if s.isBrick then
            local col = (dx < -1) and C.terra_sun or ((dx < 2) and C.brick_warm or C.terra_deep)
            if isRing then col = C.steel_mid end
            local em = (z == s.h - 3 and dx == 0) and C.festive_gold or nil
            return col, em
          else
            local col = (dx < -1) and C.paper_cream or ((dx < 2) and C.steel_light or C.steel_dark)
            if isRing then col = C.steel_dark end
            return col, nil
          end
        end,
      })
    end
  end
  -- Elevated steel catwalk linking the 3 malt silos
  strokeIsoLine(t, ox, oy, 10, 17, 21, 23, 21, 20, C.steel_light, G.NORM_TOP, nil, 1)

  -- 3. CONVERTED RED-BRICK BREWERY LOFT WAREHOUSES (Center & East wings, u = 30..72)
  --    (a) Central Main Brewery Hall (u = 31..53, v = 10..27, z = 3..14) with sawtooth skylights
  cleanBox(t, ox, oy, 31, 10, 53, 27, 3, 13, {
    sw = function(rel, zRel)
      -- Tall arched industrial loft bar windows glowing warmly at night!
      local inBay = (rel % 6 >= 1 and rel % 6 <= 4)
      local inWin = inBay and (zRel >= 2 and zRel <= 8)
      if inWin then
        local mullion = (zRel == 5) or (rel % 6 == 2 and zRel == 8)
        if mullion then return C.steel_dark, nil, G.NORM_WALL_SW end
        local em = (zRel <= 4) and C.emit_core or C.emit_gold
        return C.window_glass, em, G.NORM_WALL_SW
      end
      local mortar = (zRel % 3 == 0 and rel % 4 == 0)
      return mortar and C.terra_shade or C.brick_warm, nil, G.NORM_WALL_SW
    end,
    se = function(rel, zRel)
      local inBay = (rel % 5 >= 1 and rel % 5 <= 3)
      local inWin = inBay and (zRel >= 2 and zRel <= 7)
      if inWin then
        return C.steel_dark, C.emit_orange, G.NORM_WALL_SE
      end
      return (zRel % 2 == 0) and C.terra_shade or C.terra_deep, nil, G.NORM_WALL_SE
    end,
    top = C.slate_dark,
  })

  -- Iconic sawtooth industrial roof ridges with north-facing clerestory skylights
  for bay = 0, 2 do
    local uB0 = 32 + bay * 7
    local uB1 = uB0 + 5
    for dz = 1, 3 do
      cleanBox(t, ox, oy, uB0 + dz, 11, uB1, 26, 13 + dz - 1, 13 + dz, {
        sw = C.terra_mid,
        se = (dz == 2) and C.glass_tint or C.slate_mid,
        top = (dz == 3) and C.slate_light or C.slate_mid,
      })
    end
  end

  --    (b) Eastern Riverside Glass-and-Brick Bar Loft (u = 55..73, v = 11..26, z = 3..11)
  cleanBox(t, ox, oy, 55, 11, 73, 26, 3, 11, {
    sw = function(rel, zRel)
      local isWin = (rel >= 2 and rel <= 15 and zRel >= 1 and zRel <= 6 and rel % 4 ~= 0)
      if isWin then
        return C.glass_tint, (zRel >= 2 and zRel <= 5) and C.emit_gold or C.emit_orange, G.NORM_WALL_SW
      end
      return C.terra_sun, nil, G.NORM_WALL_SW
    end,
    se = function(rel, zRel)
      local isWin = (rel >= 3 and rel <= 12 and zRel >= 2 and zRel <= 5 and rel % 4 ~= 0)
      if isWin then return C.window_glass, C.emit_orange, G.NORM_WALL_SE end
      return C.terra_shade, nil, G.NORM_WALL_SE
    end,
    top = function(uRel, vRel)
      -- Open-air rooftop cocktail terrace with warm pergola rim!
      local edge = (uRel <= 1 or vRel <= 1 or uRel >= 17 or vRel >= 14)
      return edge and C.timber_warm or C.ochre_mid, nil, G.NORM_TOP
    end,
  })

  -- Miniature heritage brick smokestack rising at the back-east corner (z = 11..21)
  cleanBox(t, ox, oy, 68, 12, 71, 15, 11, 21, {
    sw = function(_, zRel) return (zRel >= 8) and C.stone_crown or C.brick_warm end,
    se = function(_, zRel) return (zRel >= 8) and C.stone_mid or C.terra_deep end,
    top = C.coal_mid,
  })

  -- 4. RIVERSIDE BAR PATIO AWNINGS & FESTIVE STRUNG WARM-AMBER FAIRY LIGHTS!
  -- Striped crimson-and-cream riverside patio canopies sitting cleanly on the timber boardwalk (v = 3..7)
  for _, au in ipairs({ 14, 34, 46, 60 }) do
    cleanBox(t, ox, oy, au, 3, au + 6, 7, 6, 7, {
      sw = C.awning_red,
      se = C.terra_deep,
      top = function(uRel) return (uRel % 2 == 0) and C.awning_red or C.paper_cream end,
    })
    -- Thin pergola corner posts down to deck
    strokeIsoLine(t, ox, oy, au,     3, 3, au,     3, 6, C.timber_dark, G.NORM_CAMERA)
    strokeIsoLine(t, ox, oy, au + 6, 3, 3, au + 6, 3, 6, C.timber_dark, G.NORM_CAMERA)
  end

  -- Festive strung warm-amber bar lights draped along the riverside timber boardwalk!
  local postUs = { 4, 16, 28, 40, 52, 64, 73 }
  for i, pu in ipairs(postUs) do
    local px, py0 = G.proj(ox, oy, pu, 2, 3)
    -- Dark steel lamp post
    for z = 0, 5 do
      putPx(t, px, py0 - z, C.steel_dark, G.NORM_CAMERA)
    end
    putPx(t, px, py0 - 6, C.festive_gold, G.NORM_TOP, C.emit_core)

    -- Draped catenary string of glowing warm-amber & festive-crimson bistro bulbs!
    if i < #postUs then
      local nextU = postUs[i + 1]
      local nx, ny0 = G.proj(ox, oy, nextU, 2, 3)
      for step = 1, 5 do
        local f = step / 6.0
        local sag = math.sin(f * math.pi) * 2.2
        local bx = math.floor(G.lerp(px, nx, f) + 0.5)
        local by = math.floor(G.lerp(py0 - 5, ny0 - 5, f) + sag + 0.5)
        local bulbCol = (step == 3) and C.emit_core or ((step % 2 == 0) and C.festive_gold or C.emit_orange)
        putPx(t, bx, by, bulbCol, G.NORM_CAMERA, bulbCol)
      end
    end
  end

  -- Extra warm terrace fairy lights glowing along the front courtyard wall
  for u = 8, 70, 5 do
    local fx, fy = G.proj(ox, oy, u, 28, 5)
    putEmitOnly(t, fx, fy, (u % 10 == 0) and C.emit_core or C.emit_gold)
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "party_pier", ax, ay, {
    footprint = { 5, 2 },
    grid = { 40, 38 },
  })
end

-- ============================================================================
-- Execute All 9 South & Pearl River Landmarks
-- ============================================================================
buildOperaHouse()
buildGdMuseum()
buildHaixinsha()
buildGzBridge()
buildHaixinBridge()
buildLiedeBridge()
buildCantonTower()
buildGzArtMuseum()
buildPartyPier()
print("[build_gz_south] Built all 9 southern & Pearl River Guangzhou landmarks successfully!")
