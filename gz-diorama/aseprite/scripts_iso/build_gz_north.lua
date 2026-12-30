-- build_gz_north.lua — 12 Northern & Central Guangzhou New Central Axis Landmarks
-- Year-End Tribute (年终献礼) Collector's Edition Isometric Paper Diorama
--
-- Builds and exports exact 1:1 triple-sheets (day, _n, _emit + .aseprite master + .meta.json)
-- matching gz-diorama/data/districts/central_axis.json:
--   1. east_station_waterfall  (112x64,  anchor 56,56)
--   2. citic_plaza             (144x160, anchor 72,152)
--   3. tianhe_sports_center    (192x128, anchor 96,120)
--   4. parc_central            (128x80,  anchor 64,72)
--   5. teemall                 (112x112, anchor 56,104)
--   6. grandview_mall          (128x112, anchor 64,104)
--   7. gz_ifc_west             (112x176, anchor 56,168)
--   8. ctf_east_tower          (112x200, anchor 56,192)
--   9. cbd_west_cluster        (128x136, anchor 64,128)
--  10. cbd_east_cluster        (128x136, anchor 64,128)
--  11. childrens_palace        (96x72,   anchor 48,64)
--  12. gz_library              (96x80,   anchor 48,72)

local here = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
local G = dofile(app.fs.joinPath(here, "gz_lib.lua"))
local _, C = G.init()

-- ============================================================================
-- Local Precision Helpers (gap-free chamfers, occlusion-safe triple plotting)
-- ============================================================================

-- Horizontally centers a (spanU x spanV) diamond on ax while resting its South corner on ay.
-- For square lots (spanU == spanV), this is identical to G.anchorOrigin(ax, ay, spanU, spanV).
local function lotOrigin(ax, ay, spanU, spanV)
  local ox = ax - math.floor((spanU - spanV) / 2)
  local oy = ay - math.floor((spanU + spanV) / 2)
  return ox, oy
end

-- Occlusion-safe pixel write: whenever an opaque day pixel is painted without emit,
-- clear any background emit pixel underneath so foreground geometry never leaks glow.
local function plot(t, sx, sy, col, normCol, emitCol)
  if col == nil then return end
  G.px(t.day, sx, sy, col)
  if normCol ~= nil then
    G.px(t.norm, sx, sy, normCol)
  end
  G.px(t.emit, sx, sy, emitCol or G.TRANSPARENT)
end

local function evalMat(mat, a, b, u, v, z, sx, sy, defaultNorm)
  if type(mat) == "function" then
    local col, em, norm = mat(a, b, u, v, z, sx, sy)
    return col, em, norm or defaultNorm
  end
  return mat, nil, defaultNorm
end

-- Gap-free, occlusion-safe isometric 3D box (eliminates the 1px vertical crack on 45-deg chamfers!)
local function solidBox(t, ox, oy, u0, v0, u1, v1, z0, z1, opts)
  opts = opts or {}
  local sw  = opts.sw  or C.plaster_sun
  local se  = opts.se  or C.plaster_mid
  local top = opts.top or C.stone_crown
  local ch  = opts.chamfer or 0

  -- SW wall (v = v1, u in u0+ch..u1-ch)
  for u = u0 + ch, u1 - ch do
    local sx, sy0 = G.proj(ox, oy, u, v1, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, em, norm = evalMat(sw, u - u0, z - z0, u, v1, z, sx, sy, G.NORM_WALL_SW)
      if col then plot(t, sx, sy, col, norm, em) end
    end
  end

  -- SE wall (u = u1, v in v0+ch..v1-ch)
  for v = v0 + ch, v1 - ch do
    local sx, sy0 = G.proj(ox, oy, u1, v, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, em, norm = evalMat(se, v - v0, z - z0, u1, v, z, sx, sy, G.NORM_WALL_SE)
      if col then plot(t, sx, sy, col, norm, em) end
    end
  end

  -- Continuous, gap-free 45-degree South front chamfer face (spans sx0..sx1 pixel-by-pixel!)
  if ch > 0 then
    local chMat  = opts.chamferFace or opts.sw or C.stone_light
    local chNorm = G.packNormal(0.0, 0.08, 0.99)
    local sxL, syCh = G.proj(ox, oy, u1 - ch, v1, 0)
    local sxR, _    = G.proj(ox, oy, u1, v1 - ch, 0)
    local spanX = math.max(1, sxR - sxL)
    for px = sxL, sxR do
      local tFrac = (px - sxL) / spanX
      local iApprox = math.floor(tFrac * ch + 0.5)
      local u = u1 - ch + iApprox
      local v = v1 - iApprox
      for z = z0, z1 do
        local sy = syCh - z
        local col, em, norm = evalMat(chMat, px - sxL, z - z0, u, v, z, px, sy, chNorm)
        if col then plot(t, px, sy, col, norm, em) end
      end
    end
  end

  -- Top deck (z = z1) — also fills sub-pixel horizontal neighbors cleanly so zero pinholes occur
  for u = u0, u1 do
    for v = v0, v1 do
      local inChamfer = ch > 0 and (
        ((u - u0) + (v - v0) < ch) or
        ((u1 - u) + (v - v0) < ch) or
        ((u - u0) + (v1 - v) < ch) or
        ((u1 - u) + (v1 - v) < ch)
      )
      if not inChamfer then
        local sx, sy = G.proj(ox, oy, u, v, z1)
        local col, em, norm = evalMat(top, u - u0, v - v0, u, v, z1, sx, sy, G.NORM_TOP)
        if col then plot(t, sx, sy, col, norm, em) end
      end
    end
  end

  -- Optional vertical corner seam between SW & SE when unchamfered
  if opts.cornerCol and ch == 0 then
    local sx, sy0 = G.proj(ox, oy, u1, v1, 0)
    for z = z0, z1 do
      plot(t, sx, sy0 - z, opts.cornerCol, G.NORM_CAMERA, G.TRANSPARENT)
    end
  end
end

-- Gap-free, occlusion-safe tapered/stepped box (replaces chamfer cracks in G.taperedBox)
local function solidTaperedBox(t, ox, oy, uC, vC, z0, z1, opts)
  opts = opts or {}
  local spanZ = math.max(1, z1 - z0)
  local profile = opts.profile
  local sw  = opts.sw  or C.steel_light
  local se  = opts.se  or C.steel_mid
  local top = opts.top or C.stone_crown
  local chNorm = G.packNormal(0.0, 0.08, 0.99)

  local prevU0, prevV0, prevU1, prevV1
  for z = z0, z1 do
    local frac = (z - z0) / spanZ
    local hu, hv, su, sv, ch = profile(frac, z)
    hu = math.max(1, math.floor(hu + 0.5))
    hv = math.max(1, math.floor((hv or hu) + 0.5))
    su, sv, ch = math.floor((su or 0) + 0.5), math.floor((sv or 0) + 0.5), math.floor((ch or 0) + 0.5)

    local u0, u1 = math.floor(uC + su - hu), math.floor(uC + su + hu)
    local v0, v1 = math.floor(vC + sv - hv), math.floor(vC + sv + hv)

    -- Paint exposed ledge cap whenever footprint shifts or shrinks
    if prevU0 and (u0 ~= prevU0 or u1 ~= prevU1 or v0 ~= prevV0 or v1 ~= prevV1) then
      for u = prevU0, prevU1 do
        for v = prevV0, prevV1 do
          local inChPrev = ch > 0 and (
            ((u - prevU0) + (v - prevV0) < ch) or ((prevU1 - u) + (v - prevV0) < ch) or
            ((u - prevU0) + (prevV1 - v) < ch) or ((prevU1 - u) + (prevV1 - v) < ch)
          )
          if not inChPrev and (u < u0 or u > u1 or v < v0 or v > v1) then
            local sx, sy = G.proj(ox, oy, u, v, z)
            local col, em, norm = evalMat(top, u - prevU0, v - prevV0, u, v, z, sx, sy, G.NORM_TOP)
            if col then plot(t, sx, sy, col, norm, em) end
          end
        end
      end
    end

    -- SW rim
    for u = u0 + ch, u1 - ch do
      local sx, sy = G.proj(ox, oy, u, v1, z)
      local col, em, norm = evalMat(sw, u - u0, z - z0, u, v1, z, sx, sy, G.NORM_WALL_SW)
      if col then plot(t, sx, sy, col, norm, em) end
    end
    -- SE rim
    for v = v0 + ch, v1 - ch do
      local sx, sy = G.proj(ox, oy, u1, v, z)
      local col, em, norm = evalMat(se, v - v0, z - z0, u1, v, z, sx, sy, G.NORM_WALL_SE)
      if col then plot(t, sx, sy, col, norm, em) end
    end
    -- Continuous gap-free front chamfer
    if ch > 0 then
      local sxL, syCh = G.proj(ox, oy, u1 - ch, v1, z)
      local sxR, _    = G.proj(ox, oy, u1, v1 - ch, z)
      for px = sxL, sxR do
        local col, em, norm = evalMat(opts.chamferFace or sw, px - sxL, z - z0, u1, v1, z, px, syCh, chNorm)
        if col then plot(t, px, syCh, col, norm, em) end
      end
    end

    prevU0, prevV0, prevU1, prevV1 = u0, v0, u1, v1
  end

  -- Final roof cap at z1
  if prevU0 then
    local _, _, _, _, chTop = profile(1.0, z1)
    chTop = math.floor((chTop or 0) + 0.5)
    for u = prevU0, prevU1 do
      for v = prevV0, prevV1 do
        local inCh = chTop > 0 and (
          ((u - prevU0) + (v - prevV0) < chTop) or ((prevU1 - u) + (v - prevV0) < chTop) or
          ((u - prevU0) + (prevV1 - v) < chTop) or ((prevU1 - u) + (prevV1 - v) < chTop)
        )
        if not inCh then
          local sx, sy = G.proj(ox, oy, u, v, z1)
          local col, em, norm = evalMat(top, u - prevU0, v - prevV0, u, v, z1, sx, sy, G.NORM_TOP)
          if col then plot(t, sx, sy, col, norm, em) end
        end
      end
    end
  end
end

-- Gap-free roof parapet rim around [u0..u1, v0..v1] at elevation zRoof..zRoof+h
local function roofParapet(t, ox, oy, u0, v0, u1, v1, zRoof, h, opts)
  opts = opts or {}
  local lit   = opts.lit   or C.paper_cream
  local shade = opts.shade or C.stone_mid
  local top   = opts.top   or C.paper_ivory
  local ch    = opts.chamfer or 0

  -- Back NW & NE inner parapet rims
  for u = u0 + ch, u1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u, v0, z)
      plot(t, sx, sy, (z == zRoof + h) and top or shade,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SW, G.TRANSPARENT)
    end
  end
  for v = v0 + ch, v1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u0, v, z)
      plot(t, sx, sy, (z == zRoof + h) and top or lit,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SE, G.TRANSPARENT)
    end
  end
  -- Back North chamfer corner cap (continuous)
  if ch > 0 then
    local sxL, syN = G.proj(ox, oy, u0, v0 + ch, zRoof + h)
    local sxR, _   = G.proj(ox, oy, u0 + ch, v0, zRoof + h)
    for px = sxL, sxR do
      plot(t, px, syN, top, G.NORM_TOP, G.TRANSPARENT)
    end
  end
  -- Front SW & SE outer parapet walls
  for u = u0 + ch, u1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u, v1, z)
      local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
      plot(t, sx, sy, (z == zRoof + h) and top or lit,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SW, em)
    end
  end
  for v = v0 + ch, v1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u1, v, z)
      local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
      plot(t, sx, sy, (z == zRoof + h) and top or shade,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SE, em)
    end
  end
  -- Front South chamfer parapet (continuous pixel-by-pixel!)
  if ch > 0 then
    local sxL, syCh = G.proj(ox, oy, u1 - ch, v1, 0)
    local sxR, _    = G.proj(ox, oy, u1, v1 - ch, 0)
    for px = sxL, sxR do
      for z = zRoof, zRoof + h do
        local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
        plot(t, px, syCh - z, (z == zRoof + h) and top or lit, G.NORM_CAMERA, em)
      end
    end
  end
end

-- Occlusion-safe curtain wall painter (clears emit on mullions/spandrels/dark panes)
local function curtainWallClean(t, ox, oy, face, opts)
  opts = opts or {}
  local isSW = (face == "sw")
  local baseVec = isSW and G.VEC_WALL_SW or G.VEC_WALL_SE

  local glassCol    = opts.glassCol    or (isSW and C.glass_tint or C.window_glass)
  local glassHi     = opts.glassHi     or (isSW and C.crystal_mid or C.glass_tint)
  local mullionCol  = opts.mullionCol  or (isSW and C.steel_light or C.steel_mid)
  local spandrelCol = opts.spandrelCol or (isSW and C.steel_mid or C.steel_dark)
  local mStep       = opts.mullionStep or 3
  local fStep       = opts.floorStep   or 4
  local diagrid     = opts.diagrid     or false
  local dPer        = opts.diagPeriod  or 6
  local emitChance  = opts.emitChance  or 32
  local emitColors  = opts.emitColors  or { C.emit_gold, C.emit_core, C.emit_orange }
  local seed        = opts.seed        or 101
  local refugeStep  = opts.refugeStep  or 0
  local refugeCol   = opts.refugeCol   or C.steel_dark

  local p0 = isSW and opts.u0 or opts.v0
  local p1 = isSW and opts.u1 or opts.v1
  local fixed = isSW and opts.v or opts.u
  local z0, z1 = opts.z0, opts.z1

  for p = p0, p1 do
    local pRel = p - p0
    local u = isSW and p or fixed
    local v = isSW and fixed or p
    local sx, sy0 = G.proj(ox, oy, u, v, 0)

    for z = z0, z1 do
      local zRel = z - z0
      local sy = sy0 - z
      local isRefuge   = (refugeStep > 0) and (zRel > 2) and (zRel % refugeStep <= 1)
      local isMullion  = (pRel % mStep == 0) or (p == p0) or (p == p1)
      local isSpandrel = (zRel % fStep == 0)
      local isDiag     = diagrid and (((pRel + zRel) % dPer == 0) or ((pRel - zRel) % dPer == 0))

      local col, emitCol, dnx, dny, dnz
      emitCol = G.TRANSPARENT
      if isRefuge then
        col = isMullion and spandrelCol or refugeCol
        dnx, dny, dnz = 0.0, -0.06, 0.02
      elseif isDiag or isMullion then
        col = mullionCol
        dnx, dny, dnz = isSW and -0.08 or 0.08, 0.06, 0.14
        if opts.diagEmit and isDiag then
          emitCol = opts.diagEmit
        end
      elseif isSpandrel then
        col = spandrelCol
        dnx, dny, dnz = 0.0, -0.10, 0.04
      else
        local band = math.floor(zRel / fStep)
        local bay  = math.floor(pRel / mStep)
        local floorLit = (G.hash(band * 23, isSW and 3 or 11, seed + 17) % 100) < (emitChance + 28)
        local h = G.hash(bay * 13 + (isSW and 1 or 7), band * 19, seed) % 100
        local skyRefl = ((pRel + zRel * 2) % 17 < 3)
        col = skyRefl and glassHi or glassCol
        dnx, dny, dnz = 0.0, 0.04, 0.0
        if floorLit and h < emitChance then
          emitCol = emitColors[(h % #emitColors) + 1]
        end
      end

      local nCol = G.packNormal(baseVec[1] + dnx, baseVec[2] + dny, baseVec[3] + dnz)
      plot(t, sx, sy, col, nCol, emitCol)
    end
  end
end

-- Occlusion-safe tropical tree accent for plazas
local function plazaTree(t, cx, cy, kind, scale, seed)
  G.tropicalTree(t, cx, cy, kind or "banyan", { scale = scale or 0.50, seed = seed or 41 })
  local r = math.ceil(12 * (scale or 0.50))
  for y = cy - r * 2, cy + 2 do
    for x = cx - r, cx + r do
      local dc = G.getPx(t.day, x, y)
      if dc == C.jungle_deep or dc == C.jungle_shade or dc == C.jungle_mid
         or dc == C.jungle_sun or dc == C.pine_deep or dc == C.grass_mid
         or dc == C.grass_sun or dc == C.timber_dark or dc == C.timber_mid
         or dc == C.timber_warm or dc == C.kapok_red or dc == C.awning_red then
        G.px(t.emit, x, y, G.TRANSPARENT)
      end
    end
  end
end

-- ============================================================================
-- 1. EAST STATION WATERFALL (东站水景瀑布 "天河飘绢") — 112x64, anchor (56, 56)
--    Wide, sleek 89m x 8m straight glass-wall waterfall curtain cascading south
--    into a reflecting pool, illuminated by colorful Year-End LED glow at night!
-- ============================================================================
local function build_east_station_waterfall()
  local W, H = 112, 64
  local ax, ay = 56, 56
  local ox, oy = lotOrigin(ax, ay, 60, 16)
  local t = G.newTriple(W, H)

  -- Lower granite plaza deck & wide turquoise reflecting basin (u=2..58, v=1..15)
  solidBox(t, ox, oy, 2, 1, 58, 15, 0, 3, {
    sw = function(a, b) return (b == 1) and C.stone_mid or C.stone_sun end,
    se = C.stone_mid,
    top = function(a, b, u, v)
      -- Wide rectangular reflecting pool catching the glass waterfall curtain
      if u >= 6 and u <= 54 and v >= 7 and v <= 13 then
        local atSplash = (v == 7 or v == 8)
        if atSplash then
          -- Colorful LED pool splash reflections matching the curtain above!
          local band = math.floor((u - 6) / 12) % 4
          local ledCol = (band == 0) and C.neon_cyan
                      or ((band == 1) and C.neon_magenta
                      or ((band == 2) and C.festive_gold or C.neon_violet))
          local sparkle = ((u + v) % 2 == 0)
          return C.water_foam, sparkle and ledCol or G.TRANSPARENT, G.NORM_TOP
        end
        local ripple = ((u + v * 3) % 9 == 0)
        if ripple then
          local band = math.floor((u - 6) / 12) % 4
          local ledCol = (band == 0) and C.crystal_hi or ((band == 1) and C.neon_magenta or ((band == 2) and C.emit_gold or C.neon_cyan))
          return C.water_bright, ledCol, G.NORM_TOP
        end
        return (v >= 10 and v <= 12) and C.water_mid or C.water_sun, G.TRANSPARENT, G.NORM_TOP
      end
      if (u % 6 == 0 or v % 4 == 0) then return C.stone_light end
      return C.stone_crown
    end,
  })

  -- Sleek, straight horizontal 89m x 8m glass-wall waterfall curtain + upper viewing terrace
  solidBox(t, ox, oy, 5, 1, 55, 6, 3, 11, {
    sw = function(a, b, u, v, z)
      -- Thin architectural limestone/steel end caps
      if u <= 6 or u >= 54 then
        return (z == 11) and C.paper_ivory or C.steel_light
      end
      -- Continuous sleek glass-wall water sheet with crisp 1px glass panel mullion seams
      local isGlassSeam = ((u - 7) % 8 == 0)
      local isTopSpill  = (z == 10)
      -- Authentic colorful shifting LED curtain glow across the water sheet at night!
      local seg = math.floor((u - 7) / 10) % 4
      local ledEmit = (seg == 0) and C.neon_cyan
                   or ((seg == 1) and C.neon_magenta
                   or ((seg == 2) and C.festive_gold or C.neon_violet))
      if isTopSpill then
        return C.water_foam, ((u % 2 == 0) and C.crystal_hi or ledEmit), G.NORM_WALL_SW
      end
      if isGlassSeam then
        return C.steel_light, G.TRANSPARENT, G.NORM_WALL_SW
      end
      -- Smooth silky downward water sheen ("天河飘绢" silk curtain)
      local silk = ((u * 3 + z) % 5)
      local col = (silk == 0) and C.water_foam
               or ((silk <= 2) and C.water_bright or C.water_sun)
      local em = ((u + z) % 3 ~= 0) and ledEmit or G.TRANSPARENT
      return col, em, G.NORM_WALL_SW
    end,
    se = function(a, b, u, v, z)
      if z == 11 then return C.paper_cream end
      return (z % 2 == 0) and C.steel_mid or C.stone_mid
    end,
    top = function(a, b, u, v)
      -- Clean pale-stone upper亲水平台 (waterfront viewing terrace) with subtle glass rail & hedge strip
      if v == 2 and u >= 8 and u <= 52 then
        return ((u % 2 == 0) and C.jungle_sun or C.jungle_mid)
      end
      if v == 6 then return C.paper_ivory end
      return (u % 5 == 0) and C.stone_light or C.stone_crown
    end,
  })

  -- Crisp thin overhanging glass-wall spillway lip + frothy white water foot line
  for u = 7, 53 do
    local sx, sy = G.proj(ox, oy, u, 7, 11)
    plot(t, sx, sy, C.paper_ivory, G.NORM_TOP, (u % 3 == 0) and C.crystal_hi or G.TRANSPARENT)
    local bx, by = G.proj(ox, oy, u, 7, 3)
    local seg = math.floor((u - 7) / 10) % 4
    local led = (seg == 0) and C.neon_cyan or ((seg == 1) and C.neon_magenta or ((seg == 2) and C.festive_gold or C.neon_violet))
    plot(t, bx, by, C.water_foam, G.NORM_TOP, (u % 2 == 0) and led or G.TRANSPARENT)
  end

  -- Symmetrical stone plaza column lamps along the front promenade
  for _, uPos in ipairs({ 5, 16, 30, 44, 55 }) do
    local bx, by = G.proj(ox, oy, uPos, 14, 4)
    plot(t, bx, by, C.stone_sun, G.NORM_CAMERA, C.emit_gold)
    plot(t, bx, by - 1, C.paper_ivory, G.NORM_TOP, C.emit_core)
  end

  -- Flanking manicured shrubs on west & east plaza ends
  local tx1, ty1 = G.proj(ox, oy, 3, 5, 3)
  plazaTree(t, tx1, ty1, "banyan", 0.40, 12)
  local tx2, ty2 = G.proj(ox, oy, 57, 5, 3)
  plazaTree(t, tx2, ty2, "kapok", 0.40, 29)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "east_station_waterfall", ax, ay, {
    footprint = { 4, 1 },
    grid = { 22, 2 },
  })
end

-- ============================================================================
-- 2. CITIC PLAZA (中信广场) — 144x160, anchor (72, 152), height ~110px
--    Authentic K3.2 photo craft: chamfered silver-aluminum & central turquoise-glass
--    main tower standing proudly forward, two curved 38F apartment wings tucked
--    behind/north-flanking its shoulders, red "中信" crown & twin white spires!
-- ============================================================================
local function build_citic_plaza()
  local W, H = 144, 160
  local ax, ay = 72, 152
  local ox, oy = lotOrigin(ax, ay, 80, 32)
  local t = G.newTriple(W, H)

  -- 1. Grand 4-story granite & glass podium spanning the triad (u=4..76, v=2..30, z=0..11)
  solidBox(t, ox, oy, 4, 2, 76, 30, 0, 11, {
    chamfer = 2,
    sw = function(a, b, u, v, z)
      if z <= 1 then return C.stone_mid end
      if z >= 10 then return C.paper_cream end
      if u >= 31 and u <= 49 and z >= 2 and z <= 8 then
        if (u - 31) % 3 == 0 then return C.stone_sun end
        return C.window_glass, (z >= 3 and z <= 7) and C.emit_gold or G.TRANSPARENT
      end
      if z >= 3 and z <= 7 and (u % 4 ~= 0) then
        return C.citic_teal_dark, ((u + z) % 3 == 0) and C.emit_core or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = function(a, b, u, v, z)
      if z == 11 then return C.stone_light end
      if z >= 3 and z <= 7 and (v % 4 ~= 0) then
        return C.citic_teal_dark, (v % 3 == 0) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z >= 10 then return C.paper_cream end
      if z >= 3 and z <= 7 then return C.citic_teal_mid, C.emit_gold end
      return C.stone_sun
    end,
    top = function(a, b, u, v)
      return ((u + v) % 7 == 0) and C.stone_light or C.stone_crown
    end,
  })

  -- Helper for the two curved/chamfered 38F international apartment wings tucked BEHIND/NORTH
  -- of the main tower's shoulders (v = 3..18 vs main tower front at v = 29!)
  local function drawBackWing(u0, u1, seed)
    solidBox(t, ox, oy, u0, 3, u1, 18, 11, 45, {
      chamfer = 3,
      sw = C.citic_teal_mid,
      se = C.citic_teal_dark,
      top = C.stone_crown,
      chamferFace = function(px, zr)
        if px == 0 or px == 6 then return C.steel_light end
        if zr % 3 == 0 then return C.steel_light end
        local h = G.hash(px, math.floor(zr / 3), seed + 9) % 10
        return C.citic_teal_mid, (h < 3) and C.emit_gold or G.TRANSPARENT
      end,
    })
    -- Horizontal banded silver-blue apartment glass matching citic_plaza_day.jpg
    curtainWallClean(t, ox, oy, "sw", {
      u0 = u0 + 3, u1 = u1 - 3, v = 18, z0 = 12, z1 = 44,
      glassCol = C.citic_teal_mid, glassHi = C.citic_teal_hi,
      mullionCol = C.steel_light, spandrelCol = C.paper_cream,
      mullionStep = 4, floorStep = 3, emitChance = 34,
      emitColors = { C.emit_gold, C.emit_orange, C.emit_core },
      seed = seed,
    })
    curtainWallClean(t, ox, oy, "se", {
      v0 = 6, v1 = 15, u = u1, z0 = 12, z1 = 44,
      glassCol = C.citic_teal_dark, glassHi = C.citic_teal_mid,
      mullionCol = C.steel_mid, spandrelCol = C.steel_light,
      mullionStep = 4, floorStep = 3, emitChance = 28,
      emitColors = { C.emit_gold, C.emit_orange },
      seed = seed + 37,
    })
    roofParapet(t, ox, oy, u0, 3, u1, 18, 45, 2, {
      chamfer = 3, lit = C.paper_cream, shade = C.stone_mid, top = C.paper_ivory,
      emitTop = C.festive_gold,
    })
  end

  -- NW Back-Left Wing drawn FIRST (behind main tower's left shoulder!)
  drawBackWing(8, 27, 211)

  -- 2. HERO MAIN CHAMFERED TURQUOISE & SILVER TOWER standing proudly FORWARD (u=27..53, v=7..29, z=11..88, chamfer=5)
  solidBox(t, ox, oy, 27, 7, 53, 29, 11, 88, {
    chamfer = 5,
    sw = function(a, zr, u, v, z)
      -- Authentic CITIC facade (citic_plaza_day.jpg): broad pale silver-aluminum framing piers
      -- flanking a crisp central vertical turquoise-blue horizontal-slit glass ribbon!
      local relCenter = math.abs(u - 40)
      -- Upper iconic notched vertical glass cylinder slot near top (z=77..86)
      if z >= 77 and z <= 86 and relCenter <= 3 then
        if relCenter == 3 then return C.steel_mid end
        return (z % 2 == 0) and C.crystal_hi or C.citic_teal_mid,
               (z >= 79 and z <= 85) and C.neon_cyan or G.TRANSPARENT
      end
      if relCenter <= 4 then
        -- Central turquoise-jade vertical glass band with crisp horizontal aluminum louvers
        if zr % 3 == 0 then return C.paper_cream end
        local h = G.hash(u, math.floor(zr / 3), 307) % 100
        local em = (h < 40) and ((h % 3 == 0) and C.emit_core or C.emit_gold) or G.TRANSPARENT
        return (relCenter <= 1) and C.citic_teal_hi or C.citic_teal_mid, em
      end
      -- Outer pale silver-aluminum cladding piers with subtle horizontal joints & side windows
      if zr % 24 <= 1 and zr > 4 then return C.steel_mid end
      if relCenter == 6 or relCenter == 7 then
        if zr % 4 ~= 0 then
          local h = G.hash(u, math.floor(zr / 4), 319) % 100
          return C.citic_teal_mid, (h < 30) and C.emit_gold or G.TRANSPARENT
        end
      end
      return (zr % 4 == 0) and C.steel_light or C.paper_cream
    end,
    se = function(a, zr, u, v, z)
      local relCenter = math.abs(v - 18)
      if z >= 77 and z <= 86 and relCenter <= 2 then
        return C.citic_teal_dark, (z >= 79 and z <= 85) and C.neon_cyan or G.TRANSPARENT
      end
      if relCenter <= 3 then
        if zr % 3 == 0 then return C.steel_light end
        local h = G.hash(v, math.floor(zr / 3), 331) % 100
        local em = (h < 32) and ((h % 2 == 0) and C.emit_gold or C.emit_orange) or G.TRANSPARENT
        return C.citic_teal_dark, em
      end
      if zr % 24 <= 1 and zr > 4 then return C.steel_dark end
      if relCenter == 5 then
        if zr % 4 ~= 0 then
          local h = G.hash(v, math.floor(zr / 4), 347) % 100
          return C.citic_teal_dark, (h < 26) and C.emit_gold or G.TRANSPARENT
        end
      end
      return (zr % 4 == 0) and C.steel_mid or C.steel_light
    end,
    top = C.stone_crown,
    chamferFace = function(px, zr, u, v, z)
      -- Prominent 45-degree corner chamfer catching bright turquoise & silver-ivory reflections
      if px == 0 or px == 10 then
        local em = (z > 16 and z % 2 == 0) and C.neon_cyan or G.TRANSPARENT
        return C.paper_ivory, em
      end
      if zr % 24 <= 1 and zr > 4 then return C.steel_dark end
      if zr % 3 == 0 then return C.paper_cream end
      if px == 5 then return C.steel_light end
      local h = G.hash(math.floor(px / 3), math.floor(zr / 3), 509) % 100
      local em = (h < 36) and ((h % 3 == 0) and C.emit_core or ((h % 3 == 1) and C.emit_gold or C.crystal_hi)) or G.TRANSPARENT
      return (px <= 5) and C.citic_teal_hi or C.citic_teal_mid, em
    end,
  })

  -- Glowing turquoise-cyan corner accent ribs on outer SW-left & SE-right chamfer edges
  for z = 14, 87 do
    local isSp = (z % 4 == 0)
    local lx, ly = G.proj(ox, oy, 32, 29, z)
    plot(t, lx, ly, isSp and C.paper_ivory or C.steel_light, G.NORM_WALL_SW,
         (z % 2 == 0) and C.neon_cyan or G.TRANSPARENT)
    local rx, ry = G.proj(ox, oy, 53, 12, z)
    plot(t, rx, ry, isSp and C.steel_light or C.steel_mid, G.NORM_WALL_SE,
         (z % 2 == 0) and C.neon_cyan or G.TRANSPARENT)
  end

  -- 3. Stepped Mechanical Crown Collar + Iconic Red "中信" Sign Block (z=88..96)
  solidBox(t, ox, oy, 30, 10, 50, 26, 88, 96, {
    chamfer = 4,
    sw = function(a, b, u, v, z)
      if z == 96 then return C.paper_ivory, C.crystal_hi end
      -- Iconic red "中信" crown signage plaque centered on SW main face!
      if z >= 91 and z <= 94 and u >= 36 and u <= 44 then
        local stroke = (z == 92 or z == 93) and (u == 37 or u == 39 or u == 42 or u == 43)
        return stroke and C.festive_crimson or C.paper_ivory,
               stroke and C.festive_crimson or C.emit_core
      end
      if z == 90 then return C.citic_teal_hi, C.neon_cyan end
      return (a % 2 == 0) and C.paper_cream or C.steel_light
    end,
    se = function(a, b, u, v, z)
      if z == 96 then return C.steel_light, C.crystal_hi end
      if z >= 91 and z <= 94 and v >= 15 and v <= 21 then
        local stroke = (z == 92 or z == 93) and (v == 16 or v == 18 or v == 20)
        return stroke and C.festive_crimson or C.stone_crown,
               stroke and C.festive_crimson or C.emit_gold
      end
      if z == 90 then return C.citic_teal_mid, C.neon_cyan end
      return (a % 2 == 0) and C.steel_light or C.steel_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z == 96 then return C.paper_ivory, C.crystal_hi end
      if z == 90 or z == 91 then return C.crystal_hi, C.neon_cyan end
      return (px % 2 == 0) and C.paper_ivory or C.citic_teal_hi,
             (z == 93) and C.festive_gold or G.TRANSPARENT
    end,
    top = C.stone_crown,
  })
  solidBox(t, ox, oy, 34, 13, 46, 23, 96, 98, {
    chamfer = 2, sw = C.paper_cream, se = C.steel_light, top = C.paper_ivory,
  })

  -- 4. ICONIC TWIN SLENDER WHITE/SILVER ANTENNA SPIRES (symmetrical left & right corners of crown!)
  local function drawSpire(uPos, vPos, zBase, zTop)
    for z = zBase, zTop do
      local sx, sy = G.proj(ox, oy, uPos, vPos, z)
      local frac = (z - zBase) / math.max(1, zTop - zBase)
      local em = (z == zTop) and C.crystal_hi
                 or ((z % 2 == 0) and C.neon_cyan or C.crystal_hi)
      if frac < 0.30 then
        plot(t, sx - 1, sy, C.paper_ivory, G.NORM_WALL_SW, em)
        plot(t, sx,     sy, C.steel_light, G.NORM_CAMERA,  em)
      else
        plot(t, sx, sy, C.paper_ivory, G.NORM_CAMERA, em)
      end
    end
  end
  drawSpire(33, 23, 98, 116)
  drawSpire(47, 13, 98, 116)

  -- NE Back-Right Wing tucked north-flanking behind the main tower's right shoulder (v=3..18)!
  drawBackWing(54, 72, 263)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "citic_plaza", ax, ay, {
    footprint = { 5, 2 },
    grid = { 22, 5 },
  })
end

-- ============================================================================
-- 3. TIANHE SPORTS CENTER (天河体育中心) — 192x128, anchor (96, 120)
--    Authentic 品-formation: Main white oval stadium centered, Hexagonal
--    Gymnasium tucked SW (left-front) and Natatorium tucked SE (right-front)!
-- ============================================================================
local function build_tianhe_sports_center()
  local W, H = 192, 128
  local ax, ay = 96, 120
  local ox, oy = lotOrigin(ax, ay, 96, 80)
  local t = G.newTriple(W, H)

  -- 1. Landscaped emerald square-cut park plinth with granite walkways
  solidBox(t, ox, oy, 6, 6, 90, 74, 0, 3, {
    chamfer = 5,
    sw = C.stone_sun,
    se = C.stone_mid,
    chamferFace = C.stone_light,
    top = function(a, b, u, v)
      local nearAxisU = math.abs(u - 48) <= 4
      local nearAxisV = math.abs(v - 38) <= 4
      local border    = (u <= 10 or u >= 86 or v <= 10 or v >= 70)
      if border or nearAxisU or nearAxisV then
        return ((u + v) % 4 == 0) and C.stone_light or C.stone_crown
      end
      local h = G.hash(math.floor(u / 2), math.floor(v / 2), 61) % 5
      if h == 0 then return C.grass_sun
      elseif h <= 2 then return C.grass_mid
      else return C.grass_shade end
    end,
  })

  -- 2. Back park trees (drawn BEFORE stadium bowl so stadium cleanly occludes them!)
  for i, pt in ipairs({ { 16, 14 }, { 26, 11 }, { 74, 12 }, { 82, 22 } }) do
    local tx, ty = G.proj(ox, oy, pt[1], pt[2], 3)
    plazaTree(t, tx, ty, (i == 2) and "kapok" or "banyan", 0.48, 70 + i * 19)
  end

  -- 3. HERO WHITE OVAL STADIUM BOWL centered slightly North (cx=96, cy=71) for 品-formation!
  local cx, cy = 96, 71

  -- 3a. Inner lush emerald football pitch + terracotta running track (z = 4)
  G.ellipticalSlice(t, cx, cy, 4, 33, 16.5, {
    shader = function(dx, dy, ang, r)
      if r >= 0.72 then
        local laneLine = (math.abs(r - 0.86) < 0.04)
        local col = laneLine and C.stone_crown or ((dx < 0) and C.terra_sun or C.terra_mid)
        return col, G.TRANSPARENT, 0.0, 0.78, 0.62
      end
      local axAbs, ayAbs = math.abs(dx), math.abs(dy)
      local centerCircle = math.abs(math.sqrt((dx / 6.2)^2 + (dy / 3.1)^2) - 1.0) < 0.16
      local halfLine = (axAbs <= 0.6 and r < 0.68)
      local boxLine  = (axAbs >= 15 and axAbs <= 21 and ayAbs <= 6 and (axAbs >= 20 or axAbs <= 16 or ayAbs >= 5))
      local outerPitch = (math.abs(r - 0.69) < 0.05)
      if centerCircle or halfLine or boxLine or outerPitch then
        return C.paper_ivory, G.TRANSPARENT, 0.0, 0.78, 0.62
      end
      local stripe = (math.floor((dx + 40) / 4) % 2 == 0)
      local col = stripe and C.grass_sun or C.grass_mid
      local em = (r > 0.60 and (math.floor(dx + dy) % 4 == 0)) and C.emit_gold or G.TRANSPARENT
      return col, em, 0.0, 0.78, 0.62
    end,
  })

  -- 3b. Stepped seating tiers & outer sculpted white concrete stadium bowl (z = 4..16)
  for z = 4, 16 do
    local frac = (z - 4) / 12.0
    local rx = 42.5 + frac * 7.2
    local ry = rx * 0.5
    local innerFrac = 0.70 - frac * 0.04
    G.ellipticalSlice(t, cx, cy, z, rx, ry, {
      hollow = innerFrac,
      shader = function(dx, dy, ang, r)
        local isOuter = (r >= 0.90)
        local isInnerRim = (r <= innerFrac + 0.07)
        local rib = (math.abs(math.sin(ang * 16)) > 0.90)
        if isOuter then
          local portal = (z >= 5 and z <= 8 and math.abs(math.sin(ang * 8)) < 0.25)
          if portal then
            return C.steel_dark, C.emit_gold
          end
          if dx < -6 then
            return rib and C.paper_ivory or C.paper_cream, G.TRANSPARENT
          elseif dx < 10 then
            return rib and C.stone_crown or C.stone_sun, G.TRANSPARENT
          else
            return rib and C.stone_light or C.stone_mid, G.TRANSPARENT
          end
        else
          if isInnerRim and z == 16 then
            return C.paper_ivory, C.emit_core
          end
          local seatBand = z % 3
          if seatBand == 0 then
            return (dy < 0) and C.tunic_cobalt or C.stone_light, G.TRANSPARENT, 0.0, 0.65, 0.75
          elseif seatBand == 1 then
            return (dy < 0) and C.stone_sun or C.stone_mid, G.TRANSPARENT, 0.0, 0.65, 0.75
          else
            return (dy < 0) and C.awning_red or C.stone_shade, G.TRANSPARENT, 0.0, 0.65, 0.75
          end
        end
      end,
    })
  end

  -- 3c. Iconic Curved White Saddle Canopy Roof Rim + Warm Ring Floodlights (z = 17..21)
  for z = 17, 21 do
    local frac = (z - 17) / 4.0
    local rx = 49.7 - frac * 2.5
    local ry = rx * 0.5
    G.ellipticalSlice(t, cx, cy, z, rx, ry, {
      hollow = 0.67 + frac * 0.06,
      shader = function(dx, dy, ang, r)
        local saddle = 0.65 + 0.35 * math.cos(ang * 2)
        if z > 18 + saddle * 3.0 then return nil end
        local rib = (math.abs(math.sin(ang * 18)) > 0.92)
        local isInnerLip = (r < 0.75)
        local isFlood = isInnerLip and (z >= 18) and (math.abs(math.sin(ang * 12)) > 0.65)
        local col
        if z >= 20 or dx < -8 then
          col = rib and C.stone_light or C.paper_ivory
        elseif dx < 12 then
          col = rib and C.stone_mid or C.paper_cream
        else
          col = rib and C.stone_shade or C.stone_sun
        end
        local em = isFlood and C.emit_core or (isInnerLip and (z == 17) and C.emit_gold or G.TRANSPARENT)
        return col, em, dx / math.max(rx, 1) * 0.35, 0.80, 0.55
      end,
    })
  end

  -- 4. Authentic Flanking Civic Halls in 品-formation (drawn after stadium since they sit SW & SE in foreground!):
  -- 4a. Tianhe Gymnasium (天河体育馆) tucked SW (u=10..26, v=53..69): hexagonal/chamfered white civic hall!
  solidBox(t, ox, oy, 10, 53, 26, 69, 3, 10, {
    chamfer = 4,
    sw = function(a, b, u, v, z)
      if z == 10 then return C.paper_ivory end
      if z >= 5 and z <= 8 and a % 3 ~= 0 then return C.glass_tint, C.emit_gold end
      return C.paper_cream
    end,
    se = function(a, b, u, v, z)
      if z == 10 then return C.stone_crown end
      if z >= 5 and z <= 8 and a % 3 ~= 0 then return C.window_glass, C.emit_gold end
      return C.stone_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z >= 5 and z <= 8 and px % 2 == 1 then return C.glass_tint, C.emit_core end
      return C.paper_cream
    end,
    top = function(a, b, u, v)
      -- Hexagonal ribbed dome cap hint
      local d = math.abs(u - 18) + math.abs(v - 61)
      return (d <= 4) and C.paper_ivory or ((d % 3 == 0) and C.stone_light or C.paper_cream)
    end,
  })
  -- 4b. Tianhe Natatorium (天河游泳馆) tucked SE (u=68..86, v=53..68): sleek rounded white & aqua-skylight hall!
  solidBox(t, ox, oy, 68, 53, 86, 68, 3, 9, {
    chamfer = 3,
    sw = function(a, b, u, v, z)
      if z == 9 then return C.paper_ivory end
      if z >= 5 and z <= 7 and a % 3 ~= 0 then return C.crystal_mid, C.crystal_hi end
      return C.paper_cream
    end,
    se = function(a, b, u, v, z)
      if z == 9 then return C.stone_crown end
      if z >= 5 and z <= 7 and a % 3 ~= 0 then return C.glass_tint, C.neon_cyan end
      return C.stone_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z >= 5 and z <= 7 then return C.crystal_hi, C.crystal_hi end
      return C.paper_cream
    end,
    top = function(a, b, u, v)
      -- Luminous aqua pool skylight bars across the Natatorium roof
      if u >= 72 and u <= 82 and v >= 57 and v <= 64 and (u % 3 == 0) then
        return C.crystal_mid, C.crystal_hi
      end
      return C.paper_ivory
    end,
  })

  -- 5. Front-perimeter emerald banyan/kapok park trees (strictly clear of both civic halls & stadium!)
  for i, pt in ipairs({ { 38, 69 }, { 56, 69 }, { 83, 44 }, { 79, 34 } }) do
    local tx, ty = G.proj(ox, oy, pt[1], pt[2], 3)
    plazaTree(t, tx, ty, (i % 2 == 1) and "kapok" or "banyan", 0.46, 120 + i * 23)
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "tianhe_sports_center", ax, ay, {
    footprint = { 6, 5 },
    grid = { 22, 10 },
  })
end

-- ============================================================================
-- 4. PARC CENTRAL (天环广场) — 128x80, anchor (64, 72)
-- ============================================================================
local function build_parc_central()
  local W, H = 128, 80
  local ax, ay = 64, 72
  local ox, oy = lotOrigin(ax, ay, 64, 48)
  local t = G.newTriple(W, H)

  -- 1. Street-level granite deck framing the sunken emerald garden courtyard
  solidBox(t, ox, oy, 3, 3, 61, 45, 0, 3, {
    chamfer = 4,
    sw = C.stone_sun,
    se = C.stone_mid,
    chamferFace = C.stone_light,
    top = function(a, b, u, v)
      local du = (u - 32) / 22.0
      local dv = (v - 24) / 16.0
      local r2 = du * du + dv * dv
      if r2 < 0.16 then
        local foam = (math.abs(r2 - 0.12) < 0.03)
        return foam and C.water_bright or C.water_sun,
               foam and C.neon_cyan or G.TRANSPARENT
      elseif r2 < 0.62 then
        if math.abs(du) < 0.13 or math.abs(dv) < 0.13 then
          return C.stone_crown
        end
        local h = G.hash(u, v, 88) % 3
        return (h == 0) and C.grass_sun or ((h == 1) and C.grass_mid or C.jungle_sun)
      end
      return ((u + v) % 5 == 0) and C.stone_light or C.stone_crown
    end,
  })

  -- Sunken garden shrubs flanking (NOT inside!) the turquoise central reflecting pool
  local cx, cy = 64, 44
  plazaTree(t, cx - 12, cy - 1, "banyan", 0.30, 44)
  plazaTree(t, cx + 11, cy - 2, "kapok",  0.30, 49)

  -- 2. Warm glowing sunken glass boutique storefronts tucked beneath the canopies
  for z = 3, 7 do
    G.ellipticalSlice(t, cx, cy, z, 35, 17, {
      hollow = 0.60,
      shader = function(dx, dy, ang, r)
        local gap = (math.abs(ang - 0.45) < 0.30) or (math.abs(ang + 2.68) < 0.30)
        if gap or r < 0.74 then return nil end
        local mull = (math.abs(math.sin(ang * 14)) > 0.88)
        if mull then
          return (dx < 0) and C.steel_light or C.steel_mid, G.TRANSPARENT
        end
        local warm = (z >= 4 and z <= 6)
        local em = warm and ((math.floor(ang * 8) % 2 == 0) and C.emit_gold or C.emit_core) or G.TRANSPARENT
        return (dx < 0) and C.glass_tint or C.window_glass, em
      end,
    })
  end

  -- 3. ICONIC DOUBLE-KOI ("双鲤戏水") SWEEPING SILVERY-WHITE CANOPIES (z = 8..13)
  for z = 8, 13 do
    local frac = (z - 8) / 5.0
    local rx = 42.0 - frac * 2.2
    local ry = 20.0 - frac * 1.1
    G.ellipticalSlice(t, cx, cy, z, rx, ry, {
      hollow = 0.48 + frac * 0.14,
      shader = function(dx, dy, ang, r)
        -- Two sweeping yin-yang koi arcs curling cleanly around the sunken courtyard
        local koi1 = (ang > 0.55 and ang < 2.95) or (ang < -2.78)
        local koi2 = (ang > -2.55 and ang < 0.20)
        local tipDist1 = math.min(math.abs(ang - 0.55), math.abs(ang - 2.95))
        local tipDist2 = math.min(math.abs(ang + 2.55), math.abs(ang - 0.20))
        local inKoi = false
        local archH = 0.0
        if koi1 then
          local t1 = G.clamp(tipDist1 / 0.85, 0.0, 1.0)
          archH = 1.0 + t1 * 4.5
          if r >= 0.52 + (1.0 - t1) * 0.18 and r <= 0.98 - (1.0 - t1) * 0.10 then inKoi = true end
        elseif koi2 then
          local t2 = G.clamp(tipDist2 / 0.85, 0.0, 1.0)
          archH = 1.0 + t2 * 4.5
          if r >= 0.52 + (1.0 - t2) * 0.18 and r <= 0.98 - (1.0 - t2) * 0.10 then inKoi = true end
        end
        if not inKoi or (z - 8) > archH then return nil end

        local isEdge = (r < 0.57 or r > 0.92 or (z - 8) >= archH - 0.8)
        -- Lush emerald rooftop terrace garden shelf tucked inside the crescent curve (parc_central_aerial.jpg!)
        local isGreenTerrace = (z == 9 or z == 10) and (r >= 0.57 and r <= 0.67) and (math.abs(math.sin(ang * 2)) > 0.25)
        local isSkylight = (r > 0.69 and r < 0.83 and z >= 10 and math.abs(math.sin(ang * 12)) < 0.55)
        -- Smooth upper-left directional shading across the curved silver shells (no hard vertical seam!)
        local litScore = -(dx / math.max(rx, 1.0)) * 0.72 - (dy / math.max(ry, 1.0)) * 0.35 + frac * 0.35
        local col, em
        em = G.TRANSPARENT
        if isGreenTerrace then
          col = (litScore > 0.0) and C.grass_sun or C.jungle_mid
        elseif isSkylight then
          col = (litScore > 0.0) and C.crystal_hi or C.crystal_mid
          em  = C.emit_core
        elseif isEdge then
          col = (litScore > -0.15) and C.paper_ivory or C.steel_light
          if z == 8 or z == 9 then em = C.festive_gold end
        else
          if litScore > 0.32 then col = C.paper_ivory
          elseif litScore > 0.02 then col = C.paper_cream
          elseif litScore > -0.28 then col = C.steel_light
          else col = C.stone_mid end
        end
        local cnx = G.clamp(dx / math.max(rx, 1), -1, 1) * 0.45
        return col, em, cnx, 0.78, 0.58
      end,
    })
  end

  -- Outer plaza corner trees
  local px1, py1 = G.proj(ox, oy, 7, 39, 3)
  plazaTree(t, px1, py1, "kapok", 0.40, 51)
  local px2, py2 = G.proj(ox, oy, 57, 9, 3)
  plazaTree(t, px2, py2, "banyan", 0.40, 63)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "parc_central", ax, ay, {
    footprint = { 4, 3 },
    grid = { 22, 15 },
  })
end

-- ============================================================================
-- 5. TEEMALL & TEEM TOWER (天河城) — 112x112, anchor (56, 104), height ~58px
-- ============================================================================
local function build_teemall()
  local W, H = 112, 112
  local ax, ay = 56, 104
  local ox, oy = lotOrigin(ax, ay, 48, 48)
  local t = G.newTriple(W, H)

  -- 1. Bustling 7-story Teemall Retail Podium (u=3..45, v=3..45, z=0..20)
  solidBox(t, ox, oy, 3, 3, 45, 45, 0, 20, {
    chamfer = 3,
    sw = function(a, b, u, v, z)
      if z <= 1 then return C.stone_mid end
      if z >= 19 then return C.paper_cream end
      if z >= 10 and z <= 12 and u >= 12 and u <= 36 then
        if u % 6 == 0 then return C.festive_gold, C.festive_gold end
        return C.festive_crimson, C.emit_orange
      end
      if (z >= 3 and z <= 8) or (z >= 14 and z <= 17) then
        if u % 4 == 0 then return C.stone_sun end
        local h = G.hash(math.floor(u / 4), z, 401) % 10
        local em = (h < 7) and ((h % 2 == 0) and C.emit_gold or C.emit_core) or G.TRANSPARENT
        return C.glass_tint, em
      end
      return C.plaster_sun
    end,
    se = function(a, b, u, v, z)
      if z == 20 then return C.stone_light end
      if z >= 10 and z <= 12 and v >= 12 and v <= 36 then
        return C.awning_red, (v % 3 ~= 0) and C.emit_orange or G.TRANSPARENT
      end
      if (z >= 3 and z <= 8) or (z >= 14 and z <= 17) then
        if v % 4 == 0 then return C.stone_mid end
        local h = G.hash(math.floor(v / 4), z, 419) % 10
        return C.window_glass, (h < 6) and C.emit_gold or G.TRANSPARENT
      end
      return C.plaster_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z >= 19 or z <= 1 then return C.paper_cream end
      if px == 0 or px == 6 then return C.stone_sun end
      if z >= 10 and z <= 12 then return C.festive_gold, C.emit_core end
      if z % 5 == 0 then return C.paper_cream end
      return C.crystal_mid, C.emit_core
    end,
    top = function(a, b, u, v)
      if u >= 16 and u <= 36 and v >= 26 and v <= 39 then
        local bar = (u % 4 == 0 or v % 4 == 0)
        return bar and C.steel_light or C.crystal_mid,
               bar and G.TRANSPARENT or C.emit_gold
      end
      return C.stone_crown
    end,
  })
  roofParapet(t, ox, oy, 3, 3, 45, 45, 20, 1, {
    chamfer = 3, lit = C.paper_cream, shade = C.stone_mid, top = C.paper_ivory,
  })

  -- 2. Main Teem Tower (back-west corner, u=6..24, v=6..24, z=20..56)
  solidBox(t, ox, oy, 6, 6, 24, 24, 20, 56, {
    chamfer = 2,
    sw = C.plaster_sun, se = C.plaster_mid, top = C.stone_crown,
    chamferFace = function(px, zr)
      if px == 0 or px == 4 then return C.paper_cream end
      if zr % 4 == 0 then return C.stone_sun end
      return C.glass_tint, (zr % 8 == 2) and C.emit_gold or G.TRANSPARENT
    end,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 8, u1 = 22, v = 24, z0 = 21, z1 = 55,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.paper_cream, spandrelCol = C.stone_sun,
    mullionStep = 3, floorStep = 4, emitChance = 38,
    emitColors = { C.emit_gold, C.emit_core, C.emit_orange },
    seed = 443,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 8, v1 = 22, u = 24, z0 = 21, z1 = 55,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_mid, spandrelCol = C.plaster_mid,
    mullionStep = 3, floorStep = 4, emitChance = 30,
    emitColors = { C.emit_gold, C.emit_orange },
    seed = 457,
  })
  solidBox(t, ox, oy, 9, 9, 21, 21, 56, 60, {
    chamfer = 1,
    sw = function(a, b, u, v, z) return (z == 59) and C.paper_ivory or C.stone_sun, (z == 59) and C.festive_gold or G.TRANSPARENT end,
    se = function(a, b, u, v, z) return (z == 59) and C.stone_light or C.stone_mid, (z == 59) and C.emit_gold or G.TRANSPARENT end,
    chamferFace = C.paper_cream,
    top = C.paper_ivory,
  })

  -- 3. Secondary Sheraton Wing Tower (east-back corner, u=27..41, v=7..21, z=20..44)
  solidBox(t, ox, oy, 27, 7, 41, 21, 20, 44, {
    chamfer = 1, sw = C.stone_sun, se = C.stone_mid, top = C.stone_crown,
    chamferFace = C.stone_crown,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 28, u1 = 40, v = 21, z0 = 21, z1 = 43,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.stone_crown, spandrelCol = C.stone_sun,
    mullionStep = 3, floorStep = 4, emitChance = 34,
    emitColors = { C.emit_gold, C.emit_core },
    seed = 479,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 8, v1 = 20, u = 41, z0 = 21, z1 = 43,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 4, emitChance = 28,
    emitColors = { C.emit_gold, C.emit_orange },
    seed = 491,
  })
  roofParapet(t, ox, oy, 27, 7, 41, 21, 44, 1, {
    chamfer = 1, lit = C.paper_cream, shade = C.stone_mid, top = C.paper_ivory,
    emitTop = C.emit_gold,
  })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "teemall", ax, ay, {
    footprint = { 3, 3 },
    grid = { 15, 15 },
  })
end

-- ============================================================================
-- 6. GRANDVIEW MALL (正佳广场) — 128x112, anchor (64, 104), height ~52px
--    Authentic K3.2: bold brick-red & noble-grey + warm-gold aluminum cladding,
--    glass "lantern" entrance drum, curved sail-shaped canopy crown & NW Marriott tower!
-- ============================================================================
local function build_grandview_mall()
  local W, H = 128, 112
  local ax, ay = 64, 104
  local ox, oy = lotOrigin(ax, ay, 64, 48)
  local t = G.newTriple(W, H)

  -- 1. Broad Grandview Retail Atrium Podium (u=3..61, v=4..44, z=0..20)
  --    Authentic red-grey cladding blocks + warm-gold aluminum panels!
  solidBox(t, ox, oy, 3, 4, 61, 44, 0, 20, {
    chamfer = 3,
    sw = function(a, b, u, v, z)
      if z <= 1 then return C.stone_shade end
      -- Upper warm-gold aluminum crown band
      if z == 19 or z == 18 then return C.festive_gold, C.festive_gold end
      -- Protruding central glass "lantern" entrance volume (u=26..38)
      if u >= 26 and u <= 38 and z >= 2 and z <= 17 then
        if u == 26 or u == 38 or z == 10 then return C.ochre_light, C.festive_gold end
        if (u - 26) % 3 == 0 then return C.steel_light end
        return C.crystal_mid, (z >= 3 and z <= 16) and C.emit_core or G.TRANSPARENT
      end
      -- Bold alternating red-cladding & noble-grey architectural blocks + warm-gold fascia strip
      if z == 11 or z == 12 then
        return (u % 5 == 0) and C.festive_gold or C.ochre_light,
               (u % 2 == 0) and C.festive_gold or G.TRANSPARENT
      end
      local redBay = (u >= 9 and u <= 22) or (u >= 42 and u <= 55)
      if redBay then
        if z >= 3 and z <= 7 and u % 4 ~= 0 then
          return C.window_glass, C.emit_gold
        end
        if z == 15 and u % 3 ~= 0 then return C.festive_crimson, C.festive_crimson end
        return (z >= 13) and C.awning_red or C.brick_warm
      end
      if z >= 3 and z <= 8 and u % 4 ~= 0 then
        return C.window_glass, C.emit_gold
      end
      return (z % 4 == 0) and C.steel_dark or C.steel_mid
    end,
    se = function(a, b, u, v, z)
      if z == 19 or z == 18 then return C.ochre_mid, C.emit_gold end
      if z == 11 or z == 12 then return C.ochre_mid, C.emit_gold end
      local redBay = (v >= 11 and v <= 22) or (v >= 28 and v <= 37)
      if redBay then
        if z >= 3 and z <= 7 and v % 4 ~= 0 then return C.steel_dark, C.emit_gold end
        return C.terra_shade
      end
      if z >= 3 and z <= 8 and v % 4 ~= 0 then return C.steel_dark, C.emit_orange end
      return C.steel_dark
    end,
    chamferFace = function(px, zr, u, v, z)
      if z <= 1 then return C.stone_shade end
      if z >= 18 then return C.festive_gold, C.emit_core end
      if z == 11 or z == 12 then return C.festive_crimson, C.festive_crimson end
      if px == 0 or px == 6 then return C.ochre_light end
      return C.brick_warm, (z >= 4 and z <= 9) and C.emit_gold or G.TRANSPARENT
    end,
    top = function(a, b, u, v)
      if u >= 28 and u <= 56 and v >= 24 and v <= 40 then
        if u % 5 == 0 or v % 4 == 0 then return C.steel_light end
        return C.crystal_mid, C.emit_gold
      end
      return C.stone_light
    end,
  })

  -- 2. NW HERO GRANDVIEW MARRIOTT HOTEL TOWER (48F, positioned at authentic NW corner: u=8..28, v=7..25, z=20..49!)
  solidBox(t, ox, oy, 8, 7, 28, 25, 20, 49, {
    chamfer = 2, sw = C.stone_sun, se = C.stone_mid, top = C.stone_crown,
    chamferFace = function(px, zr)
      if px == 0 or px == 4 then return C.paper_cream end
      if zr % 5 == 0 then return C.ochre_light, C.festive_gold end
      return C.glass_tint
    end,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 10, u1 = 26, v = 25, z0 = 21, z1 = 48,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.paper_cream, spandrelCol = C.ochre_light,
    mullionStep = 3, floorStep = 4, emitChance = 38,
    emitColors = { C.emit_gold, C.emit_core, C.festive_gold },
    seed = 577,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 9, v1 = 23, u = 28, z0 = 21, z1 = 48,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_sun, spandrelCol = C.ochre_mid,
    mullionStep = 3, floorStep = 4, emitChance = 30,
    emitColors = { C.emit_gold, C.emit_orange },
    seed = 593,
  })
  -- Marriott glowing crown parapet (total height z=52 matching central_axis.json scaledHeightPx!)
  solidBox(t, ox, oy, 11, 9, 25, 23, 49, 52, {
    chamfer = 2,
    sw = function(a, b, u, v, z)
      return (z == 51) and C.paper_ivory or C.festive_crimson,
             (z == 51) and C.emit_core or C.festive_crimson
    end,
    se = function(a, b, u, v, z)
      return (z == 51) and C.stone_crown or C.awning_red,
             (z == 51) and C.emit_gold or C.festive_crimson
    end,
    chamferFace = function() return C.paper_ivory, C.emit_core end,
    top = C.paper_ivory,
  })

  -- 3. Secondary Eastern 25F Office Wing (u=34..54, v=7..21, z=20..36)
  solidBox(t, ox, oy, 34, 7, 54, 21, 20, 36, {
    chamfer = 1, sw = C.stone_sun, se = C.stone_mid, chamferFace = C.paper_cream, top = C.stone_crown,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 35, u1 = 53, v = 21, z0 = 21, z1 = 35,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.paper_cream, spandrelCol = C.stone_sun,
    mullionStep = 3, floorStep = 4, emitChance = 34,
    emitColors = { C.emit_gold, C.emit_core },
    seed = 547,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 8, v1 = 20, u = 54, z0 = 21, z1 = 35,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 4, emitChance = 28,
    emitColors = { C.emit_gold },
    seed = 563,
  })
  roofParapet(t, ox, oy, 34, 7, 54, 21, 36, 1, {
    chamfer = 1, lit = C.paper_cream, shade = C.stone_mid, top = C.paper_ivory,
    emitTop = C.festive_gold,
  })

  -- 4. SIGNATURE CURVED SAIL-SHAPED ROOF CANOPY crowning the main mall atrium (u=26..58, v=24..41, z=20..29)!
  for u = 26, 58 do
    local tU = (u - 26) / 32.0
    -- Sweeping upward sail arch peaking cleanly toward the front-east prow
    local sailH = math.floor(math.sin(tU * math.pi) * 7.5 + tU * 2.0 + 0.5)
    for v = 25, 40 do
      local tV = (v - 25) / 15.0
      local curveZ = 20 + math.floor(sailH * (0.45 + 0.55 * math.sin(tV * math.pi)) + 0.5)
      local sx, sy = G.proj(ox, oy, u, v, curveZ)
      local isRib = ((u - 26) % 6 == 0) or (v == 25 or v == 40)
      local isCrest = (v == 40)
      local col = isCrest and C.paper_ivory or (isRib and C.steel_light or ((tV < 0.55) and C.paper_cream or C.stone_sun))
      local em  = isCrest and C.festive_gold or G.TRANSPARENT
      plot(t, sx, sy, col, G.packNormal(-0.22, 0.80, 0.55), em)
      -- Fill sail underside curtain cleanly at the front edge (v=40)
      if v == 40 and curveZ > 20 then
        for zf = 21, curveZ - 1 do
          local fx, fy = G.proj(ox, oy, u, 40, zf)
          plot(t, fx, fy, ((u % 4 == 0) and C.steel_light or C.crystal_mid),
               G.NORM_WALL_SW, (zf == curveZ - 1) and C.emit_core or G.TRANSPARENT)
        end
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "grandview_mall", ax, ay, {
    footprint = { 4, 3 },
    grid = { 29, 15 },
  })
end

-- ============================================================================
-- 7. GUANGZHOU IFC / WEST TOWER (西塔) — 112x176, anchor (56, 168), height ~124px
--    Authentic K3.2: smoothly tapering rounded-triangular crystal-blue spindle
--    (widest at 1/3 height), crisp dark horizontal refuge bands in daylight, AND
--    unmistakable warm-gold horizontal light rings every ~15F at night + icy diagrid!
-- ============================================================================
local function build_gz_ifc_west()
  local W, H = 112, 176
  local ax, ay = 56, 168
  local ox, oy = lotOrigin(ax, ay, 48, 48)
  local t = G.newTriple(W, H)

  -- 1. Crisp granite civic plinth & recessed dark glass entrance colonnade (z=0..10)
  solidBox(t, ox, oy, 6, 6, 42, 42, 0, 4, {
    chamfer = 4,
    sw = C.stone_sun, se = C.stone_mid, chamferFace = C.stone_light, top = C.stone_crown,
  })
  solidBox(t, ox, oy, 11, 11, 37, 37, 4, 10, {
    chamfer = 5,
    sw = function(a, b, u, v, z)
      if a % 3 == 0 then return C.steel_light end
      return C.window_glass, (z >= 5 and z <= 8) and C.crystal_hi or G.TRANSPARENT
    end,
    se = function(a, b, u, v, z)
      if a % 3 == 0 then return C.steel_mid end
      return C.steel_dark, (z >= 5 and z <= 8) and C.neon_cyan or G.TRANSPARENT
    end,
    chamferFace = function(px, zr, u, v, z)
      if px % 3 == 0 then return C.steel_light end
      return C.glass_tint, (z >= 5 and z <= 8) and C.crystal_hi or G.TRANSPARENT
    end,
    top = C.steel_light,
  })

  -- 2. HERO SMOOTHLY TAPERING ROUNDED-TRIANGULAR DIAGRID CRYSTAL MONOLITH (z=10..126)
  local cx, cy = 56, 144
  local zStart, zEnd = 10, 126
  local zSpan = zEnd - zStart

  for z = zStart, zEnd do
    local frac = (z - zStart) / zSpan
    -- Authentic spindle curve: reaches fullest girth around 1/3 height, tapering smoothly to flat top!
    local bulge = math.sin(math.min(1.0, frac * 1.45) * math.pi * 0.65) * 1.8
    local rx = (18.0 + bulge) * (1.0 - 0.43 * (frac ^ 1.42))
    local ry = rx * 0.52

    local boundX = math.ceil(rx * 1.2 + 2)
    local boundY = math.ceil(ry * 1.2 + 2)
    local isTopCrown = (z >= zEnd - 2)
    local isHeliDeck = (z == zEnd)
    -- Authentic ~15-floor mechanical refuge bands (dark cerulean-slate in daylight, WARM-GOLD RINGS at night!)
    local zRel = z - zStart
    local isRefugeBand = (zRel >= 16 and zRel <= zSpan - 6) and ((zRel % 18) <= 1)

    for dy = -boundY, boundY do
      for dx = -boundX, boundX do
        local gx, gy = dx, dy * 2.0
        local ang = math.atan(gy, gx)
        local triMod = 1.0 + 0.095 * math.cos(3.0 * (ang - 0.52))
        local rLim = rx * triMod
        local dist = math.sqrt(gx * gx + gy * gy)
        local rNorm = dist / math.max(rLim, 1.0)

        if rNorm <= 1.0 then
          local sx = math.floor(cx + dx + 0.5)
          local sy = math.floor(cy + dy - z + 0.5)

          if isHeliDeck then
            local col, em
            em = G.TRANSPARENT
            if rNorm >= 0.80 then
              col = (dx < 2) and C.paper_ivory or C.steel_light
              em  = C.neon_cyan
            elseif rNorm >= 0.64 and rNorm <= 0.73 then
              col = C.crystal_hi
              em  = C.emit_core
            else
              local isH = (math.abs(dx) == 2 and math.abs(dy) <= 2) or (dy == 0 and math.abs(dx) <= 2)
              col = isH and C.paper_cream or C.steel_dark
            end
            plot(t, sx, sy, col, G.NORM_TOP, em)
          else
            local cnx = G.clamp(dx / math.max(rLim, 1.0), -1.0, 1.0) * 0.82
            local cnz = math.sqrt(math.max(0.14, 1.0 - cnx * cnx))
            local nCol = G.packNormal(cnx, 0.14, cnz)

            local arc = math.floor(ang * (rx * 1.08) + 0.5)
            local dPer = 10
            local d1 = (arc + z) % dPer
            local d2 = (arc - z) % dPer
            local isDiag = (d1 == 0 or d2 == 0)
            local isNode = (d1 == 0 and d2 == 0)
            local isLeftEdge  = (dx <= -math.floor(rx * 0.95))
            local isRightEdge = (dx >=  math.floor(rx * 0.95))
            local isFrontRidge = (math.abs(dx - (-2)) <= 0.5 and dy > 0)

            local lit = (dx < -1)
            local col, em
            em = G.TRANSPARENT

            if isTopCrown then
              -- Crisp icy-cyan rim + warm gold "IFC" crown accent (matching canton_tower_night_lights.jpg!)
              local isIfcMark = (z == zEnd - 1 and math.abs(dx) <= 4 and dy > 0)
              col = lit and C.paper_ivory or C.crystal_hi
              em  = isIfcMark and C.festive_gold or ((z == zEnd - 1) and C.neon_cyan or C.crystal_hi)
            elseif isRefugeBand then
              -- Subtle dark steel-slate horizontal refuge band in daylight -> iconic WARM-GOLD LIGHT RING at night!
              local isGoldRing = (zRel % 18 == 0)
              col = lit and C.steel_dark or C.coal_mid
              em  = isGoldRing and (lit and C.emit_core or C.festive_gold) or G.TRANSPARENT
            elseif isLeftEdge or isRightEdge then
              col = lit and C.paper_ivory or C.steel_light
              if z % 2 == 0 then em = C.neon_cyan end
            elseif isFrontRidge then
              col = C.crystal_hi
              if z % 2 == 0 then em = C.crystal_hi end
            elseif isDiag then
              if isNode then
                col = lit and C.paper_ivory or C.steel_light
                em  = C.crystal_hi
              else
                col = lit and C.steel_light or C.steel_mid
                if (z > 24 and (z % 2 == 0)) or (z > 88) then
                  em = lit and C.crystal_hi or C.neon_cyan
                end
              end
            else
              local sheen = ((arc * 2 + z) % 21 < 4)
              if lit then
                col = sheen and C.crystal_hi or C.crystal_mid
              else
                col = sheen and C.glass_tint or C.crystal_deep
              end
              -- Fine sparkling horizontal executive office windows inside diamond bays
              if z > 16 and z < zEnd - 5 and (z % 4 == 1) then
                local bay = math.floor(arc / 3)
                local flr = math.floor(z / 4)
                local h = G.hash(bay * 19 + 5, flr * 23 + 3, 701) % 100
                if h < 22 then
                  em = (h < 9) and C.emit_core or ((h < 15) and C.emit_gold or C.crystal_hi)
                end
              end
            end

            plot(t, sx, sy, col, nCol, em)
          end
        end
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gz_ifc_west", ax, ay, {
    footprint = { 3, 3 },
    grid = { 19, 23 },
  })
end

-- ============================================================================
-- 8. CTF FINANCE CENTRE / EAST TOWER (东塔) — 112x200, anchor (56, 192), height ~148px
--    Authentic K3.2: luminous warm ivory-cream glazed terracotta vertical mullions,
--    4 unmistakable asymmetrical "之" setback sky-terraces & champagne-gold crown!
-- ============================================================================
local function build_ctf_east_tower()
  local W, H = 112, 200
  local ax, ay = 56, 192
  local ox, oy = lotOrigin(ax, ay, 48, 48)
  local t = G.newTriple(W, H)

  -- 1. K11 Art Mall Luxury Podium Base (u=5..43, v=5..43, z=0..12)
  solidBox(t, ox, oy, 5, 5, 43, 43, 0, 12, {
    chamfer = 2,
    sw = function(a, b, u, v, z)
      if z <= 1 then return C.stone_mid end
      if z == 12 then return C.paper_ivory, C.festive_gold end
      if z >= 3 and z <= 10 and (u % 3 ~= 0) then
        return C.window_glass, (z >= 4 and z <= 9) and C.emit_gold or G.TRANSPARENT
      end
      return C.paper_cream
    end,
    se = function(a, b, u, v, z)
      if z == 12 then return C.stone_sun, C.emit_gold end
      if z >= 3 and z <= 10 and (v % 3 ~= 0) then
        return C.steel_dark, (v % 2 == 0 and z >= 5 and z <= 8) and C.emit_orange or G.TRANSPARENT
      end
      return C.stone_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z == 12 then return C.paper_ivory, C.emit_core end
      if px == 0 or px == 4 then return C.paper_ivory end
      return C.window_glass, (z >= 4 and z <= 9) and C.emit_gold or G.TRANSPARENT
    end,
    top = C.stone_crown,
  })

  -- Helper to draw each CTF stepped shaft tier with authentic warm ivory-cream glazed terracotta vertical mullions
  local function drawCtfTier(u0, v0, u1, v1, z0, z1, seed, isTopTier)
    solidBox(t, ox, oy, u0, v0, u1, v1, z0, z1, {
      chamfer = 2,
      sw = C.paper_cream,
      se = C.stone_sun,
      chamferFace = function(px, zr, u, v, z)
        if px == 0 or px == 4 then
          local em = (z % 2 == 0) and C.festive_gold or C.emit_gold
          return C.paper_ivory, em
        end
        if zr % 26 <= 1 and zr > 2 then return C.steel_dark end
        if px == 2 then return C.paper_ivory end
        return (zr % 6 == 0) and C.stone_crown or C.glass_tint
      end,
      top = function(a, b, u, v)
        local onRim = (u <= u0 + 1 or u >= u1 - 1 or v <= v0 + 1 or v >= v1 - 1)
        if onRim then
          return C.paper_ivory, C.emit_core
        end
        if not isTopTier and ((u + v) % 3 == 0) then
          return C.grass_mid
        end
        return C.stone_crown
      end,
    })

    -- Sunlit SW facade: luminous warm ivory-cream glazed terracotta vertical mullions over blue-grey glass
    curtainWallClean(t, ox, oy, "sw", {
      u0 = u0 + 2, u1 = u1 - 2, v = v1, z0 = z0 + 1, z1 = z1 - 1,
      glassCol = C.glass_tint, glassHi = C.crystal_mid,
      mullionCol = C.paper_ivory, spandrelCol = C.stone_crown,
      mullionStep = 2, floorStep = 6, refugeStep = 26, refugeCol = C.steel_dark,
      emitChance = 36, emitColors = { C.emit_core, C.festive_gold, C.emit_gold },
      seed = seed,
    })
    -- Cool SE facade: warm pearl-stone vertical mullions over cool slate glass
    curtainWallClean(t, ox, oy, "se", {
      v0 = v0 + 2, v1 = v1 - 2, u = u1, z0 = z0 + 1, z1 = z1 - 1,
      glassCol = C.window_glass, glassHi = C.glass_tint,
      mullionCol = C.stone_sun, spandrelCol = C.stone_mid,
      mullionStep = 2, floorStep = 6, refugeStep = 26, refugeCol = C.coal_mid,
      emitChance = 30, emitColors = { C.festive_gold, C.emit_gold, C.emit_orange },
      seed = seed + 41,
    })

    -- Glowing champagne-gold setback rim line at top edge of every tier
    for u = u0 + 2, u1 - 2 do
      local sx, sy = G.proj(ox, oy, u, v1, z1)
      plot(t, sx, sy, C.paper_ivory, G.NORM_TOP, C.emit_core)
    end
    for v = v0 + 2, v1 - 2 do
      local sx, sy = G.proj(ox, oy, u1, v, z1)
      plot(t, sx, sy, C.stone_crown, G.NORM_TOP, C.festive_gold)
    end
    -- Glowing outer vertical edge fins
    for z = z0 + 2, z1 do
      local lx, ly = G.proj(ox, oy, u0 + 2, v1, z)
      plot(t, lx, ly, C.paper_ivory, G.NORM_WALL_SW, (z % 2 == 0) and C.festive_gold or G.TRANSPARENT)
      local rx, ry = G.proj(ox, oy, u1, v0 + 2, z)
      plot(t, rx, ry, C.stone_crown, G.NORM_WALL_SE, (z % 2 == 0) and C.emit_gold or G.TRANSPARENT)
    end
  end

  -- 4 DRAMATIC ASYMMETRICAL "之" STEPPED SETBACK TIERS (total height z=152 -> ~148px!)
  drawCtfTier(10, 10, 38, 38, 12, 56, 811, false)
  drawCtfTier(15, 10, 38, 36, 56, 94, 829, false)
  drawCtfTier(15, 15, 35, 36, 94, 124, 853, false)
  drawCtfTier(19, 15, 35, 31, 124, 146, 877, true)

  -- Setback 4 / Asymmetrical Soaring Crown Fin Parapet (z=146..152)
  solidBox(t, ox, oy, 19, 15, 35, 22, 146, 152, {
    chamfer = 1,
    sw = function(a, b, u, v, z)
      if a % 2 == 0 then return C.paper_ivory, C.emit_core end
      return C.festive_gold, C.festive_gold
    end,
    se = function(a, b, u, v, z)
      if a % 2 == 0 then return C.stone_crown, C.festive_gold end
      return C.stone_sun, C.emit_gold
    end,
    chamferFace = function() return C.paper_ivory, C.emit_core end,
    top = function() return C.paper_ivory, C.emit_core end,
  })
  roofParapet(t, ox, oy, 19, 22, 35, 31, 146, 2, {
    chamfer = 1, lit = C.paper_ivory, shade = C.stone_sun, top = C.paper_ivory,
    emitTop = C.emit_core,
  })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "ctf_east_tower", ax, ay, {
    footprint = { 3, 3 },
    grid = { 25, 23 },
  })
end

-- ============================================================================
-- 9. CBD WEST CLUSTER (珠江新城西翼楼群) — 128x136, anchor (64, 128)
--    3 staggered modern towers including sculpted wind-turbine Pearl River Tower
-- ============================================================================
local function build_cbd_west_cluster()
  local W, H = 128, 136
  local ax, ay = 64, 128
  local ox, oy = lotOrigin(ax, ay, 48, 64)
  local t = G.newTriple(W, H)

  -- Urban granite street plinth
  solidBox(t, ox, oy, 3, 3, 45, 61, 0, 5, {
    chamfer = 2, sw = C.stone_sun, se = C.stone_mid, chamferFace = C.stone_light, top = C.stone_crown,
  })

  -- TOWER 1 (Back-North): Sculpted Pearl River Tower (珠江大厦) Silhouette (z=5..76)
  solidTaperedBox(t, ox, oy, 15.5, 15, 5, 76, {
    profile = function(frac)
      local pinch = math.sin(frac * math.pi) * 1.1
      local topCurve = (frac > 0.86) and ((frac - 0.86) / 0.14) * 2.2 or 0.0
      local hu = 9.2 - pinch * 0.5 - topCurve
      local hv = 8.8 - pinch * 0.4 - topCurve
      return hu, hv, 0, 0, 2
    end,
    sw = function(a, zr, u, v, z)
      local isTurbine = (z >= 29 and z <= 31) or (z >= 53 and z <= 55)
      if isTurbine then
        return C.coal_mid, (a % 3 == 1) and C.neon_cyan or G.TRANSPARENT
      end
      if z >= 74 then return C.paper_ivory, C.crystal_hi end
      if a % 3 == 0 then return C.steel_light, G.TRANSPARENT end
      if zr % 4 == 0 then return C.steel_mid, G.TRANSPARENT end
      local h = G.hash(math.floor(a / 3), math.floor(zr / 4), 601) % 100
      local em = (h < 34) and ((h % 3 == 0) and C.emit_core or C.emit_gold) or G.TRANSPARENT
      return ((a + zr) % 13 < 3) and C.crystal_mid or C.glass_tint, em
    end,
    se = function(a, zr, u, v, z)
      local isTurbine = (z >= 29 and z <= 31) or (z >= 53 and z <= 55)
      if isTurbine then
        return C.coal_deep, (a % 3 == 1) and C.crystal_hi or G.TRANSPARENT
      end
      if z >= 74 then return C.steel_light, C.crystal_hi end
      if a % 3 == 0 then return C.steel_mid, G.TRANSPARENT end
      if zr % 4 == 0 then return C.steel_dark, G.TRANSPARENT end
      local h = G.hash(math.floor(a / 3), math.floor(zr / 4), 619) % 100
      local em = (h < 28) and C.emit_gold or G.TRANSPARENT
      return C.window_glass, em
    end,
    chamferFace = function(px, zr, u, v, z)
      if (z >= 29 and z <= 31) or (z >= 53 and z <= 55) then return C.coal_mid, C.neon_cyan end
      if z >= 74 then return C.paper_ivory, C.crystal_hi end
      return (zr % 4 == 0) and C.steel_light or C.crystal_mid
    end,
    top = function() return C.steel_light, G.TRANSPARENT end,
  })

  -- TOWER 2 (Mid-East): Warm Limestone & Glass Skyscraper (u=26..42, v=22..38, z=5..60)
  solidBox(t, ox, oy, 26, 22, 42, 38, 5, 60, {
    chamfer = 2, sw = C.stone_sun, se = C.stone_mid, top = C.stone_crown,
    chamferFace = function(px, zr)
      if px == 0 or px == 4 then return C.paper_cream end
      return (zr % 4 == 0) and C.stone_sun or C.glass_tint
    end,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 28, u1 = 40, v = 38, z0 = 6, z1 = 59,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.stone_crown, spandrelCol = C.stone_sun,
    mullionStep = 3, floorStep = 4, emitChance = 38,
    emitColors = { C.emit_gold, C.emit_core, C.emit_orange },
    seed = 641,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 24, v1 = 36, u = 42, z0 = 6, z1 = 59,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 4, emitChance = 30,
    emitColors = { C.emit_gold, C.emit_orange },
    seed = 659,
  })
  roofParapet(t, ox, oy, 26, 22, 42, 38, 60, 2, {
    chamfer = 2, lit = C.paper_cream, shade = C.stone_mid, top = C.paper_ivory,
    emitTop = C.festive_gold,
  })

  -- TOWER 3 (South-West Foreground): Sleek Modern Teal-Glass Tower (u=8..26, v=41..57, z=5..46)
  solidBox(t, ox, oy, 8, 41, 26, 57, 5, 44, {
    chamfer = 1, sw = C.steel_light, se = C.steel_mid, top = C.stone_crown,
    chamferFace = C.steel_light,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 9, u1 = 25, v = 57, z0 = 6, z1 = 43,
    glassCol = C.citic_teal_mid, glassHi = C.crystal_hi,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 3, floorStep = 4, emitChance = 38,
    emitColors = { C.emit_core, C.emit_gold, C.crystal_hi },
    seed = 677,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 42, v1 = 56, u = 26, z0 = 6, z1 = 43,
    glassCol = C.citic_teal_dark, glassHi = C.citic_teal_mid,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 4, emitChance = 30,
    emitColors = { C.emit_gold, C.festive_gold },
    seed = 691,
  })
  solidBox(t, ox, oy, 10, 41, 24, 50, 44, 49, {
    sw = C.steel_light, se = C.steel_mid, top = C.paper_ivory,
  })
  roofParapet(t, ox, oy, 10, 41, 24, 50, 49, 1, {
    lit = C.paper_ivory, shade = C.steel_light, top = C.paper_ivory,
    emitTop = C.neon_cyan,
  })

  local tx, ty = G.proj(ox, oy, 36, 52, 5)
  plazaTree(t, tx, ty, "banyan", 0.45, 81)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "cbd_west_cluster", ax, ay, {
    footprint = { 3, 4 },
    grid = { 14, 23 },
  })
end

-- ============================================================================
-- 10. CBD EAST CLUSTER (珠江新城东翼楼群) — 128x136, anchor (64, 128)
--     3 staggered skyscrapers: Leatop Plaza angled diagrid crown + GT Land towers
-- ============================================================================
local function build_cbd_east_cluster()
  local W, H = 128, 136
  local ax, ay = 64, 128
  local ox, oy = lotOrigin(ax, ay, 48, 64)
  local t = G.newTriple(W, H)

  -- Urban granite street plinth
  solidBox(t, ox, oy, 3, 3, 45, 61, 0, 5, {
    chamfer = 2, sw = C.stone_sun, se = C.stone_mid, chamferFace = C.stone_light, top = C.stone_crown,
  })

  -- TOWER 1 (Back-North-East): LEATOP PLAZA (利通广场) with dramatic angled diagrid crown!
  solidBox(t, ox, oy, 22, 6, 41, 24, 5, 68, {
    chamfer = 1, sw = C.steel_light, se = C.steel_mid, top = C.stone_crown,
    chamferFace = C.paper_ivory,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 23, u1 = 40, v = 24, z0 = 6, z1 = 67,
    glassCol = C.crystal_mid, glassHi = C.crystal_hi,
    mullionCol = C.paper_ivory, spandrelCol = C.steel_light,
    mullionStep = 6, floorStep = 6, diagrid = true, diagPeriod = 8,
    diagEmit = C.neon_cyan, emitChance = 34,
    emitColors = { C.emit_core, C.crystal_hi, C.emit_gold },
    seed = 719,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 7, v1 = 23, u = 41, z0 = 6, z1 = 67,
    glassCol = C.crystal_deep, glassHi = C.glass_tint,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 6, floorStep = 6, diagrid = true, diagPeriod = 8,
    emitChance = 28, emitColors = { C.emit_gold, C.crystal_hi },
    seed = 733,
  })
  -- Crisp gap-free angled diagrid crown of Leatop Plaza (z=68..80)
  for z = 68, 80 do
    local frac = (z - 68) / 12.0
    local u0 = 22 + math.floor(frac * 14 + 0.5)
    local u1 = 41
    -- Fill interior roof slice cleanly so no gaps ever appear along the slope
    for u = u0, u1 do
      for v = 6, 24 do
        if u == u0 or u == u0 + 1 or z == 80 then
          local sx, sy = G.proj(ox, oy, u, v, z)
          local isBar = (v % 4 == 0 or u == u0 or z == 80)
          plot(t, sx, sy, isBar and C.paper_ivory or C.crystal_mid,
               G.packNormal(-0.42, 0.72, 0.55), isBar and C.neon_cyan or G.TRANSPARENT)
        end
      end
    end
    -- SW angled diagrid glass face
    for u = u0, u1 do
      local sx, sy = G.proj(ox, oy, u, 24, z)
      local isEdge = (u == u0 or u == u1 or z == 80)
      local isDiag = ((u + z) % 6 == 0 or (u - z) % 6 == 0)
      plot(t, sx, sy, (isEdge or isDiag) and C.paper_ivory or C.crystal_hi, G.NORM_WALL_SW,
           isEdge and C.neon_cyan or (isDiag and C.crystal_hi or G.TRANSPARENT))
    end
    -- SE angled diagrid face
    for v = 6, 24 do
      local sx, sy = G.proj(ox, oy, u1, v, z)
      local isEdge = (v == 6 or v == 24 or z == 80)
      local isDiag = ((v + z) % 6 == 0 or (v - z) % 6 == 0)
      plot(t, sx, sy, (isEdge or isDiag) and C.steel_light or C.crystal_deep, G.NORM_WALL_SE,
           isEdge and C.neon_cyan or G.TRANSPARENT)
    end
  end

  -- TOWER 2 (Mid-West): GT Land Warm Champagne-Gold Tower (u=6..23, v=21..37, z=5..60)
  solidBox(t, ox, oy, 6, 21, 23, 37, 5, 60, {
    chamfer = 2, sw = C.plaster_sun, se = C.plaster_mid, top = C.stone_crown,
    chamferFace = function(px, zr)
      if px == 0 or px == 4 then return C.paper_cream end
      if zr % 6 == 0 then return C.festive_gold, C.festive_gold end
      return C.stone_sun
    end,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 8, u1 = 21, v = 37, z0 = 6, z1 = 59,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.paper_cream, spandrelCol = C.canyon_dust,
    mullionStep = 3, floorStep = 4, emitChance = 40,
    emitColors = { C.festive_gold, C.emit_gold, C.emit_core },
    seed = 751,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 23, v1 = 35, u = 23, z0 = 6, z1 = 59,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 4, emitChance = 32,
    emitColors = { C.emit_gold, C.emit_orange },
    seed = 769,
  })
  roofParapet(t, ox, oy, 6, 21, 23, 37, 60, 2, {
    chamfer = 2, lit = C.paper_ivory, shade = C.stone_sun, top = C.paper_ivory,
    emitTop = C.festive_gold,
  })

  -- TOWER 3 (South-East Foreground): Riverfront Year-End Media Skyscraper (u=22..41, v=39..57, z=5..50)
  solidBox(t, ox, oy, 22, 39, 41, 57, 5, 50, {
    chamfer = 2, sw = C.steel_light, se = C.steel_mid, top = C.stone_crown,
    chamferFace = function(px, zr, u, v, z)
      if px == 0 or px == 4 then return C.paper_ivory end
      if z >= 32 and z <= 48 and z % 3 == 0 then
        return C.festive_gold, (z % 6 == 0) and C.festive_gold or C.neon_cyan
      end
      return C.crystal_mid
    end,
  })
  curtainWallClean(t, ox, oy, "sw", {
    u0 = 24, u1 = 39, v = 57, z0 = 6, z1 = 49,
    glassCol = C.crystal_mid, glassHi = C.crystal_hi,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 3, floorStep = 4, emitChance = 38,
    emitColors = { C.emit_gold, C.emit_core, C.festive_gold },
    seed = 787,
  })
  curtainWallClean(t, ox, oy, "se", {
    v0 = 41, v1 = 55, u = 41, z0 = 6, z1 = 49,
    glassCol = C.window_glass, glassHi = C.crystal_deep,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 4, emitChance = 30,
    emitColors = { C.emit_gold, C.festive_gold },
    seed = 797,
  })
  roofParapet(t, ox, oy, 22, 39, 41, 57, 50, 2, {
    chamfer = 2, lit = C.paper_ivory, shade = C.steel_light, top = C.paper_ivory,
    emitTop = C.emit_core,
  })

  local tx, ty = G.proj(ox, oy, 11, 52, 5)
  plazaTree(t, tx, ty, "kapok", 0.46, 95)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "cbd_east_cluster", ax, ay, {
    footprint = { 3, 4 },
    grid = { 30, 23 },
  })
end

-- ============================================================================
-- 11. GUANGZHOU SECOND CHILDREN'S PALACE (广州市第二少年宫) — 96x72, anchor (48, 64)
--     Crisp white geometric civic wings embracing a luminous curved glass drum!
-- ============================================================================
local function build_childrens_palace()
  local W, H = 96, 72
  local ax, ay = 48, 64
  local ox, oy = lotOrigin(ax, ay, 48, 32)
  local t = G.newTriple(W, H)

  -- 1. Pale limestone civic terrace plinth with welcoming steps
  solidBox(t, ox, oy, 3, 3, 45, 29, 0, 4, {
    chamfer = 2,
    sw = C.stone_sun, se = C.stone_mid, chamferFace = C.stone_light,
    top = function(a, b, u, v)
      return ((u + v) % 5 == 0) and C.stone_light or C.stone_crown
    end,
  })

  -- 2. Back-North-West Crisp Architectural White Wing (u=5..24, v=5..26, z=4..22)
  solidBox(t, ox, oy, 5, 5, 24, 26, 4, 22, {
    sw = function(a, b, u, v, z)
      if z >= 21 then return C.paper_ivory end
      if z <= 7 then return C.stone_mid end
      if (z >= 9 and z <= 12) or (z >= 15 and z <= 18) then
        if a % 4 == 0 then return C.paper_cream end
        return C.glass_tint, (a % 4 ~= 0) and C.emit_gold or G.TRANSPARENT
      end
      return C.paper_cream
    end,
    se = function(a, b, u, v, z)
      if z == 22 then return C.stone_crown end
      if (z >= 9 and z <= 12) or (z >= 15 and z <= 18) then
        if a % 4 == 0 then return C.stone_mid end
        return C.window_glass, (a % 3 == 1) and C.emit_core or G.TRANSPARENT
      end
      return C.stone_light
    end,
    top = function(a, b, u, v)
      if u >= 9 and u <= 20 and v >= 9 and v <= 22 and (u % 3 == 0) then
        return C.crystal_mid, C.emit_core
      end
      return C.paper_ivory
    end,
  })
  roofParapet(t, ox, oy, 5, 5, 24, 26, 22, 1, {
    lit = C.paper_ivory, shade = C.stone_mid, top = C.paper_ivory,
  })

  -- 3. Back-East Geometric White Wing (u=22..43, v=5..15, z=4..19)
  solidBox(t, ox, oy, 22, 5, 43, 15, 4, 19, {
    sw = function(a, b, u, v, z)
      if z == 19 then return C.paper_ivory end
      if z >= 10 and z <= 15 and a % 4 ~= 0 then return C.glass_tint, C.emit_gold end
      return C.paper_cream
    end,
    se = function(a, b, u, v, z)
      if z == 19 then return C.stone_crown end
      if z >= 10 and z <= 15 and a % 3 ~= 0 then return C.window_glass, C.emit_gold end
      return C.stone_light
    end,
    top = C.paper_ivory,
  })
  roofParapet(t, ox, oy, 22, 5, 43, 15, 19, 1, {
    lit = C.paper_ivory, shade = C.stone_mid, top = C.paper_ivory,
  })

  -- 4. HERO LUMINOUS CURVED GLASS DRUM ATRIUM nestled in the front-center embrace!
  local dcx, dcy = G.proj(ox, oy, 30, 21, 0)
  for z = 4, 20 do
    local isRing = (z == 4 or z == 10 or z == 16 or z == 20)
    G.ellipticalSlice(t, dcx, dcy, z, 11.5, 6.0, {
      shader = function(dx, dy, ang, r)
        if z == 20 then
          if r < 0.55 then
            return C.crystal_hi, C.emit_core, 0.0, 0.78, 0.62
          end
          return (dx < 2) and C.paper_ivory or C.stone_crown, G.TRANSPARENT, 0.0, 0.78, 0.62
        end
        if isRing then
          return (dx < 2) and C.paper_ivory or C.steel_light, G.TRANSPARENT
        end
        local mull = (math.abs(math.sin(ang * 10)) > 0.88)
        if mull then
          return (dx < 0) and C.paper_cream or C.steel_mid, G.TRANSPARENT
        end
        local col
        if dx < -3 then col = C.crystal_hi
        elseif dx < 4 then col = C.crystal_mid
        else col = C.glass_tint end
        local em = (z >= 11 and z <= 15) and C.emit_core or C.crystal_hi
        return col, em
      end,
    })
  end

  -- Cantilevered white civic entrance bridge wing framing the front-left corner
  solidBox(t, ox, oy, 8, 22, 22, 27, 13, 18, {
    sw = C.paper_ivory, se = C.stone_light, top = C.paper_ivory,
  })

  local tx, ty = G.proj(ox, oy, 42, 26, 4)
  plazaTree(t, tx, ty, "kapok", 0.38, 117)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "childrens_palace", ax, ay, {
    footprint = { 3, 2 },
    grid = { 17, 27 },
  })
end

-- ============================================================================
-- 12. GUANGZHOU LIBRARY (广州图书馆) — 96x80, anchor (48, 72)
--     Iconic staggered, tilted/cantilevered stone & glass "stacked open books"!
-- ============================================================================
local function build_gz_library()
  local W, H = 96, 80
  local ax, ay = 48, 72
  local ox, oy = lotOrigin(ax, ay, 48, 32)
  local t = G.newTriple(W, H)

  -- 1. Broad stepped granite cultural plaza terrace
  solidBox(t, ox, oy, 3, 3, 45, 29, 0, 4, {
    chamfer = 2,
    sw = function(a, b) return (b == 1) and C.stone_mid or C.stone_sun end,
    se = C.stone_mid,
    chamferFace = C.stone_light,
    top = function(a, b, u, v)
      if u % 6 == 0 or v % 4 == 0 then return C.stone_light end
      return C.stone_crown
    end,
  })

  -- Helper: draw one leaning/staggered granite "book stack" volume with warm reading-hall slits!
  local function drawBookStack(uC, vC, z0, z1, huBase, hvBase, leanU, leanV, stepBias, seed)
    solidTaperedBox(t, ox, oy, uC, vC, z0, z1, {
      profile = function(frac, z)
        local slab = math.floor((z - z0) / 5)
        local su = leanU * frac * 5.0 + ((slab % 2 == 0) and stepBias or 0)
        local sv = leanV * frac * 3.5
        local flare = frac * 1.4
        return huBase + flare, hvBase + flare * 0.6, su, sv, 0
      end,
      sw = function(a, zr, u, v, z)
        local inSlab = zr % 5
        if inSlab == 2 or inSlab == 3 then
          if a % 4 == 0 then return C.stone_sun, G.TRANSPARENT end
          local h = G.hash(math.floor(a / 4), math.floor(zr / 5), seed) % 10
          local em = (h < 8) and ((h % 2 == 0) and C.emit_gold or C.emit_core) or G.TRANSPARENT
          return C.window_glass, em
        end
        if inSlab == 4 then return C.paper_ivory, G.TRANSPARENT end
        return C.stone_sun, G.TRANSPARENT
      end,
      se = function(a, zr, u, v, z)
        local inSlab = zr % 5
        if inSlab == 2 or inSlab == 3 then
          if a % 4 == 0 then return C.stone_mid, G.TRANSPARENT end
          local h = G.hash(math.floor(a / 4), math.floor(zr / 5), seed + 23) % 10
          local em = (h < 7) and C.emit_gold or G.TRANSPARENT
          return C.steel_dark, em
        end
        if inSlab == 4 then return C.stone_crown, G.TRANSPARENT end
        return C.stone_mid, G.TRANSPARENT
      end,
      top = function(a, b, u, v)
        -- Clean architectural roof slats & subtle skylight band (no noisy dither!)
        if a <= 1 or b <= 1 then return C.paper_ivory, G.TRANSPARENT end
        if (b % 5 == 0) then return C.stone_light, G.TRANSPARENT end
        return C.paper_cream, G.TRANSPARENT
      end,
    })
  end

  -- 2. Back-West Leaning "Book" Stack
  drawBookStack(14, 14, 4, 26, 8.0, 9.5, -0.95, -0.35, -1, 901)

  -- 3. Central Luminous Glass Atrium Spine connecting the two book wings!
  solidBox(t, ox, oy, 20, 7, 29, 25, 4, 23, {
    sw = function(a, b, u, v, z)
      if z == 23 then return C.paper_ivory end
      if a % 3 == 0 or z % 5 == 0 then return C.steel_light end
      return C.crystal_mid, (z >= 6 and z <= 21) and C.emit_core or G.TRANSPARENT
    end,
    se = function(a, b, u, v, z)
      if z == 23 then return C.stone_light end
      if a % 3 == 0 or z % 5 == 0 then return C.steel_mid end
      return C.glass_tint, (z >= 6 and z <= 21) and C.emit_gold or G.TRANSPARENT
    end,
    top = function(a, b, u, v)
      if u % 3 == 0 then return C.steel_light end
      return C.crystal_hi, C.emit_gold
    end,
  })

  -- 4. Front-East Cantilevered "Book" Stack (leaning dramatically outward SE/SW!)
  drawBookStack(34, 17, 4, 25, 8.5, 9.5, 0.95, 0.35, 1, 937)

  -- Cantilevered upper stone reading-deck overhang
  solidBox(t, ox, oy, 28, 22, 41, 28, 12, 16, {
    sw = function(a, b, u, v, z)
      if z == 14 then return C.window_glass, C.emit_core end
      return C.paper_cream
    end,
    se = C.stone_mid,
    top = C.paper_ivory,
  })

  local tx, ty = G.proj(ox, oy, 6, 26, 4)
  plazaTree(t, tx, ty, "banyan", 0.38, 131)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "gz_library", ax, ay, {
    footprint = { 3, 2 },
    grid = { 26, 27 },
  })
end

-- ============================================================================
-- Build All 12 Northern & Central Landmarks
-- ============================================================================
build_east_station_waterfall()
build_citic_plaza()
build_tianhe_sports_center()
build_parc_central()
build_teemall()
build_grandview_mall()
build_gz_ifc_west()
build_ctf_east_tower()
build_cbd_west_cluster()
build_cbd_east_cluster()
build_childrens_palace()
build_gz_library()

print("[build_gz_north] All 12 northern & central landmarks built successfully.")
