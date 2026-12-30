-- build_gz_flanks_south.lua — Guangzhou New Central Axis Flank Landmarks (F16–F25)
--
-- Crafts the 10 authentic K3.2 East Zhujiang New Town, Liede & Pearl River South Bank
-- flank landmarks in `gz-diorama/` matching `flank_landmarks_spec.json` 1:1:
--   F16. leatop_plaza          (72x128, anchor 38,110) — Helmut Jahn sloped crystal crown + B05 Bank of Guangzhou
--   F17. global_city_square    (56x120, anchor 28,104) — 45° diamond tower + vertical ribs + "Golden Eyes"
--   F18. gt_land_winter        (88x104, anchor 44,82)  — Twin diamond towers + curved 18F wing + 6F sky garden
--   F19. igc_tianhui           (88x104, anchor 44,86)  — Diamond-faceted igc mall + Tianying East/West + Conrad
--   F20. liede_ancestral_halls (72x48,  anchor 36,32)  — 5 Lingnan wok-ear grey-brick halls + green eaves + creek
--   F21. ifp_twin_sails        (48x96,  anchor 24,74)  — Narrow twin-sail marine-blue glass tower (<=20px wide)
--   F22. media_harbour         (88x80,  anchor 44,58)  — GMP twin Rubik's Cubes + riverfront LED media mesh
--   F23. chigang_pagoda        (40x72,  anchor 20,50)  — Ming Dynasty 9-story octagonal pagoda + red-sandstone base
--   F24. regal_riviera         (72x72,  anchor 36,54)  — 3 cream European residential towers + mansard & white domes
--   F25. huabang_skybridge     (72x88,  anchor 36,66)  — Twin waterfront towers + 134.5m "Pazhou Living Room" bridge

local here = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
local G = dofile(app.fs.joinPath(here, "gz_lib.lua"))
local _, C = G.init()

-- ============================================================================
-- Local Occlusion-Safe Drawing Helpers
-- ============================================================================

local function putPx(triple, sx, sy, col, normCol, emitCol)
  if col == nil then return end
  sx, sy = math.floor(sx + 0.5), math.floor(sy + 0.5)
  G.px(triple.day, sx, sy, col)
  if normCol ~= nil then G.px(triple.norm, sx, sy, normCol) end
  if emitCol ~= nil then
    G.px(triple.emit, sx, sy, emitCol)
  else
    G.px(triple.emit, sx, sy, G.TRANSPARENT)
  end
end

local function putEmitOnly(triple, sx, sy, emitCol)
  if not emitCol then return end
  sx, sy = math.floor(sx + 0.5), math.floor(sy + 0.5)
  local dc = G.getPx(triple.day, sx, sy)
  if G.isOpaque(dc) and dc ~= C.ink and dc ~= C.ink_deep then
    G.px(triple.emit, sx, sy, emitCol)
  end
end

local function drawStroke(triple, x0, y0, x1, y1, col, normCol, emitCol)
  x0, y0 = math.floor(x0 + 0.5), math.floor(y0 + 0.5)
  x1, y1 = math.floor(x1 + 0.5), math.floor(y1 + 0.5)
  local dx = math.abs(x1 - x0)
  local sx = x0 < x1 and 1 or -1
  local dy = -math.abs(y1 - y0)
  local sy = y0 < y1 and 1 or -1
  local err = dx + dy
  while true do
    putPx(triple, x0, y0, col, normCol, emitCol)
    if x0 == x1 and y0 == y1 then break end
    local e2 = 2 * err
    if e2 >= dy then err = err + dy; x0 = x0 + sx end
    if e2 <= dx then err = err + dx; y0 = y0 + sy end
  end
end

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

-- Crisp 2:1 isometric prism centered at screen base point (cx, cy) with half-spans (hu, hv),
-- height range z0..z1, optional sloped roof zSlope(uRel, vRel), and occlusion-safe per-face shaders!
-- u runs [-hu..+hu] along SE (+1, +0.5), v runs [-hv..+hv] along SW (-1, +0.5).
local function isoPrism(triple, cx, cy, hu, hv, z0, z1, opts)
  opts = opts or {}
  local swMat  = opts.sw  or C.steel_light
  local seMat  = opts.se  or C.steel_mid
  local topMat = opts.top or C.stone_crown
  local ch     = opts.chamfer or 0
  local roofZ  = opts.roofZ -- optional function(u, v) -> zTop at (u, v)

  local function getTopZ(u, v)
    if roofZ then return math.floor(roofZ(u, v) + 0.5) end
    return z1
  end

  local function evalMat(mat, a, b, u, v, z, sx, sy, defNorm)
    if type(mat) == "function" then
      local col, em, nm = mat(a, b, u, v, z, sx, sy)
      return col, em, nm or defNorm
    end
    return mat, nil, defNorm
  end

  -- SW face (v = +hv, u in -hu+ch .. hu-ch)
  for u = -hu + ch, hu - ch do
    local sx = cx + (u - hv)
    local sy0 = cy + math.floor((u + hv) / 2)
    local zTop = getTopZ(u, hv)
    for z = z0, zTop do
      local sy = sy0 - z
      local col, em, nm = evalMat(swMat, u + hu, z - z0, u, hv, z, sx, sy, G.NORM_WALL_SW)
      if col then putPx(triple, sx, sy, col, nm, em) end
    end
  end

  -- SE face (u = +hu, v in -hv+ch .. hv-ch)
  for v = -hv + ch, hv - ch do
    local sx = cx + (hu - v)
    local sy0 = cy + math.floor((hu + v) / 2)
    local zTop = getTopZ(hu, v)
    for z = z0, zTop do
      local sy = sy0 - z
      local col, em, nm = evalMat(seMat, v + hv, z - z0, hu, v, z, sx, sy, G.NORM_WALL_SE)
      if col then putPx(triple, sx, sy, col, nm, em) end
    end
  end

  -- Gap-free 45-degree South front chamfer face
  if ch > 0 then
    local chMat = opts.chamferFace or swMat
    local chNorm = G.packNormal(0.0, 0.08, 0.99)
    for i = 0, ch do
      local u = hu - ch + i
      local v = hv - i
      local sx = cx + (u - v)
      local sy0 = cy + math.floor((u + v) / 2)
      local zTop = getTopZ(u, v)
      for z = z0, zTop do
        local sy = sy0 - z
        local col, em, nm = evalMat(chMat, i, z - z0, u, v, z, sx, sy, chNorm)
        if col then
          putPx(triple, sx, sy, col, nm, em)
          if i < ch then putPx(triple, sx + 1, sy, col, nm, em) end
        end
      end
    end
  end

  -- Top / Sloped Roof deck (back-to-front in u+v so steep sloped roofs fill cleanly!)
  for sum = -hu - hv, hu + hv do
    for u = -hu, hu do
      local v = sum - u
      if v >= -hv and v <= hv then
        local inCh = ch > 0 and (
          ((u + hu) + (v + hv) < ch) or
          ((hu - u) + (v + hv) < ch) or
          ((u + hu) + (hv - v) < ch) or
          ((hu - u) + (hv - v) < ch)
        )
        if not inCh then
          local zTop = getTopZ(u, v)
          local sx = cx + (u - v)
          local sy = cy + math.floor((u + v) / 2) - zTop
          local col, em, nm = evalMat(topMat, u + hu, v + hv, u, v, zTop, sx, sy, G.NORM_TOP)
          if col then
            putPx(triple, sx, sy, col, nm, em)
            -- Fill 1px step vertically on steep sloped roofs so zero horizontal pinholes appear
            if roofZ then
              putPx(triple, sx, sy + 1, col, nm, em)
            end
          end
        end
      end
    end
  end

  -- Optional crisp front corner ridge highlight
  if opts.cornerCol and ch == 0 then
    local sx = cx + (hu - hv)
    local sy0 = cy + math.floor((hu + hv) / 2)
    local zTop = getTopZ(hu, hv)
    for z = z0, zTop do
      putPx(triple, sx, sy0 - z, opts.cornerCol, G.NORM_CAMERA, opts.cornerEmit)
    end
  end
end

-- Helper: crisp dark separation ink around an individual sub-building before compositing
-- (Draws ink ONLY on empty pixels adjacent to opaque pixels so overlapping sub-towers stay crisp)
local function softSepLine(triple, x0, y0, x1, y1)
  drawStroke(triple, x0, y0, x1, y1, C.ink_sepia, G.NORM_CAMERA)
end

-- ============================================================================
-- F16. LEATOP PLAZA (利通广场) + B05 BANK OF GUANGZHOU COMPANION (广州银行大厦)
--      Helmut Jahn steep single-slope crystal wedge crown + teal fish-scale diagrid
--      + subordinate 54px Bank of Guangzhou dark-blue grid & crimson bank sign!
--      Canvas: 72x128, Anchor: (38, 110)
-- ============================================================================
local function buildLeatopPlaza()
  local W, H = 72, 128
  local ax, ay = 38, 110
  local t = G.newTriple(W, H)

  -- 1. LEATOP PLAZA MAIN TOWER (at anchor 38,110; H = 88px, net width ~24px)
  --    Steep single-slope crystal glass roof rising from z=74 on SW-left to z=88 peak on NE-right!
  local hu, hv = 11, 11
  local function leatopRoofZ(u, v)
    -- Slopes dramatically from SW front-left (-hu..+hu, +hv) up to high crystal wedge edge at (-hv, +hu)!
    local f = G.clamp((u - v + hu + hv) / (2.0 * (hu + hv)), 0.0, 1.0)
    return 74.0 + 14.0 * f
  end

  local slopeNorm = G.packNormal(-0.34, 0.72, 0.60)
  isoPrism(t, ax, ay, hu, hv, 0, 88, {
    roofZ = leatopRoofZ,
    sw = function(rel, zRel, u, v, z)
      -- Tall airy 37.8m glazed lobby at base (z = 0..8)
      if z <= 8 then
        if rel % 4 == 0 then return C.steel_light, nil end
        if z == 8 then return C.steel_mid, nil end
        return C.crystal_mid, (z >= 2 and z <= 6) and C.emit_core or nil
      end
      -- Fish-scale shingled teal-blue glass with subtle diagonal steel cross-bracing!
      local isDiag = ((rel + z) % 8 == 0) or ((rel - z) % 8 == 0)
      local isVert = (rel % 4 == 0) or (rel == 0) or (rel == hu * 2)
      local zMax = math.floor(leatopRoofZ(u, v) + 0.5)
      if z >= zMax - 1 then
        return C.crystal_hi, C.neon_cyan
      end
      if isDiag then
        return C.steel_light, (z >= 68) and C.citic_teal_hi or nil
      end
      if isVert then
        return C.steel_mid, nil
      end
      local shingle = ((rel + z * 2) % 6 == 0)
      local col = shingle and C.crystal_mid or ((z % 5 == 0) and C.citic_teal_mid or C.citic_teal_dark)
      -- Restrained night office flecks + upper skylight glow
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 161) % 100
      local em = nil
      if h < 18 and z % 3 ~= 0 then
        em = (h < 6) and C.emit_core or C.emit_gold
      end
      return col, em
    end,
    se = function(rel, zRel, u, v, z)
      if z <= 8 then
        if rel % 4 == 0 then return C.steel_mid, nil end
        if z == 8 then return C.steel_dark, nil end
        return C.window_glass, (z >= 2 and z <= 6) and C.emit_gold or nil
      end
      local isDiag = ((rel + z) % 8 == 0) or ((rel - z) % 8 == 0)
      local isVert = (rel % 4 == 0) or (rel == 0) or (rel == hv * 2)
      local zMax = math.floor(leatopRoofZ(u, v) + 0.5)
      if z >= zMax - 1 then
        return C.citic_teal_hi, C.neon_cyan
      end
      if isDiag then return C.steel_mid, nil end
      if isVert then return C.steel_dark, nil end
      local shingle = ((rel + z * 2) % 7 == 0)
      local col = shingle and C.citic_teal_dark or C.pearl_jade_deep
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 167) % 100
      local em = (h < 16 and z % 3 ~= 0) and C.emit_gold or nil
      return col, em
    end,
    top = function(uRel, vRel, u, v, z)
      -- Steep single-slope crystalline glass wedge skylight!
      local isEdge = (uRel <= 1 or vRel <= 1 or uRel >= hu * 2 - 1 or vRel >= hv * 2 - 1)
      local isHighRidge = (u >= hu - 1 or v <= -hv + 1)
      if isHighRidge then
        return C.crystal_hi, C.neon_cyan, slopeNorm
      end
      if isEdge then
        return C.steel_light, C.citic_teal_hi, slopeNorm
      end
      local rib = ((uRel + vRel) % 4 == 0)
      if rib then return C.crystal_hi, nil, slopeNorm end
      local glint = ((uRel - vRel) % 5 == 0)
      return glint and C.crystal_mid or C.citic_teal_mid, ((uRel + vRel) % 6 == 0) and C.citic_teal_hi or nil, slopeNorm
    end,
    cornerCol = C.steel_light,
  })

  -- 2. OPTIONAL COMPANION B05: BANK OF GUANGZHOU TOWER (广州银行大厦)
  --    Painted cleanly in front-left of Leatop at rel = (-19.5, +13.4) -> base (19, 121), H = 54px!
  --    Dark-blue glass grid + bright pale vertical mullions + flat chamfer roof + iconic RED bank sign!
  local bx, by = 19, 118
  isoPrism(t, bx, by, 8, 8, 0, 54, {
    chamfer = 1,
    sw = function(rel, zRel, u, v, z)
      -- Crisp red Bank of Guangzhou top sign stripe (z = 49..51)
      if z >= 49 and z <= 51 and rel >= 3 and rel <= 12 then
        return C.festive_crimson, C.festive_crimson
      end
      -- Bright pale stone/aluminum vertical mullions dividing facade into 4 crisp bays!
      local isPilaster = (rel <= 1) or (rel >= 15) or (rel == 5) or (rel == 11)
      if isPilaster then
        return C.stone_light, (z % 7 == 0 and z > 10) and C.emit_core or nil
      end
      if z % 3 == 0 then return C.steel_dark, nil end
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 173) % 100
      return C.tunic_navy, (h < 22) and C.emit_gold or nil
    end,
    se = function(rel, zRel, u, v, z)
      if z >= 49 and z <= 51 and rel >= 3 and rel <= 11 then
        return C.mayor_crimson, C.festive_crimson
      end
      local isPilaster = (rel <= 1) or (rel >= 15) or (rel == 5) or (rel == 11)
      if isPilaster then return C.steel_light, nil end
      if z % 3 == 0 then return C.coal_mid, nil end
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 179) % 100
      return C.steel_dark, (h < 18) and C.emit_orange or nil
    end,
    top = function(uRel, vRel)
      local isRim = (uRel <= 1 or vRel <= 1 or uRel >= 15 or vRel >= 15)
      if isRim then return C.stone_crown, C.emit_core end
      -- Central rooftop mechanical box
      if uRel >= 5 and uRel <= 11 and vRel >= 5 and vRel <= 11 then
        return C.steel_dark, nil
      end
      return C.steel_mid, nil
    end,
  })
  -- Small rooftop mech penthouse on Bank of Guangzhou
  isoPrism(t, bx, by, 4, 4, 54, 56, { sw = C.steel_mid, se = C.steel_dark, top = C.steel_light })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "leatop_plaza", ax, ay, {
    footprint = { 2, 2 },
    world = { 135.5, -43.9 },
  })
end

-- ============================================================================
-- F17. GLOBAL METROPOLITAN PLAZA / IMP (环球都会广场)
--      45° rotated diamond-square footprint + dense multi-angle vertical aluminum ribs
--      + iconic dark-glass elliptical "Golden Eyes" (黄金眼) glowing amber at night!
--      Canvas: 56x120, Anchor: (28, 104)
-- ============================================================================
local function buildGlobalCitySquare()
  local W, H = 56, 120
  local ax, ay = 28, 104
  local t = G.newTriple(W, H)

  -- 45° rotated square footprint in 2:1 iso projects as a crisp symmetric screen diamond (◇)
  -- with its vertical front corner ridge dead-center at x = ax (28), width = 24px (rx = 12, ry = 6)!
  local rx, ry = 12, 6
  local Htot = 88

  -- Helper checking if pixel falls inside one of the 4 vertical elliptical "Golden Eye" cutouts
  -- on the upper-mid left/right faces (z in 52..76)!
  local function goldenEyeState(dx, z)
    -- Two vertical columns of 3 elliptical eyes on the SW-left and SE-right diamond facets
    local eyeCols = { -6, 6 }
    local eyeZs   = { 54, 64, 74 }
    for _, ex in ipairs(eyeCols) do
      for _, ez in ipairs(eyeZs) do
        local nx = (dx - ex) / 2.2
        local nz = (z - ez) / 3.4
        local r2 = nx * nx + nz * nz
        if r2 <= 0.58 then return "core" end
        if r2 <= 1.25 then return "rim" end
      end
    end
    return nil
  end

  -- 1. Draw the 45°-rotated diamond tower shaft (z = 0..88) with gentle sloped top crown
  for z = 0, Htot do
    local curRx = rx
    for dx = -curRx, curRx do
      -- Sloped chamfer crown top: left slightly lower (85), right peak (88)
      local zRoofAtX = Htot - math.floor((curRx - dx) / (2.0 * curRx + 0.1) * 3.0 + 0.5)
      if z <= zRoofAtX then
        -- Diamond front edge depth in screen y: front tip at dx=0 has dy = +ry, corners at dx=±curRx have dy = 0
        local dyFront = math.floor(ry * (1.0 - math.abs(dx) / math.max(1, curRx)) + 0.5)
        local sx = ax + dx
        local sy = ay + dyFront - z
        local isLeft = (dx < 0)
        local isCenterRidge = (dx == 0)
        local nCol = isCenterRidge and G.NORM_CAMERA or (isLeft and G.NORM_WALL_SW or G.NORM_WALL_SE)

        local eye = goldenEyeState(dx, z)
        local col, em
        if z <= 6 then
          -- Clean 6px glazed lobby plinth
          col = (dx % 3 == 0) and C.steel_light or (isLeft and C.glass_tint or C.window_glass)
          em = (z >= 1 and z <= 4 and dx % 3 ~= 0) and C.emit_gold or nil
        elseif eye == "core" then
          -- Dark recessed glass core of the "Golden Eye"
          col = C.opera_charcoal
          em = nil
        elseif eye == "rim" then
          -- Iconic champagne-gold elliptical rim glowing brightly at night!
          col = isLeft and C.ochre_light or C.ochre_mid
          em = C.festive_gold
        elseif z >= zRoofAtX - 1 then
          -- Crisp crown parapet trim
          col = isLeft and C.paper_cream or C.steel_light
          em = C.emit_gold
        elseif isCenterRidge then
          col = C.paper_cream
          em = (z % 4 == 0) and C.emit_core or nil
        else
          -- Dense multi-angle vertical aluminum shading fins over cool blue-grey glass!
          local isFin = (math.abs(dx) % 2 == 0)
          if isFin then
            local glint = ((math.abs(dx) + math.floor(z / 12)) % 4 == 0)
            col = isLeft and (glint and C.paper_cream or C.steel_light) or (glint and C.steel_light or C.steel_mid)
            em = (math.abs(dx) == 4 or math.abs(dx) == 8) and (z % 5 == 0) and C.emit_core or nil
          else
            col = isLeft and C.glass_tint or C.window_glass
            local h = G.hash(dx + 20, math.floor(z / 3), 181) % 100
            em = (h < 18 and z % 3 ~= 0) and (isLeft and C.emit_core or C.emit_gold) or nil
          end
        end
        putPx(t, sx, sy, col, nCol, em)
      end
    end
  end

  -- 2. Crisp 45°-rotated diamond top roof deck (slightly tilted chamfered crown, no spire)
  local topRx, topRy = rx, ry
  for dy = -topRy, topRy do
    for dx = -topRx, topRx do
      if math.abs(dx) / topRx + math.abs(dy) / topRy <= 1.02 then
        local zRoofAtX = Htot - math.floor((topRx - dx) / (2.0 * topRx + 0.1) * 3.0 + 0.5)
        local sx = ax + dx
        local sy = ay + dy - zRoofAtX
        local isEdge = (math.abs(dx) / topRx + math.abs(dy) / topRy >= 0.78)
        local col = isEdge and C.paper_cream or ((dx + dy) % 3 == 0 and C.steel_mid or C.steel_dark)
        local em = isEdge and C.emit_gold or nil
        putPx(t, sx, sy, col, G.NORM_TOP, em)
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "global_city_square", ax, ay, {
    footprint = { 2, 2 },
    world = { -23.4, 69.0 },
  })
end

-- ============================================================================
-- F18. GT LAND PLAZA · WINTER (高德置地广场·冬)
--      Composite: Curved 18F Apartment Wing (28px) + Tower G North (60px)
--      + 6F Podium w/ Elevated Emerald Roof Garden & 7F Skywalk + Tower H South (66px)
--      Canvas: 88x104, Anchor: (44, 82)
-- ============================================================================
local function buildGtLandWinter()
  local W, H = 88, 104
  local ax, ay = 44, 82
  local t = G.newTriple(W, H)

  -- Helper for faceted "diamond-cut" GT Land Winter glass tower
  local function paintWinterTower(cx, cy, hu, hv, hTot, seed)
    isoPrism(t, cx, cy, hu, hv, 0, hTot, {
      chamfer = 2,
      sw = function(rel, zRel, u, v, z)
        if z >= hTot - 2 then return C.paper_ivory, C.emit_gold end
        -- Subtle diagonal diamond-cut bevel facet gleams every 16px
        local isCut = ((rel + z) % 16 == 0)
        local isFin = (rel % 3 == 0)
        if isCut then return C.paper_ivory, nil end
        if isFin then return C.steel_light, nil end
        if z % 4 == 0 then return C.steel_mid, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed) % 100
        return (h % 3 == 0) and C.crystal_mid or C.glass_tint, (h < 22) and C.emit_gold or nil
      end,
      se = function(rel, zRel, u, v, z)
        if z >= hTot - 2 then return C.stone_sun, C.emit_gold end
        local isCut = ((rel - z) % 16 == 0)
        local isFin = (rel % 3 == 0)
        if isCut then return C.steel_light, nil end
        if isFin then return C.steel_mid, nil end
        if z % 4 == 0 then return C.steel_dark, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed + 17) % 100
        return C.window_glass, (h < 18) and C.emit_orange or nil
      end,
      top = function(uRel, vRel)
        local edge = (uRel <= 1 or vRel <= 1 or uRel >= hu * 2 - 1 or vRel >= hv * 2 - 1)
        return edge and C.paper_ivory or C.steel_mid, edge and C.emit_gold or nil
      end,
    })
  end

  -- 1. Back-Left: Curved 18F Serviced Apartment Wing at rel=(-9.4, -6.8) -> (35, 75), H = 28px
  --    3 staggered curved crescent segments hugging behind Tower H!
  for seg = -1, 1 do
    local sx = 35 + seg * 7
    local sy = 75 + math.abs(seg) * 2
    isoPrism(t, sx, sy, 5, 4, 0, 28, {
      sw = function(rel, zRel, u, v, z)
        if z % 3 == 0 then return C.stone_crown, nil end
        local h = G.hash(rel + seg * 5, math.floor(z / 3), 191) % 100
        return C.window_glass, (h < 35) and C.emit_gold or nil
      end,
      se = function(rel, zRel, u, v, z)
        if z % 3 == 0 then return C.stone_mid, nil end
        return C.steel_dark, (z % 6 == 1) and C.emit_orange or nil
      end,
      top = C.stone_sun,
    })
  end

  -- 2. Back-Right: Tower G (North, 206.8m) at rel=(+19.7, -2.2) -> (64, 80), H = 60px
  paintWinterTower(64, 80, 9, 9, 60, 201)

  -- 3. Sweeping 6F Podium + Iconic Elevated 6F EMERALD ROOF GARDEN & 7F Skywalk!
  isoPrism(t, ax + 3, ay + 1, 19, 12, 0, 10, {
    chamfer = 3,
    sw = function(rel, zRel, u, v, z)
      if z >= 9 then return C.paper_ivory, C.emit_orange end
      if rel % 4 == 0 then return C.stone_light, nil end
      return C.glass_tint, (z >= 2 and z <= 7) and C.emit_gold or nil
    end,
    se = function(rel, zRel, u, v, z)
      if z >= 9 then return C.stone_sun, C.emit_orange end
      if rel % 4 == 0 then return C.stone_mid, nil end
      return C.window_glass, (z >= 2 and z <= 7) and C.emit_orange or nil
    end,
    top = function(uRel, vRel)
      local rim = (uRel <= 2 or vRel <= 2 or uRel >= 36 or vRel >= 22)
      if rim then return C.stone_crown, ((uRel + vRel) % 4 == 0) and C.emit_gold or nil end
      -- Lush 6F rooftop garden lawns & tiny emerald park bushes!
      local path = (math.abs(uRel - 19) <= 2 or math.abs(vRel - 12) <= 1)
      if path then return C.paper_cream, ((uRel + vRel) % 5 == 0) and C.emit_core or nil end
      local bush = (G.hash(uRel, vRel, 211) % 7 == 0)
      return bush and C.pine_mid or ((uRel + vRel) % 3 == 0 and C.grass_sun or C.grass_mid), nil
    end,
  })
  -- 7F elevated slender skywalk bridge linking Tower H & Tower G across the 6F garden
  drawStroke(t, 41, 74, 58, 68, C.paper_ivory, G.NORM_TOP, C.emit_core)
  drawStroke(t, 41, 75, 58, 69, C.steel_light, G.NORM_WALL_SW, C.emit_gold)

  -- 4. Front-Left Main Tower: Tower H (South, 249.8m) at rel=(-6.6, +10.5) -> (37, 91), H = 66px
  paintWinterTower(37, 91, 9, 9, 66, 223)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gt_land_winter", ax, ay, {
    footprint = { 3, 3 },
    world = { 19.9, 42.8 },
  })
end

-- ============================================================================
-- F19. IGC & TIANHUI PLAZA (天汇广场 igc · 天盈广场 · 康莱德酒店)
--      Tianying West (46px) + Tianying East (70px) + Conrad Hotel (24px)
--      + Iconic Multi-Faceted Crystal-Diamond igc Mall Roof in Foreground!
--      Canvas: 88x104, Anchor: (44, 86)
-- ============================================================================
local function buildIgcTianhui()
  local W, H = 88, 104
  local ax, ay = 44, 86
  local t = G.newTriple(W, H)

  local function paintTianyingTower(cx, cy, hu, hv, hTot, seed, sloped)
    isoPrism(t, cx, cy, hu, hv, 0, hTot, {
      chamfer = 2,
      roofZ = sloped and function(u, v)
        return hTot - 2.0 + ((u - v + hu + hv) / (2.0 * (hu + hv))) * 2.5
      end or nil,
      sw = function(rel, zRel, u, v, z)
        if z >= hTot - 2 then return C.paper_ivory, C.emit_core end
        if rel % 3 == 0 then return C.steel_light, nil end
        if z % 5 == 0 then return C.steel_mid, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed) % 100
        return C.glass_tint, (h < 20) and C.emit_gold or nil
      end,
      se = function(rel, zRel, u, v, z)
        if z >= hTot - 2 then return C.stone_sun, C.emit_gold end
        if rel % 3 == 0 then return C.steel_mid, nil end
        if z % 5 == 0 then return C.steel_dark, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed + 13) % 100
        return C.window_glass, (h < 16) and C.emit_orange or nil
      end,
      top = function(uRel, vRel)
        local edge = (uRel <= 1 or vRel <= 1 or uRel >= hu * 2 - 1 or vRel >= hv * 2 - 1)
        return edge and C.paper_ivory or C.steel_dark, edge and C.emit_core or nil
      end,
    })
  end

  -- 1. Back-Left: Tianying West Tower (176m / 39F) at rel=(-22.8, -13.6) -> (21, 72), H = 46px
  paintTianyingTower(21, 72, 8, 8, 46, 233, false)

  -- 2. Right Main Peak: Tianying East Tower (270m / 60F) at rel=(+10.6, +4.5) -> (55, 90), H = 70px
  paintTianyingTower(55, 90, 10, 9, 70, 241, true)

  -- 3. Mid-Left: Conrad Hotel Block at rel=(-18.7, +3.5) -> (25, 89), H = 24px (warm stone + hotel lights!)
  isoPrism(t, 25, 89, 8, 7, 0, 24, {
    chamfer = 1,
    sw = function(rel, zRel, u, v, z)
      if z % 3 == 0 then return C.stone_sun, nil end
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 251) % 100
      return C.glass_tint, (h < 42) and C.emit_gold or nil
    end,
    se = function(rel, zRel, u, v, z)
      if z % 3 == 0 then return C.stone_mid, nil end
      local h = G.hash(math.floor(rel / 2), math.floor(z / 3), 257) % 100
      return C.window_glass, (h < 35) and C.emit_orange or nil
    end,
    top = C.stone_crown,
  })

  -- 4. FOREGROUND HERO: IGC MALL WITH ICONIC FACETED CRYSTAL-DIAMOND ROOF!
  local mx, my = 40, 87
  isoPrism(t, mx, my, 16, 10, 0, 10, {
    chamfer = 2,
    sw = function(rel, zRel, u, v, z)
      if z >= 9 then return C.paper_ivory, nil end
      if rel % 4 == 0 then return C.steel_light, nil end
      return C.glass_tint, (z >= 2 and z <= 7) and ((z % 2 == 0) and C.emit_gold or C.emit_orange) or nil
    end,
    se = function(rel, zRel, u, v, z)
      if z >= 9 then return C.stone_light, nil end
      if rel % 4 == 0 then return C.steel_mid, nil end
      return C.window_glass, (z >= 2 and z <= 7) and C.emit_orange or nil
    end,
    top = C.steel_mid,
  })

  -- Full-roof sculpted origami crystal-diamond metal roof (exact roof corners -> dramatic bright facets!)
  local pW  = { mx - 24, my - 13 }
  local pN  = { mx +  6, my - 23 }
  local pE  = { mx + 24, my -  8 }
  local pS  = { mx -  6, my +  1 }
  local pPeakL = { mx - 7, my - 19 }
  local pPeakR = { mx + 7, my - 16 }
  local pCrest = { mx + 0, my - 10 }

  fillPoly(t, { pW, pN, pPeakL },          C.paper_ivory, G.NORM_ROOF_SW)
  fillPoly(t, { pN, pPeakR, pPeakL },      C.paper_cream, G.NORM_TOP)
  fillPoly(t, { pN, pE, pPeakR },          C.steel_light, G.NORM_ROOF_SE)
  fillPoly(t, { pW, pPeakL, pCrest, pS },  C.stone_sun,   G.NORM_ROOF_SW)
  fillPoly(t, { pPeakL, pPeakR, pCrest },  C.paper_ivory, G.NORM_TOP)
  fillPoly(t, { pPeakR, pE, pS, pCrest },  C.steel_mid,   G.NORM_ROOF_SE)

  -- Crisp dark diamond fold creases + warm champagne-gold illuminated outer ridges!
  drawStroke(t, pPeakL[1], pPeakL[2], pCrest[1], pCrest[2], C.opera_charcoal, G.NORM_TOP)
  drawStroke(t, pPeakR[1], pPeakR[2], pCrest[1], pCrest[2], C.opera_charcoal, G.NORM_TOP)
  drawStroke(t, pCrest[1], pCrest[2], pS[1],     pS[2],     C.steel_dark,     G.NORM_TOP)
  drawStroke(t, pW[1], pW[2], pPeakL[1], pPeakL[2], C.paper_ivory, G.NORM_TOP, C.emit_gold)
  drawStroke(t, pPeakL[1], pPeakL[2], pPeakR[1], pPeakR[2], C.paper_ivory, G.NORM_TOP, C.festive_gold)
  drawStroke(t, pPeakR[1], pPeakR[2], pE[1], pE[2], C.steel_light, G.NORM_TOP, C.emit_gold)
  -- Tiny 3-dot ivory 'igc' emblem on the main diamond facet + festive center star
  putPx(t, mx - 2, my - 13, C.paper_ivory, G.NORM_TOP, C.emit_core)
  putPx(t, mx,     my - 13, C.paper_ivory, G.NORM_TOP, C.festive_gold)
  putPx(t, mx + 2, my - 13, C.paper_ivory, G.NORM_TOP, C.emit_core)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "igc_tianhui", ax, ay, {
    footprint = { 3, 3 },
    world = { 40.5, 154.6 },
  })
end

-- ============================================================================
-- F20. LIEDE ANCESTRAL HALLS (猎德宗祠水乡 · 广府镬耳屋聚落)
--      Authentic Lingnan Heritage Gem nestled right beside CBD skyscrapers!
--      5 parallel blue-grey brick ancestral halls with wok-ear gables (镬耳山墙),
--      curved slate cylinder-tile roofs, green glazed tile eaves trim (绿琉璃剪边),
--      dragon-boat roof ridges (龙船脊), Liede Creek strip + miniature dragon boat,
--      and cozy warm glowing red lanterns at night!
--      Canvas: 72x48, Anchor: (36, 32)
-- ============================================================================
local function buildLiedeAncestralHalls()
  local W, H = 72, 48
  local ax, ay = 36, 32
  local t = G.newTriple(W, H)

  -- 1. Granite ancestral courtyard plaza + narrow jade Liede Creek strip along front-west edge!
  isoPrism(t, ax, ay - 3, 20, 10, 0, 2, {
    chamfer = 2,
    sw = C.stone_mid,
    se = C.stone_shade,
    top = function(uRel, vRel)
      -- Narrow Liede Creek jade water strip along the front-SW edge (vRel >= 15)
      if vRel >= 15 then
        if vRel == 15 then return C.stone_crown, nil end -- granite embankment curb
        return ((uRel + vRel) % 5 == 0) and C.water_sun or C.pearl_jade_deep, nil
      end
      local flag = ((math.floor(uRel / 3) + math.floor(vRel / 3)) % 2 == 0)
      return flag and C.stone_light or C.stone_mid, nil
    end,
  })

  -- Tiny 6px miniature wooden dragon boat moored cleanly inside Liede Creek!
  drawStroke(t, ax - 12, ay + 1, ax - 6, ay + 4, C.terra_deep, G.NORM_TOP)
  putPx(t, ax - 13, ay + 0, C.festive_crimson, G.NORM_TOP) -- upturned dragon head!
  putPx(t, ax - 5,  ay + 3, C.terra_mid, G.NORM_TOP)       -- dragon tail!

  -- Helper to craft ONE authentic Lingnan Ancestral Hall (blue-grey brick + slate gable roof
  -- + green glazed tile eave trim + squared upturned wok-ear gables + dragon-boat ridge!)
  local function paintHall(hx, hy, hu, hv, wallH, roofH, isGrand)
    -- Blue-grey brick hall body with warm glowing wooden doorway & courtyard windows
    isoPrism(t, hx, hy, hu, hv, 2, 2 + wallH, {
      sw = function(rel, zRel)
        if zRel == 0 then return C.stone_mortar, nil end -- granite plinth stone foot
        local isDoor = (rel >= hu - 1 and rel <= hu + 1 and zRel <= 4)
        if isDoor then return C.timber_dark, (zRel >= 1 and zRel <= 3) and C.emit_gold or nil end
        return ((rel + zRel) % 3 == 0) and C.steel_dark or C.steel_mid, nil
      end,
      se = function(rel, zRel)
        if zRel == 0 then return C.stone_shade, nil end
        return ((rel + zRel) % 3 == 0) and C.coal_mid or C.steel_dark, nil
      end,
      top = C.slate_dark,
    })

    -- Sloped warm-slate cylinder-tile double-pitched roof (硬山顶 碌灰筒瓦)
    for dv = -hv, hv do
      local distRidge = math.abs(dv) / math.max(1, hv)
      local zEave = 2 + wallH + math.floor((1.0 - distRidge) * roofH + 0.5)
      for du = -hu, hu do
        local sx = hx + (du - dv)
        local sy = hy + math.floor((du + dv) / 2) - zEave
        local isRidge = (dv == 0)
        local isEave  = (math.abs(dv) == hv)
        local isTile  = (du % 2 == 0)
        local col, nCol
        if isRidge then
          col = C.stone_light -- grey-plaster dragon-boat ridge (灰塑龙船脊)
          nCol = G.NORM_TOP
        elseif isEave then
          -- Iconic Lingnan GREEN GLAZED TILE EAVES TRIM (绿琉璃瓦当剪边)!
          col = (du % 2 == 0) and C.copper_patina or C.slate_dark
          nCol = (dv > 0) and G.NORM_ROOF_SW or G.NORM_ROOF_SE
        else
          if dv > 0 then
            col = isTile and C.slate_light or C.slate_mid
            nCol = G.NORM_ROOF_SW
          else
            col = isTile and C.slate_mid or C.slate_dark
            nCol = G.NORM_ROOF_SE
          end
        end
        putPx(t, sx, sy, col, nCol)
      end
    end

    -- Dragon-boat ridge upturned tail tips (龙船脊翘尾) + tiny terracotta ridge flower
    local rxL, ryL = hx - hu, hy - math.floor(hu / 2) - (2 + wallH + roofH)
    local rxR, ryR = hx + hu, hy + math.floor(hu / 2) - (2 + wallH + roofH)
    putPx(t, rxL - 1, ryL - 1, C.stone_sun, G.NORM_TOP)
    putPx(t, rxR + 1, ryR - 1, C.stone_sun, G.NORM_TOP)
    if isGrand then
      putPx(t, hx, hy - (2 + wallH + roofH) - 1, C.terra_mid, G.NORM_TOP)
    end

    -- ICONIC SQUARED UPTURNED WOK-EAR GABLES (镬耳山墙) on both gable ends!
    for _, sideU in ipairs({ -hu, hu }) do
      local gx = hx + sideU
      local gy = hy + math.floor(sideU / 2) - (2 + wallH + roofH)
      -- Pale plaster wok-ear coping with crisp squared ear lobes stepping up!
      putPx(t, gx,     gy - 1, C.stone_sun, G.NORM_WALL_SW)
      putPx(t, gx,     gy - 2, C.paper_cream, G.NORM_TOP)
      putPx(t, gx - 1, gy - 1, C.stone_light, G.NORM_WALL_SW)
      putPx(t, gx + 1, gy - 1, C.stone_mid, G.NORM_WALL_SE)
    end

    -- Cozy glowing red Lingnan lanterns hanging under front eave!
    local lx1 = hx - 2 - hv
    local ly1 = hy + math.floor((-2 + hv) / 2) - (2 + wallH - 1)
    local lx2 = hx + 2 - hv
    local ly2 = hy + math.floor(( 2 + hv) / 2) - (2 + wallH - 1)
    putPx(t, lx1, ly1, C.festive_crimson, G.NORM_CAMERA, C.festive_crimson)
    putPx(t, lx2, ly2, C.festive_crimson, G.NORM_CAMERA, C.emit_gold)
  end

  -- 2. Arrange the 5 iconic Liede Ancestral Halls (李、林、梁、麦) in staggered back/front rows
  --    with visible courtyard gaps (三进两天井) and grand central Li Clan Hall (16px)!
  paintHall(ax - 12, ay - 8, 4, 4, 6, 4, false) -- West Hall (rear)
  paintHall(ax +  0, ay - 9, 5, 4, 7, 5, true)  -- Central Grand Li Clan Hall (16px!)
  paintHall(ax + 12, ay - 7, 4, 4, 6, 4, false) -- East Hall (rear)
  paintHall(ax -  5, ay - 1, 5, 4, 6, 4, true)  -- Front-West Ancestral Hall (with courtyard gap!)
  paintHall(ax +  8, ay + 0, 5, 4, 6, 4, false) -- Front-East Ancestral Hall

  -- Lush miniature village banyan tree accent in the courtyard corner
  G.tropicalTree(t, ax + 17, ay + 1, "banyan", { scale = 0.36, seed = 263 })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "liede_ancestral_halls", ax, ay, {
    footprint = { 2, 2 },
    world = { 60.6, 191.1 },
  })
end

-- ============================================================================
-- F21. INTERNATIONAL FINANCE PLACE / IFP (合景国际金融广场 · 双帆大厦)
--      Crisp narrow twin curved marine-blue glass sails (width <= 20px, H = 58px)
--      separated by a dark central vertical cleft!
--      Canvas: 48x96, Anchor: (24, 74)
-- ============================================================================
local function buildIfpTwinSails()
  local W, H = 48, 96
  local ax, ay = 24, 74
  local t = G.newTriple(W, H)

  -- Slim glazed ground lobby plinth (narrow so it never crowds Children's Palace or R&F Center!)
  isoPrism(t, ax, ay, 9, 8, 0, 6, {
    chamfer = 1,
    sw = function(rel, zRel)
      if rel % 3 == 0 then return C.steel_light, nil end
      return C.crystal_mid, (zRel >= 1 and zRel <= 4) and C.emit_core or nil
    end,
    se = function(rel, zRel)
      if rel % 3 == 0 then return C.steel_mid, nil end
      return C.window_glass, (zRel >= 1 and zRel <= 4) and C.emit_gold or nil
    end,
    top = C.stone_crown,
  })

  -- Twin curved marine-blue glass sails tapering smoothly upward (total width <= 19px!)
  -- Left Sail rises to z = 54, Right Sail rises to z = 58, separated by a crisp 2px dark central slot!
  for z = 6, 58 do
    local f = (z - 6) / 52.0
    -- Graceful billowing sail curve: fullest near lower-mid, tapering inward toward twin sail tips
    local halfW = math.floor(9.4 - 2.6 * f * f + 0.5)
    for dx = -halfW, halfW do
      local isLeftSail  = (dx <= -1)
      local isRightSail = (dx >= 1)
      local isSlot = (dx == 0 and z >= 22)
      local maxZ = isLeftSail and 54 or 58
      -- Sculpted curved sail-tip slope on each twin sail!
      if isLeftSail then
        maxZ = 54 - math.floor(math.max(0, (-dx - 2)) * 1.1)
      elseif isRightSail then
        maxZ = 58 - math.floor(math.max(0, (dx - 2)) * 1.1)
      else
        maxZ = 22
      end

      if z <= maxZ then
        local sx = ax + dx
        local dyIso = math.floor(4 * (1.0 - math.abs(dx) / math.max(1, halfW)) + 0.5)
        local sy = ay + dyIso - z
        local isOuterEdge = (math.abs(dx) == halfW)
        local isTip = (z >= maxZ - 1)
        local nCol = isLeftSail and G.NORM_WALL_SW or G.NORM_WALL_SE

        local col, em
        if isSlot then
          -- Deep recessed shadow cleft separating the twin sails
          col = C.steel_dark
          em = nil
        elseif isOuterEdge or isTip then
          -- Crisp silvery-white curved steel sail frame (glowing cyan/warm-white rim at night!)
          col = isLeftSail and C.paper_ivory or C.steel_light
          if isTip and math.abs(dx) <= 2 then
            em = C.festive_gold
          elseif z % 2 == 0 then
            em = isLeftSail and C.emit_core or C.citic_teal_hi
          end
        else
          -- Bright clean marine-blue glass with sleek vertical mullions
          local isVert = (math.abs(dx) % 3 == 0)
          if isVert then
            col = isLeftSail and C.steel_light or C.steel_mid
          else
            col = isLeftSail and ((z % 6 < 3) and C.crystal_mid or C.glass_tint) or C.tunic_cobalt
          end
          local h = G.hash(dx + 15, math.floor(z / 3), 271) % 100
          em = (h < 15 and z % 3 ~= 0) and C.emit_core or nil
        end
        putPx(t, sx, sy, col, nCol, em)
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "ifp_twin_sails", ax, ay, {
    footprint = { 2, 2 },
    world = { -185.8, 29.2 },
  })
end

-- ============================================================================
-- F22. GUANGZHOU INTERNATIONAL MEDIA HARBOUR (广州国际媒体港 · 双魔方)
--      Photo-verified (references/flanks/media_harbour_twin_cubes.jpg):
--      GMP's twin interlocking Rubik's Cubes (West 34px + East 36px) with bright white
--      vertical-fin solid blocks interlocked with dark-slate 2x2 glass-mesh cutouts
--      + official riverfront LED raster media patterns at night!
--      Canvas: 88x80, Anchor: (44, 58)
-- ============================================================================
local function buildMediaHarbour()
  local W, H = 88, 80
  local ax, ay = 44, 58
  local t = G.newTriple(W, H)

  -- Helper painting one GMP "Rubik's Cube" with interlocking white ribbed solid blocks
  -- and dark-slate glass-mesh media screens (matching media_harbour_twin_cubes.jpg!)
  local function paintMediaCube(cx, cy, hTot, isWest)
    local hu, hv = 10, 9
    isoPrism(t, cx, cy, hu, hv, 0, hTot, {
      sw = function(rel, zRel, u, v, z)
        -- Top crown vertical fin parapet teeth (z == hTot)
        if z == hTot then
          return (rel % 2 == 0) and C.steel_light or C.steel_dark, (rel % 4 == 0) and C.emit_core or nil
        end
        -- Asymmetric interlocking solid white vertical-rib block vs dark glass-mesh LED screen!
        local isSolidWhite
        if isWest then
          isSolidWhite = (z <= 16 and rel <= 14) or (rel <= 4)
        else
          isSolidWhite = (z <= 15 and rel >= 7) or (rel >= 17)
        end
        if isSolidWhite then
          -- Bright pale-white/silver vertical fin cladding (matching photo's bright white lower/side blocks!)
          local fin = (rel % 2 == 0)
          return fin and C.paper_cream or C.stone_light, nil
        else
          -- Dark-slate 2x2 glass-mesh LED media facade!
          local isMesh = (rel % 2 == 0) or (z % 2 == 0)
          local dayCol = isMesh and C.steel_mid or C.opera_charcoal
          -- Low-res riverfront LED media pattern (festive crimson-gold kapok wave on West, cyan-gold bars on East!)
          local em = nil
          if not isMesh and z >= 5 and z <= hTot - 3 then
            if isWest then
              local d = math.abs(rel - 14) + math.abs(z - 23)
              if d <= 5 then em = C.festive_crimson
              elseif d <= 8 then em = C.festive_gold
              elseif (rel + z) % 6 == 0 then em = C.emit_orange end
            else
              local wave = (rel + z) % 8
              if wave <= 2 then em = C.neon_cyan
              elseif wave == 4 then em = C.festive_gold
              elseif wave == 6 then em = C.emit_core end
            end
          end
          return dayCol, em
        end
      end,
      se = function(rel, zRel, u, v, z)
        if z == hTot then
          return (rel % 2 == 0) and C.steel_mid or C.coal_deep, (rel % 4 == 0) and C.emit_gold or nil
        end
        local isSolidWhite = isWest and (rel >= 12 and z <= 18) or ((not isWest) and (rel <= 8 and z >= 16))
        if isSolidWhite then
          return (rel % 2 == 0) and C.stone_light or C.steel_light, nil
        end
        local isMesh = (rel % 2 == 0) or (z % 2 == 0)
        local dayCol = isMesh and C.steel_dark or C.coal_deep
        local em = nil
        if not isMesh and z >= 6 and z <= hTot - 3 and ((rel + z) % 5 == 0) then
          em = isWest and C.festive_gold or C.neon_cyan
        end
        return dayCol, em
      end,
      top = function(uRel, vRel)
        local rim = (uRel <= 1 or vRel <= 1 or uRel >= hu * 2 - 1 or vRel >= hv * 2 - 1)
        if rim then return C.steel_light, ((uRel + vRel) % 4 == 0) and C.emit_core or nil end
        -- Glass atrium skylight truss roof
        local truss = ((uRel + vRel) % 4 == 0) or ((uRel - vRel) % 4 == 0)
        return truss and C.steel_mid or C.steel_dark, nil
      end,
    })
  end

  -- 1. Back-Left: West Cube (19F) at rel=(-16.8, -11.2) -> (27, 47), H = 34px
  paintMediaCube(27, 47, 34, true)

  -- 2. Low 2F Glass-and-Stone Linking Podium bridging between West & East Cubes
  isoPrism(t, ax, ay + 2, 12, 7, 0, 7, {
    sw = function(rel, zRel)
      if zRel >= 6 then return C.stone_crown, nil end
      if rel % 4 == 0 then return C.steel_mid, nil end
      return C.window_glass, (zRel >= 1 and zRel <= 4) and C.emit_gold or nil
    end,
    se = C.steel_dark,
    top = C.stone_light,
  })

  -- 3. Front-Right: East Cube (20F, 98m) at rel=(+16.8, +11.2) -> (60, 67), H = 36px
  paintMediaCube(60, 67, 36, false)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "media_harbour", ax, ay, {
    footprint = { 3, 2 },
    world = { -468.6, 151.8 },
  })
end

-- ============================================================================
-- F23. CHIGANG PAGODA (赤岗塔 · 明代八角九级青砖古塔)
--      Photo-verified (references/flanks/chigang_pagoda_day.jpg):
--      Authentic Ming Dynasty 9-story octagonal pagoda with EXPLICITLY 9 countable
--      upturned eave tiers, red-sandstone octagonal pedestal, tiny arched niches,
--      slender bronze spire finial, and warm upward amber-gold night uplighting!
--      Canvas: 40x72, Anchor: (20, 50)
-- ============================================================================
local function buildChigangPagoda()
  local W, H = 40, 72
  local ax, ay = 20, 50
  local t = G.newTriple(W, H)

  -- 1. Park lawn halo + Red-Sandstone Octagonal Pedestal (z = 0..3)
  G.ellipticalSlice(t, ax, ay, 0, 11.5, 5.8, {
    shader = function(dx, dy, ang, r)
      if r > 0.78 then
        return ((dx + dy) % 3 == 0) and C.grass_mid or C.grass_shade, nil, 0.0, 0.78, 0.62
      end
      return C.soil_warm, nil, 0.0, 0.78, 0.62
    end,
  })
  for z = 1, 3 do
    local rad = 8.4 - z * 0.25
    G.ellipticalSlice(t, ax, ay, z, rad, rad * 0.5, {
      shader = function(dx, dy, ang, r)
        local lit = dx < 0
        local col = (z == 3) and C.canyon_sun or (lit and C.canyon_mid or C.canyon_deep)
        local em = (z == 1 and math.abs(dx) % 4 == 0 and dy >= 0) and C.emit_orange or nil
        return col, em
      end,
    })
  end

  -- 2. NINE COUNTABLE OCTAGONAL STORIES (1..9, z = 4..32 -> 9 crisp upturned eaves!)
  --    Tier 1: z = 4..7 (base radius 6.6 -> eave 8.2)
  --    Tiers 2..9: 3px each (z = 7..31), tapering gracefully to radius 3.2 -> eave 4.6!
  local curZ = 4
  for tier = 1, 9 do
    local f = (tier - 1) / 8.0
    local wallH = (tier == 1) and 3 or 2
    local bodyR = 6.4 - f * 3.1
    local eaveR = bodyR + 1.8 - f * 0.4
    -- Warm upward amber-gold uplighting (brightest lower-mid, soft candle gold at top!)
    local tierEmit = (tier <= 4) and C.emit_orange or ((tier <= 7) and C.emit_gold or C.emit_core)

    -- Octagonal brick wall + tiny arched window niche + dark crimson railing gallery
    for dz = 0, wallH - 1 do
      local z = curZ + dz
      local wHalf = math.floor(bodyR + 0.5)
      for dx = -wHalf, wHalf do
        local sx = ax + dx
        local sy = ay + math.floor(bodyR * 0.35 * (1.0 - math.abs(dx) / math.max(1, wHalf)) + 0.5) - z
        local isCenter = (math.abs(dx) <= math.max(1, math.floor(wHalf * 0.45)))
        local isNiche  = (dx == 0 and dz == wallH - 1)
        local isRail   = (dz == 0 and tier >= 2 and (dx % 2 == 0))
        local col, nCol, em
        if isNiche then
          col = C.ink_deep
          nCol = G.NORM_CAMERA
        elseif isRail then
          col = C.terra_deep
          nCol = G.NORM_CAMERA
          em = (tier <= 6) and tierEmit or nil
        else
          -- Subtle 3-plane octagonal shading (left sunlit pale-brick, center warm-stone, right cool-slate!)
          if dx < -math.floor(wHalf * 0.45) then
            col = C.stone_light
            nCol = G.NORM_WALL_SW
          elseif isCenter then
            col = C.stone_mid
            nCol = G.NORM_CAMERA
          else
            col = C.stone_shade
            nCol = G.NORM_WALL_SE
          end
          if dz == wallH - 1 and (dx == -1 or dx == 1) then
            em = tierEmit
          end
        end
        putPx(t, sx, sy, col, nCol, em)
      end
    end

    -- Crisp upturned slate-brown octagonal eave ring (every single one of the 9 eaves clearly visible!)
    local zEave = curZ + wallH
    local eHalf = math.floor(eaveR + 0.5)
    for dx = -eHalf, eHalf do
      local isTip = (math.abs(dx) == eHalf)
      local tipLift = isTip and 1 or 0 -- upturned corner flying eave (`\_/`)!
      local sag = math.floor(eaveR * 0.36 * (1.0 - math.abs(dx) / math.max(1, eHalf)) + 0.5)
      local sx = ax + dx
      local sy = ay + sag - zEave - tipLift
      local col = (dx < 0) and C.slate_mid or C.slate_dark
      if isTip then col = C.slate_light end
      -- Warm glowing eave underline on all 9 stories!
      local em = (math.abs(dx) <= eHalf - 1 and (dx % 2 == 0)) and C.emit_gold or nil
      putPx(t, sx, sy, col, G.NORM_TOP, em)
    end
    curZ = zEave + 1
  end

  -- 3. Octagonal Pyramidal Cap + Slender Bronze Spire Finial (z = 32..39 -> total ~35px above base!)
  for dz = 0, 2 do
    local hw = 3 - dz
    for dx = -hw, hw do
      putPx(t, ax + dx, ay - curZ - dz, (dx <= 0) and C.slate_mid or C.slate_dark, G.NORM_TOP)
    end
  end
  for dz = 3, 7 do
    local col = (dz == 7) and C.ochre_light or ((dz == 3) and C.timber_warm or C.steel_dark)
    local em = (dz == 7 or dz == 3) and C.emit_core or nil
    putPx(t, ax, ay - curZ - dz, col, G.NORM_CAMERA, em)
  end

  -- Tiny park evergreen shrub flanks framing the red-sandstone base (never blocking the 9 tiers!)
  G.tropicalTree(t, ax - 10, ay + 1, "banyan", { scale = 0.28, seed = 281 })
  G.tropicalTree(t, ax + 10, ay + 1, "banyan", { scale = 0.26, seed = 283 })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "chigang_pagoda", ax, ay, {
    footprint = { 1, 1 },
    world = { -535.0, 222.4 },
  })
end

-- ============================================================================
-- F24. REGAL RIVIERA (珠江帝景苑 · 克莱公寓欧式坡顶住宅群)
--      3 staggered 35F European residential towers (39/38/37px) with warm cream walls,
--      steep dark slate mansard roofs, and iconic white European miniature domes/cupolas!
--      Canvas: 72x72, Anchor: (36, 54)
-- ============================================================================
local function buildRegalRiviera()
  local W, H = 72, 72
  local ax, ay = 36, 54
  local t = G.newTriple(W, H)

  local function paintEuropeanTower(cx, cy, hTot, seed)
    local hu, hv = 6, 6
    local bodyH = hTot - 9
    -- Warm cream European facade with white pilasters, stringcourses & cozy apartment windows
    isoPrism(t, cx, cy, hu, hv, 0, bodyH, {
      sw = function(rel, zRel, u, v, z)
        if z == bodyH or z == 8 or z == 18 then return C.paper_ivory, nil end -- classical cornice/belt
        if rel % 3 == 0 then return C.stone_sun, nil end                      -- vertical pilasters
        if z <= 2 then return C.stone_shade, nil end                          -- stone base
        if z % 3 == 0 then return C.stone_light, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed) % 100
        return C.window_glass, (h < 42) and ((h < 14) and C.emit_orange or C.emit_gold) or nil
      end,
      se = function(rel, zRel, u, v, z)
        if z == bodyH or z == 8 or z == 18 then return C.stone_light, nil end
        if rel % 3 == 0 then return C.stone_mid, nil end
        if z <= 2 then return C.stone_mortar, nil end
        if z % 3 == 0 then return C.plaster_mid, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed + 19) % 100
        return C.steel_dark, (h < 36) and C.emit_gold or nil
      end,
      top = C.paper_cream,
    })

    -- Steep dark slate-charcoal Mansard hipped roof (6px tall tapering cleanly inward!)
    for dz = 1, 5 do
      local r = math.max(2, hu - math.floor(dz * 0.75))
      isoPrism(t, cx, cy, r, r, bodyH + dz - 1, bodyH + dz, {
        sw = function(rel) return (rel % 2 == 0) and C.steel_dark or C.opera_charcoal end,
        se = function(rel) return (rel % 2 == 0) and C.opera_charcoal or C.coal_deep end,
        top = C.slate_dark,
      })
    end

    -- Signature WHITE EUROPEAN MINIATURE DOME / CUPOLA crowning the mansard roof!
    local zCup = bodyH + 5
    isoPrism(t, cx, cy, 2, 2, zCup, zCup + 2, {
      sw = C.paper_ivory,
      se = C.stone_crown,
      top = C.paper_ivory,
    })
    putPx(t, cx,     cy - zCup - 2, C.paper_ivory,   G.NORM_TOP, C.emit_core)
    putPx(t, cx,     cy - zCup - 3, C.copper_patina, G.NORM_TOP, C.emit_core) -- miniature verdigris finial!
    putPx(t, cx - 1, cy - zCup - 1, C.paper_cream,   G.NORM_WALL_SW, C.emit_core)
  end

  -- Paint all 3 staggered towers strictly back-to-front by screen Y!
  -- 1. Tower North: rel=(+3.6, -10.2) -> (40, 44), H = 39px
  paintEuropeanTower(40, 44, 39, 307)
  -- 2. Tower Mid:   rel=(+3.3,  +0.8) -> (39, 55), H = 38px
  paintEuropeanTower(39, 55, 38, 311)
  -- 3. Tower South: rel=(-7.0,  +9.4) -> (29, 63), H = 37px
  paintEuropeanTower(29, 63, 37, 313)

  -- Tiny courtyard evergreens framing the residential cluster
  G.tropicalTree(t, 20, 62, "banyan", { scale = 0.28, seed = 317 })
  G.tropicalTree(t, 48, 59, "banyan", { scale = 0.26, seed = 331 })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "regal_riviera", ax, ay, {
    footprint = { 2, 2 },
    world = { -346.2, 245.1 },
  })
end

-- ============================================================================
-- F25. HUABANG-KAIXUAN SKYBRIDGE ("琶洲客厅" 高空连廊双塔)
--      Tower A (172.5m, 50px) + Tower B (150m, 44px) dramatically linked at ~78%
--      height (134.5m) by the glowing champagne-gold "Pazhou Living Room" skybridge,
--      with open sky cleanly visible beneath the suspended glass skybridge!
--      Canvas: 72x88, Anchor: (36, 66)
-- ============================================================================
local function buildHuabangSkybridge()
  local W, H = 72, 88
  local ax, ay = 36, 66
  local t = G.newTriple(W, H)

  local function paintHuabangTower(cx, cy, hu, hv, hTot, seed)
    isoPrism(t, cx, cy, hu, hv, 0, hTot, {
      chamfer = 1,
      sw = function(rel, zRel, u, v, z)
        if z >= hTot - 1 then return C.steel_light, C.emit_core end
        if rel % 3 == 0 then return C.steel_mid, nil end
        if z % 4 == 0 then return C.steel_dark, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed) % 100
        return C.glass_tint, (h < 18) and C.emit_gold or nil
      end,
      se = function(rel, zRel, u, v, z)
        if z >= hTot - 1 then return C.steel_mid, C.emit_gold end
        if rel % 3 == 0 then return C.steel_dark, nil end
        if z % 4 == 0 then return C.coal_mid, nil end
        local h = G.hash(math.floor(rel / 2), math.floor(z / 3), seed + 23) % 100
        return C.tunic_navy, (h < 15) and C.emit_orange or nil
      end,
      top = function(uRel, vRel)
        local rim = (uRel <= 1 or vRel <= 1 or uRel >= hu * 2 - 1 or vRel >= hv * 2 - 1)
        return rim and C.paper_cream or C.steel_dark, rim and C.emit_core or nil
      end,
    })
    -- Subtle 2px rooftop mechanical setback cap
    isoPrism(t, cx, cy, hu - 3, hv - 3, hTot, hTot + 2, {
      sw = C.steel_light,
      se = C.steel_mid,
      top = C.stone_crown,
    })
  end

  -- 1. Back-Left: Tower A (172.5m Headquarters) at (20, 62), H = 50px (sleek so open sky shines under skybridge!)
  paintHuabangTower(20, 62, 6, 6, 50, 347)

  -- 2. Front-Right: Tower B (150m Hotel) at (51, 70), H = 44px — cleanly separated by ~17px of OPEN SKY!
  paintHuabangTower(51, 70, 6, 6, 44, 353)

  -- 3. ICONIC 134.5m "PAZHOU LIVING ROOM" (琶洲客厅) SUSPENDED SKYBRIDGE!
  --    Spans dramatically across the wide open sky gap between Tower A (x≈24) and Tower B (x≈47)
  --    at ~78% height (y ≈ 23..30), forming an unmistakable glowing floating "H" gate with open sky below
  --    and ~11px of Tower A + ~6px of Tower B rising cleanly above it!
  local xL, yL = 23, 23
  local xR, yR = 48, 30
  local steps = 26
  for i = 0, steps do
    local f = i / steps
    local bx = math.floor(G.lerp(xL, xR, f) + 0.5)
    local by = math.floor(G.lerp(yL, yR, f) + 0.5)
    -- Underside shadow soffit + luminous gold bottom truss beam
    putPx(t, bx, by + 5, C.steel_dark,  G.NORM_WALL_SE)
    putPx(t, bx, by + 4, C.stone_crown, G.NORM_WALL_SW, C.emit_gold)
    -- Tall bright crystal glass sky-gallery cabin (glowing warm champagne-gold box at night!)
    local isStrut = (i % 5 == 0)
    local cabCol  = isStrut and C.paper_ivory or ((i % 2 == 0) and C.crystal_hi or C.crystal_mid)
    local cabEmit = isStrut and C.emit_core or ((i % 3 == 0) and C.festive_gold or C.emit_gold)
    putPx(t, bx, by + 3, cabCol, G.NORM_WALL_SW, cabEmit)
    putPx(t, bx, by + 2, cabCol, G.NORM_WALL_SW, C.festive_gold)
    putPx(t, bx, by + 1, cabCol, G.NORM_WALL_SW, C.emit_gold)
    -- Top silver fascia beam + 1px emerald rooftop sky-garden terrace strip!
    putPx(t, bx, by,     C.paper_ivory, G.NORM_TOP, C.emit_core)
    if i >= 3 and i <= steps - 3 then
      putPx(t, bx, by - 1, (i % 2 == 0) and C.grass_sun or C.grass_mid, G.NORM_TOP)
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "huabang_skybridge", ax, ay, {
    footprint = { 2, 2 },
    world = { -103.1, 352.4 },
  })
end

-- ============================================================================
-- Execute All 10 South & East Flank Landmarks (F16–F25)
-- ============================================================================
buildLeatopPlaza()
buildGlobalCitySquare()
buildGtLandWinter()
buildIgcTianhui()
buildLiedeAncestralHalls()
buildIfpTwinSails()
buildMediaHarbour()
buildChigangPagoda()
buildRegalRiviera()
buildHuabangSkybridge()
print("[build_gz_flanks_south] Built all 10 K3.2 South/East flank landmarks (F16-F25) successfully!")
