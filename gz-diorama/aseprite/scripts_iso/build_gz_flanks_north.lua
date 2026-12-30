-- build_gz_flanks_north.lua — 15 Authentic Guangzhou Flank Landmarks (F01-F15)
-- Tianhe North, Tianhe Road Commercial Core & West Zhujiang New Town CBD
--
-- Exact 1:1 IDs, canvas sizes, anchors & K3.2 real-photo craft matching
-- gz-diorama/data/flank_landmarks_spec.json and docs/gz-k32-flank-landmarks.md:
--   F01 sinopec_tower       (56x88,  anchor 28,72,  h=56)
--   F02 metro_mayors_plaza  (72x96,  anchor 36,76,  h=60+35)
--   F03 fortune_plaza       (72x72,  anchor 36,52,  h=36+26)
--   F04 victory_plaza       (64x96,  anchor 32,78,  h=62+44)
--   F05 taikoo_hui          (104x96, anchor 52,76,  h=60+48+36)
--   F06 onelink_walk        (64x96,  anchor 32,78,  h=62)
--   F07 the_pinnacle        (56x136, anchor 28,118, h=102)
--   F08 pearl_river_tower   (64x120, anchor 32,104, h=88)  [replaces cbd_west_cluster]
--   F09 yuexiu_financial    (56x120, anchor 28,102, h=86)
--   F10 rf_center           (56x104, anchor 28,82,  h=66)
--   F11 kingold_century     (56x96,  anchor 28,78,  h=62+24)
--   F12 poly_center         (64x80,  anchor 32,64,  h=48)
--   F13 banghua_global      (56x88,  anchor 28,66,  h=50)
--   F14 agile_center        (56x88,  anchor 28,68,  h=52)
--   F15 rf_yinglong         (56x88,  anchor 28,66,  h=50)

local here = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
local G = dofile(app.fs.joinPath(here, "gz_lib.lua"))
local _, C = G.init()

-- ============================================================================
-- Local Precision Helpers (gap-free chamfers, occlusion-safe triple plotting,
-- crisp 3-value plane separation + leading sunlit SW roof bevel)
-- ============================================================================

local function plot(t, sx, sy, col, normCol, emitCol)
  if col == nil then return end
  G.px(t.day, sx, sy, col)
  if normCol ~= nil then G.px(t.norm, sx, sy, normCol) end
  G.px(t.emit, sx, sy, emitCol or G.TRANSPARENT)
end

local function evalMat(mat, a, b, u, v, z, sx, sy, defaultNorm)
  if type(mat) == "function" then
    local col, em, norm = mat(a, b, u, v, z, sx, sy)
    return col, em, norm or defaultNorm
  end
  return mat, nil, defaultNorm
end

-- Gap-free, occlusion-safe isometric 3D box (centered or arbitrary u0..u1, v0..v1)
local function solidBox(t, ox, oy, u0, v0, u1, v1, z0, z1, opts)
  opts = opts or {}
  local sw  = opts.sw  or C.plaster_sun
  local se  = opts.se  or C.plaster_mid
  local top = opts.top or C.stone_crown
  local ch  = opts.chamfer or 0
  if u1 < u0 or v1 < v0 or z1 < z0 then return end
  ch = math.min(ch, math.floor((u1 - u0) / 3), math.floor((v1 - v0) / 3))

  -- SW wall (v = v1)
  for u = u0 + ch, u1 - ch do
    local sx, sy0 = G.proj(ox, oy, u, v1, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, em, norm = evalMat(sw, u - u0, z - z0, u, v1, z, sx, sy, G.NORM_WALL_SW)
      if col then plot(t, sx, sy, col, norm, em) end
    end
  end

  -- SE wall (u = u1)
  for v = v0 + ch, v1 - ch do
    local sx, sy0 = G.proj(ox, oy, u1, v, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, em, norm = evalMat(se, v - v0, z - z0, u1, v, z, sx, sy, G.NORM_WALL_SE)
      if col then plot(t, sx, sy, col, norm, em) end
    end
  end

  -- Continuous pixel-by-pixel front 45-degree chamfer (zero vertical gaps!)
  if ch > 0 then
    local chMat  = opts.chamferFace or opts.sw or C.stone_light
    local chNorm = G.packNormal(0.0, 0.08, 0.99)
    local sxL, syCh = G.proj(ox, oy, u1 - ch, v1, 0)
    local sxR, _    = G.proj(ox, oy, u1, v1 - ch, 0)
    for px = sxL, sxR do
      for z = z0, z1 do
        local sy = syCh - z
        local col, em, norm = evalMat(chMat, px - sxL, z - z0, u1, v1, z, px, sy, chNorm)
        if col then plot(t, px, sy, col, norm, em) end
      end
    end
  end

  -- Top deck (z = z1) with optional sunlit SW bevel & cool SE bevel
  for u = u0, u1 do
    for v = v0, v1 do
      local inCh = ch > 0 and (
        ((u - u0) + (v - v0) < ch) or ((u1 - u) + (v - v0) < ch) or
        ((u - u0) + (v1 - v) < ch) or ((u1 - u) + (v1 - v) < ch)
      )
      if not inCh then
        local sx, sy = G.proj(ox, oy, u, v, z1)
        if opts.bevelSW and v == v1 then
          plot(t, sx, sy, opts.bevelSW, G.NORM_TOP, opts.emitBevel or G.TRANSPARENT)
        elseif opts.bevelSE and u == u1 then
          plot(t, sx, sy, opts.bevelSE, G.NORM_TOP, opts.emitBevel or G.TRANSPARENT)
        else
          local col, em, norm = evalMat(top, u - u0, v - v0, u, v, z1, sx, sy, G.NORM_TOP)
          if col then plot(t, sx, sy, col, norm, em) end
        end
      end
    end
  end

  -- Crisp sunlit corner ridge on unchamfered front spine
  if opts.cornerCol and ch == 0 then
    local sx, sy0 = G.proj(ox, oy, u1, v1, 0)
    for z = z0, z1 do
      plot(t, sx, sy0 - z, opts.cornerCol, G.NORM_CAMERA, G.TRANSPARENT)
    end
  end
end

-- Crisp parapet rim around [u0..u1, v0..v1] at zRoof..zRoof+h
local function roofParapet(t, ox, oy, u0, v0, u1, v1, zRoof, h, opts)
  opts = opts or {}
  local lit   = opts.lit   or C.paper_cream
  local shade = opts.shade or C.stone_mid
  local topSW = opts.topSW or opts.top or C.paper_ivory
  local topSE = opts.topSE or opts.top or C.stone_crown
  local ch    = opts.chamfer or 0
  ch = math.min(ch, math.floor((u1 - u0) / 3), math.floor((v1 - v0) / 3))

  for u = u0 + ch, u1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u, v0, z)
      plot(t, sx, sy, (z == zRoof + h) and topSE or shade,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SW, G.TRANSPARENT)
    end
  end
  for v = v0 + ch, v1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u0, v, z)
      plot(t, sx, sy, (z == zRoof + h) and topSW or lit,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SE, G.TRANSPARENT)
    end
  end
  if ch > 0 then
    local sxL, syN0 = G.proj(ox, oy, u0, v0 + ch, 0)
    local sxR, _    = G.proj(ox, oy, u0 + ch, v0, 0)
    for z = zRoof, zRoof + h do
      local syN = syN0 - z
      for px = sxL, sxR do
        plot(t, px, syN, (z == zRoof + h) and topSW or shade,
             (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SW, G.TRANSPARENT)
      end
    end
  end
  for u = u0 + ch, u1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u, v1, z)
      local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
      plot(t, sx, sy, (z == zRoof + h) and topSW or lit,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SW, em)
    end
  end
  for v = v0 + ch, v1 - ch do
    for z = zRoof, zRoof + h do
      local sx, sy = G.proj(ox, oy, u1, v, z)
      local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
      plot(t, sx, sy, (z == zRoof + h) and topSE or shade,
           (z == zRoof + h) and G.NORM_TOP or G.NORM_WALL_SE, em)
    end
  end
  if ch > 0 then
    local sxL, syCh = G.proj(ox, oy, u1 - ch, v1, 0)
    local sxR, _    = G.proj(ox, oy, u1, v1 - ch, 0)
    for px = sxL, sxR do
      for z = zRoof, zRoof + h do
        local em = (z == zRoof + h and opts.emitTop) and opts.emitTop or G.TRANSPARENT
        plot(t, px, syCh - z, (z == zRoof + h) and topSW or lit, G.NORM_CAMERA, em)
      end
    end
  end
end

-- Occlusion-safe curtain wall painter with clean clustered horizontal lit bands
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
  local emitChance  = opts.emitChance  or 30
  local emitColors  = opts.emitColors  or { C.emit_gold, C.emit_core }
  local seed        = opts.seed        or 101
  local refugeStep  = opts.refugeStep  or 0
  local refugeCol   = opts.refugeCol   or C.coal_mid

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
      local isRefuge   = (refugeStep > 0) and (zRel > 3) and (zRel % refugeStep <= 1)
      local isMullion  = (pRel % mStep == 0) or (p == p0) or (p == p1)
      local isSpandrel = (zRel % fStep == 0)

      local col, emitCol, dnx, dny, dnz
      emitCol = G.TRANSPARENT
      if isRefuge then
        col = isMullion and spandrelCol or refugeCol
        dnx, dny, dnz = 0.0, -0.06, 0.02
      elseif isMullion then
        col = mullionCol
        dnx, dny, dnz = isSW and -0.08 or 0.08, 0.06, 0.14
      elseif isSpandrel then
        col = spandrelCol
        dnx, dny, dnz = 0.0, -0.10, 0.04
      else
        local band = math.floor(zRel / fStep)
        local bay  = math.floor(pRel / mStep)
        local floorLit = (G.hash(band * 23, isSW and 3 or 11, seed + 17) % 100) < (emitChance + 24)
        local h = G.hash(bay * 13 + (isSW and 1 or 7), band * 19, seed) % 100
        local skyRefl = ((pRel + zRel * 2) % 17 < 3)
        col = skyRefl and glassHi or glassCol
        dnx, dny, dnz = 0.0, 0.04, 0.0
        if floorLit and h < emitChance then
          emitCol = emitColors[(h % #emitColors) + 1]
        end
      end
      plot(t, sx, sy, col, G.packNormal(baseVec[1] + dnx, baseVec[2] + dny, baseVec[3] + dnz), emitCol)
    end
  end
end

-- ============================================================================
-- F01. SINOPEC TOWER (中石化大厦) — 56x88, anchor (28, 72), h=56
--      Crescent concave-curved twin blue-glass wings + pale-stone arched crown
--      caps + dark central vertical slot with top lattice box & red roundel!
-- ============================================================================
local function build_sinopec_tower()
  local W, H = 56, 88
  local ax, ay = 28, 72
  local t = G.newTriple(W, H)

  -- 1. 5F curved stone & glass commercial podium (z=0..10)
  solidBox(t, ax, ay, -12, -8, 12, 8, 0, 10, {
    chamfer = 3,
    sw = function(a, zr, u, v, z)
      if z == 10 then return C.paper_cream end
      if z >= 2 and z <= 8 and u > -9 and u < 9 and (a % 3 ~= 0) then
        return C.glass_tint, (z >= 3 and z <= 7) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = function(a, zr, u, v, z)
      if z == 10 then return C.stone_light end
      if z >= 2 and z <= 8 and (a % 3 ~= 0) then
        return C.window_glass, (z == 5) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_mid
    end,
    chamferFace = function(px, zr, u, v, z)
      if z == 10 then return C.paper_ivory end
      if z >= 2 and z <= 8 then return C.crystal_mid, C.emit_core end
      return C.stone_light
    end,
    top = C.stone_crown,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- 2. Main Crescent-Winged Tower (z=10..56):
  --    Drawn slice-by-slice in screen-aligned crescent form (wider outer curved wings curving
  --    higher at the left & right tips, dipping cleanly into a concave central vertical slot!)
  local cx, cy = ax, ay
  for z = 10, 56 do
    local frac = (z - 10) / 46.0
    -- Concave crescent roofline: outer wings rise to z=56, center dips down to z=51!
    for dx = -14, 14 do
      local adx = math.abs(dx)
      local wingCurve = (adx / 14.0) ^ 1.8
      local maxZ = 51 + math.floor(wingCurve * 5.5 + 0.5)
      if z <= maxZ then
        -- Crescent plan depth: outer wings bend slightly forward (+dy), center recesses back (-dy)
        local depthY = math.floor((wingCurve * 3.0) - 2.0 + 0.5)
        local sy = cy + depthY - z
        local sx = cx + dx
        local isSW = (dx <= 0)
        local isCrownCap = (z >= maxZ - 3)
        local isSlot = (adx <= 2)
        local isPier = (adx == 3 or adx == 8 or adx == 13 or adx == 14)
        local isRefuge = (z == 24 or z == 38)

        local col, em, norm
        em = G.TRANSPARENT
        norm = isSW and G.NORM_WALL_SW or G.NORM_WALL_SE

        if isSlot then
          -- Central dark vertical slot + top silver lattice window box (z=43..48) + red Sinopec roundel (z=50)
          if z == 50 and dx == 0 then
            col = C.mayor_crimson
            em  = C.festive_crimson
            norm = G.NORM_CAMERA
          elseif z >= 49 and adx <= 1 then
            col = C.paper_cream
            norm = G.NORM_CAMERA
          elseif z >= 42 and z <= 48 then
            local grid = (adx == 2 or z == 42 or z == 45 or z == 48 or ((dx + z) % 2 == 0))
            col = grid and C.steel_light or C.steel_dark
            em  = (not grid) and C.emit_core or G.TRANSPARENT
            norm = G.NORM_CAMERA
          else
            col = (adx == 2) and C.steel_dark or C.coal_mid
            norm = G.NORM_CAMERA
          end
        elseif isCrownCap then
          -- Arched pale-stone crescent crown caps curving up on both wings
          if z == maxZ then
            col = isSW and C.paper_ivory or C.stone_crown
            em  = C.festive_gold
            norm = G.NORM_TOP
          elseif z == maxZ - 1 then
            col = isSW and C.stone_sun or C.stone_light
          else
            col = isSW and C.stone_light or C.stone_mid
          end
        elseif isPier then
          col = isSW and C.stone_light or C.stone_shade
          if adx == 14 and z % 3 == 0 then em = C.emit_gold end
        elseif isRefuge then
          col = C.steel_dark
        else
          local isSp = ((z - 10) % 4 == 0)
          if isSp then
            col = isSW and C.steel_mid or C.steel_dark
          else
            local flr = math.floor((z - 10) / 4)
            local bay = math.floor((dx + 16) / 3)
            local h = G.hash(bay * 17, flr * 23, 101) % 100
            col = isSW and C.glass_tint or C.window_glass
            if h < 28 then em = (h < 10) and C.emit_core or C.emit_gold end
          end
        end
        plot(t, sx, sy, col, norm, em)
      end
    end
  end

  -- Thin roof back-deck cap behind the concave crescent crown so top reads 3D
  for dx = -13, 13 do
    local adx = math.abs(dx)
    local maxZ = 51 + math.floor(((adx / 14.0) ^ 1.8) * 5.5 + 0.5)
    local depthY = math.floor(((adx / 14.0) ^ 1.8) * 3.0 - 2.0 + 0.5)
    for back = 1, 3 do
      local sy = cy + depthY - maxZ - back
      if not G.isOpaque(G.getPx(t.day, cx + dx, sy)) then
        plot(t, cx + dx, sy, (back == 1) and C.stone_crown or C.stone_mid, G.NORM_TOP, G.TRANSPARENT)
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "sinopec_tower", ax, ay, { footprint = { 2, 2 }, grid = { 22, 5 } })
end

-- ============================================================================
-- F02. METRO PLAZA & CHINA MAYORS TOWER (大都会广场·中国市长大厦) — 72x96, anchor (36, 76)
--      Composite: Silver-mullion blue-stripe Metro Plaza (left, h=60) + Golden
--      granite China Mayors Tower (right, h=35) + classical pediment colonnade!
-- ============================================================================
local function build_metro_mayors_plaza()
  local W, H = 72, 96
  local ax, ay = 36, 76
  local t = G.newTriple(W, H)

  -- 1. Left Main Tower: Metro Plaza (rel -9, 0, h=60) — silver vertical mullions + blue glass stripes
  local mox, moy = ax - 9, ay
  solidBox(t, mox, moy, -6, -6, 6, 6, 8, 57, {
    chamfer = 1,
    sw = C.steel_light, se = C.steel_mid, top = C.stone_crown,
    chamferFace = C.paper_ivory, bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, mox, moy, "sw", {
    u0 = -5, u1 = 5, v = 6, z0 = 9, z1 = 56,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.paper_ivory, spandrelCol = C.steel_light,
    mullionStep = 2, floorStep = 5, emitChance = 28,
    emitColors = { C.emit_core, C.emit_gold }, seed = 201,
  })
  curtainWallClean(t, mox, moy, "se", {
    v0 = -5, v1 = 5, u = 6, z0 = 9, z1 = 56,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 2, floorStep = 5, emitChance = 22,
    emitColors = { C.emit_gold }, seed = 213,
  })
  -- Clean recessed crown cap (z=57..60)
  solidBox(t, mox, moy, -4, -4, 4, 4, 57, 60, {
    sw = C.paper_cream, se = C.steel_light, top = C.paper_ivory,
    bevelSW = C.paper_ivory, bevelSE = C.steel_mid, emitBevel = C.emit_core,
  })
  -- Subtle aviation beacon on Metro Plaza peak
  plot(t, mox, moy - 61, C.festive_crimson, G.NORM_CAMERA, C.festive_crimson)

  -- 2. Right Companion Tower: China Mayors Tower (rel +9, 0, h=35) — golden granite + crisp architectural accent bays
  local cox, coy = ax + 9, ay
  solidBox(t, cox, coy, -6, -5, 6, 5, 8, 33, {
    sw = function(a, zr, u, v, z)
      if zr >= 20 and zr <= 21 and ((a >= 3 and a <= 4) or (a >= 8 and a <= 9)) then
        return C.coal_mid, G.TRANSPARENT
      end
      if zr % 4 == 0 or a % 3 == 0 then return C.ochre_light end
      local h = G.hash(a, math.floor(zr / 4), 229) % 10
      return C.ochre_mid, (h < 4) and C.emit_gold or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      if zr % 4 == 0 or a % 3 == 0 then return C.ochre_mid end
      local h = G.hash(a, math.floor(zr / 4), 241) % 10
      return C.timber_warm, (h < 3) and C.emit_orange or G.TRANSPARENT
    end,
    top = C.stone_crown, cornerCol = C.paper_cream,
    bevelSW = C.paper_ivory, bevelSE = C.ochre_mid,
  })
  solidBox(t, cox, coy, -4, -3, 4, 3, 33, 36, {
    sw = C.ochre_light, se = C.ochre_mid, top = C.paper_ivory,
    bevelSW = C.paper_ivory, bevelSE = C.ochre_mid, emitBevel = C.festive_gold,
  })

  -- 3. Shared 3F Classical Colonnade Podium + Triangular Pediment Portico in front!
  solidBox(t, ax, ay + 4, -15, -5, 15, 5, 0, 9, {
    chamfer = 1,
    sw = function(a, zr, u, v, z)
      if z >= 8 then return C.stone_crown end
      if z >= 1 and z <= 6 and (a % 3 ~= 0) and a >= 2 and a <= 28 then
        return C.ink_sepia, (z >= 2 and z <= 5) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = function(a, zr, u, v, z)
      if z >= 8 then return C.stone_light end
      return (a % 3 == 0) and C.stone_mid or C.stone_shade
    end,
    top = C.stone_crown, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- Classical triangular stone pediment perched right-of-center above the portico!
  local pedX, pedY = ax + 3, ay + 1
  for step = 0, 4 do
    local halfW = 5 - step
    for dx = -halfW, halfW do
      local isRim = (math.abs(dx) == halfW or step == 0)
      plot(t, pedX + dx, pedY - step, isRim and C.paper_ivory or C.stone_crown,
           G.NORM_WALL_SW, isRim and C.emit_gold or G.TRANSPARENT)
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "metro_mayors_plaza", ax, ay, { footprint = { 2, 2 }, grid = { 22, 5 } })
end

-- ============================================================================
-- F03. FORTUNE PLAZA TWIN TOWERS (财富广场双塔) — 72x72, anchor (36, 52), h=36+26
--      Stepped West (26px) & East (36px) blue-glass towers over 6F stone podium
--      + lush 7F emerald sky-garden terrace belt!
-- ============================================================================
local function build_fortune_plaza()
  local W, H = 72, 72
  local ax, ay = 36, 52
  local t = G.newTriple(W, H)

  -- 1. 6F warm limestone retail podium + lush 7F emerald sky-garden terrace!
  solidBox(t, ax, ay, -15, -9, 15, 9, 0, 11, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      if z == 11 then return C.paper_cream, C.emit_gold end
      if z >= 2 and z <= 9 and (a % 3 ~= 0) then
        return C.window_glass, (z >= 3 and z <= 7) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = function(a, zr, u, v, z)
      if z == 11 then return C.stone_light, C.emit_gold end
      if z >= 2 and z <= 9 and (a % 3 ~= 0) then return C.steel_dark, (z == 5) and C.emit_gold or G.TRANSPARENT end
      return C.stone_mid
    end,
    chamferFace = C.stone_sun,
    top = function(a, b, u, v)
      -- Lush 7F sky-garden green lawn framing the twin towers!
      if math.abs(u) <= 13 and math.abs(v) <= 7 then
        return ((u + v) % 3 == 0) and C.grass_sun or C.grass_mid
      end
      return C.stone_crown
    end,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- 2. West Tower (rel -7, 0, h=26) drawn first (back-left)
  local wox, woy = ax - 7, ay
  solidBox(t, wox, woy, -5, -5, 5, 5, 11, 26, {
    sw = C.glass_tint, se = C.window_glass, top = C.stone_crown,
    cornerCol = C.steel_light, bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, wox, woy, "sw", {
    u0 = -4, u1 = 4, v = 5, z0 = 12, z1 = 25,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 3, floorStep = 4, emitChance = 24,
    emitColors = { C.emit_gold, C.emit_core }, seed = 301,
  })
  curtainWallClean(t, wox, woy, "se", {
    v0 = -4, v1 = 4, u = 5, z0 = 12, z1 = 25,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 4, emitChance = 18,
    emitColors = { C.emit_gold }, seed = 311,
  })
  roofParapet(t, wox, woy, -5, -5, 5, 5, 26, 1, { lit = C.steel_light, shade = C.steel_mid, topSW = C.paper_ivory, topSE = C.steel_light })

  -- 3. Taller East Tower (rel +7, 0, h=36) drawn second (front-right)
  local eox, eoy = ax + 7, ay
  solidBox(t, eox, eoy, -6, -5, 6, 5, 11, 36, {
    sw = C.glass_tint, se = C.window_glass, top = C.stone_crown,
    cornerCol = C.paper_ivory, bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, eox, eoy, "sw", {
    u0 = -5, u1 = 5, v = 5, z0 = 12, z1 = 35,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 3, floorStep = 4, emitChance = 34,
    emitColors = { C.emit_gold, C.emit_core }, seed = 323,
  })
  curtainWallClean(t, eox, eoy, "se", {
    v0 = -4, v1 = 4, u = 6, z0 = 12, z1 = 35,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 4, emitChance = 26,
    emitColors = { C.emit_gold }, seed = 337,
  })
  solidBox(t, eox, eoy, -3, -2, 3, 2, 36, 38, {
    sw = C.steel_light, se = C.steel_mid, top = C.paper_ivory,
  })
  plot(t, eox, eoy - 39, C.festive_crimson, G.NORM_CAMERA, C.festive_crimson)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "fortune_plaza", ax, ay, { footprint = { 2, 2 }, grid = { 22, 10 } })
end

-- ============================================================================
-- F04. VICTORY PLAZA (维多利广场 VT101) — 64x96, anchor (32, 78), h=62+44
--      Pale-grey grid-window twin towers (Tower A stepped 3-tier roof mech box
--      + shorter Tower B) over 6F lively retail podium with red marquee band!
-- ============================================================================
local function build_victory_plaza()
  local W, H = 64, 96
  local ax, ay = 32, 78
  local t = G.newTriple(W, H)

  -- 1. 6F retail podium with lively red commercial marquee strip (VT101)
  solidBox(t, ax, ay, -13, -10, 13, 10, 0, 10, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      if z == 10 then return C.paper_cream end
      if z == 8 or z == 9 then
        return (a % 5 == 0) and C.festive_gold or C.awning_red,
               (a % 3 ~= 0) and C.festive_crimson or G.TRANSPARENT
      end
      if z >= 2 and z <= 6 and (a % 3 ~= 0) then
        return C.window_glass, (z >= 3 and z <= 5) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_light
    end,
    se = function(a, zr, u, v, z)
      if z == 10 then return C.stone_mid end
      if z == 8 or z == 9 then return C.terra_shade, (a % 3 == 0) and C.festive_crimson or G.TRANSPARENT end
      if z >= 2 and z <= 6 and (a % 3 ~= 0) then return C.steel_dark, C.emit_gold end
      return C.stone_shade
    end,
    chamferFace = function(px, zr, u, v, z)
      if z == 8 or z == 9 then return C.festive_crimson, C.festive_crimson end
      return C.stone_light
    end,
    top = C.stone_crown, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- 2. Back-left Tower B (rel -6, -3, h=44)
  local box_, boy_ = ax - 6, ay - 3
  solidBox(t, box_, boy_, -6, -5, 6, 5, 10, 41, {
    sw = C.stone_light, se = C.stone_shade, top = C.stone_crown,
    cornerCol = C.paper_ivory, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })
  curtainWallClean(t, box_, boy_, "sw", {
    u0 = -5, u1 = 5, v = 5, z0 = 11, z1 = 40,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_light, spandrelCol = C.stone_sun,
    mullionStep = 3, floorStep = 3, emitChance = 28,
    emitColors = { C.emit_gold, C.emit_core }, seed = 401,
  })
  curtainWallClean(t, box_, boy_, "se", {
    v0 = -4, v1 = 4, u = 6, z0 = 11, z1 = 40,
    glassCol = C.steel_dark, glassHi = C.window_glass,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 3, emitChance = 22,
    emitColors = { C.emit_gold }, seed = 409,
  })
  solidBox(t, box_, boy_, -4, -3, 4, 3, 41, 44, {
    sw = C.stone_sun, se = C.stone_mid, top = C.paper_ivory,
  })

  -- 3. Front-right Hero Tower A (rel +6, +3, h=62) with unmistakable 3-tier stepped box crown!
  local aox, aoy = ax + 6, ay + 3
  solidBox(t, aox, aoy, -7, -6, 7, 6, 10, 54, {
    sw = C.stone_light, se = C.stone_shade, top = C.stone_crown,
    cornerCol = C.paper_ivory, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })
  curtainWallClean(t, aox, aoy, "sw", {
    u0 = -6, u1 = 6, v = 6, z0 = 11, z1 = 53,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_sun, spandrelCol = C.stone_light,
    mullionStep = 3, floorStep = 3, emitChance = 32,
    emitColors = { C.emit_gold, C.emit_core }, seed = 421,
  })
  curtainWallClean(t, aox, aoy, "se", {
    v0 = -5, v1 = 5, u = 7, z0 = 11, z1 = 53,
    glassCol = C.steel_dark, glassHi = C.window_glass,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 3, emitChance = 24,
    emitColors = { C.emit_gold }, seed = 433,
  })
  -- 3-tier stepped mechanical box crown (z=54..62)
  solidBox(t, aox, aoy, -5, -4, 5, 4, 54, 57, {
    sw = C.stone_sun, se = C.stone_mid, top = C.paper_cream,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid, emitBevel = C.festive_gold,
  })
  solidBox(t, aox, aoy, -3, -3, 3, 3, 57, 60, {
    sw = C.paper_cream, se = C.stone_light, top = C.paper_ivory,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })
  solidBox(t, aox, aoy, -2, -1, 2, 1, 60, 62, {
    sw = C.paper_ivory, se = C.stone_sun, top = C.paper_ivory,
  })
  plot(t, aox, aoy - 63, C.festive_crimson, G.NORM_CAMERA, C.festive_crimson)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "victory_plaza", ax, ay, { footprint = { 2, 2 }, grid = { 19, 12 } })
end

-- ============================================================================
-- F05. TAIKOO HUI & MANDARIN ORIENTAL (太古汇) — 104x96, anchor (52, 76), h=60+48+36
--      Real-photo verified (taikoo_hui_towers.jpg): 3 cool-blue angled-crown
--      towers rising over Arquitectonica's folded-origami stone podium + 2-tier
--      stepped emerald rooftop garden terraces!
-- ============================================================================
local function build_taikoo_hui()
  local W, H = 104, 96
  local ax, ay = 52, 76
  local t = G.newTriple(W, H)

  -- Helper for Taikoo Hui's cool steel-blue angled-crown office towers (taikoo_hui_towers.jpg)
  local function drawTaikooTower(tx, ty, hu, hv, zBot, zTop, slopeDir, seed, hasHsbcMark)
    local zFlat = zTop - 5
    solidBox(t, tx, ty, -hu, -hv, hu, hv, zBot, zFlat, {
      chamfer = 1,
      sw = C.crystal_deep, se = C.tunic_navy, top = C.steel_light,
      chamferFace = C.glass_tint,
    })
    curtainWallClean(t, tx, ty, "sw", {
      u0 = -hu + 1, u1 = hu - 1, v = hv, z0 = zBot + 1, z1 = zFlat - 1,
      glassCol = C.crystal_deep, glassHi = C.glass_tint,
      mullionCol = C.steel_light, spandrelCol = C.steel_dark,
      mullionStep = 3, floorStep = 4, refugeStep = 22, refugeCol = C.coal_mid,
      emitChance = 24, emitColors = { C.emit_gold, C.emit_core }, seed = seed,
    })
    curtainWallClean(t, tx, ty, "se", {
      v0 = -hv + 1, v1 = hv - 1, u = hu, z0 = zBot + 1, z1 = zFlat - 1,
      glassCol = C.tunic_navy, glassHi = C.window_glass,
      mullionCol = C.steel_mid, spandrelCol = C.coal_mid,
      mullionStep = 3, floorStep = 4, refugeStep = 22, refugeCol = C.coal_deep,
      emitChance = 18, emitColors = { C.emit_gold }, seed = seed + 31,
    })
    -- Angled folded-chamfer glass crown (zFlat..zTop) matching taikoo_hui_towers.jpg!
    -- Fill full slice [u0..u1, -hv..hv] on every z step so sloped roof has zero horizontal cracks!
    for z = zFlat, zTop do
      local f = (z - zFlat) / 5.0
      local u0 = -hu + ((slopeDir > 0) and math.floor(f * 3 + 0.5) or 0)
      local u1 =  hu - ((slopeDir < 0) and math.floor(f * 3 + 0.5) or 0)
      for u = u0, u1 do
        for v = -hv, hv do
          local sx, sy = G.proj(tx, ty, u, v, z)
          local isSlopeRim = (slopeDir > 0 and u == u0) or (slopeDir < 0 and u == u1)
          local topCol = (z == zTop and v == hv) and C.paper_ivory or (isSlopeRim and C.steel_light or C.steel_mid)
          plot(t, sx, sy, topCol, G.NORM_TOP, G.TRANSPARENT)
        end
      end
      for u = u0, u1 do
        local sx, sy = G.proj(tx, ty, u, hv, z)
        local isEdge = (z == zTop or u == u0 or u == u1)
        plot(t, sx, sy, isEdge and C.steel_light or C.glass_tint, G.NORM_WALL_SW,
             (z == zTop) and C.festive_gold or G.TRANSPARENT)
      end
      for v = -hv, hv do
        local sx, sy = G.proj(tx, ty, u1, v, z)
        local isEdge = (z == zTop or v == -hv or v == hv)
        plot(t, sx, sy, isEdge and C.steel_mid or C.tunic_navy, G.NORM_WALL_SE,
             (z == zTop) and C.emit_gold or G.TRANSPARENT)
      end
    end
    -- Tiny subtle HSBC/Taikoo red diamond sign accent near top corner
    if hasHsbcMark then
      local mx, my = G.proj(tx, ty, 2, hv, zTop - 2)
      plot(t, mx, my, C.festive_crimson, G.NORM_WALL_SW, C.festive_crimson)
      plot(t, mx + 1, my, C.paper_ivory, G.NORM_WALL_SW, C.emit_core)
    end
  end

  -- 1. Back-left Tower 1 (212m, rel -28, -5, h=60) — tallest!
  drawTaikooTower(ax - 28, ay - 5, 8, 7, 10, 60, 1, 501, true)

  -- 2. Back-right Mandarin Oriental Hotel (rel +24, +4, h=36) — warmer bronze-blue glass
  local mox, moy = ax + 24, ay + 4
  solidBox(t, mox, moy, -6, -5, 6, 5, 10, 36, {
    chamfer = 1, sw = C.window_glass, se = C.steel_dark, top = C.stone_crown,
    bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, mox, moy, "sw", {
    u0 = -5, u1 = 5, v = 5, z0 = 11, z1 = 35,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.stone_light, spandrelCol = C.stone_mid,
    mullionStep = 3, floorStep = 3, emitChance = 36,
    emitColors = { C.emit_gold, C.emit_core, C.emit_orange }, seed = 521,
  })
  curtainWallClean(t, mox, moy, "se", {
    v0 = -4, v1 = 4, u = 6, z0 = 11, z1 = 35,
    glassCol = C.steel_dark, glassHi = C.window_glass,
    mullionCol = C.stone_mid, spandrelCol = C.stone_shade,
    mullionStep = 3, floorStep = 3, emitChance = 28,
    emitColors = { C.emit_gold }, seed = 533,
  })

  -- 3. Arquitectonica Folded-Origami Light-Stone Retail Podium + 2-Tier Stepped Rooftop Garden!
  solidBox(t, ax - 2, ay + 2, -24, -10, 22, 10, 0, 12, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      if z >= 11 then return C.paper_ivory, C.festive_gold end
      if z >= 2 and z <= 9 and (a % 4 ~= 0) then
        return C.window_glass, (z >= 3 and z <= 7) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = function(a, zr, u, v, z)
      if z >= 11 then return C.stone_sun, C.emit_gold end
      if z >= 2 and z <= 9 and (a % 4 ~= 0) then return C.steel_dark, (z == 5) and C.emit_gold or G.TRANSPARENT end
      return C.stone_mid
    end,
    chamferFace = C.stone_sun,
    top = function(a, b, u, v)
      -- Folded origami stone facets + dark skylight seams + emerald rooftop garden terrace!
      if u >= -8 and u <= 12 and v >= -7 and v <= 3 then
        if (u + v) % 4 == 0 then return C.pine_mid end
        return ((u - v) % 3 == 0) and C.grass_sun or C.grass_mid
      end
      -- Origami diagonal skylight crease lines across light-stone roof
      if math.abs(u - v * 2) <= 1 or math.abs(u + v * 2 - 10) <= 1 then
        return C.opera_charcoal, C.emit_core
      end
      return ((u + v) > 0) and C.stone_sun or C.stone_light
    end,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })
  -- Second upper stepped emerald garden terrace box (z=12..15)
  solidBox(t, ax - 2, ay + 2, -6, -6, 10, 2, 12, 15, {
    sw = C.stone_sun, se = C.stone_mid,
    top = function(a, b, u, v)
      if u == -6 or u == 10 or v == -6 or v == 2 then return C.paper_cream, C.emit_core end
      return ((u + v) % 2 == 0) and C.grass_sun or C.grass_mid
    end,
  })

  -- 4. Front-right Tower 2 (165m, rel +13, +11, h=48) — drawn last so it sits cleanly in front!
  drawTaikooTower(ax + 13, ay + 10, 7, 6, 10, 48, -1, 557, true)

  G.addOutline(t, C.ink)
  G.saveTriple(t, "taikoo_hui", ax, ay, { footprint = { 3, 2 }, grid = { 29, 13 } })
end

-- ============================================================================
-- F06. ONELINK WALK & CENTER (万菱汇·万菱国际中心) — 64x96, anchor (32, 78), h=62
--      Sleek chamfered blue-grey/silver 218m tower rising above curved flowing
--      pale-stone cantilevered horizontal mall eaves!
-- ============================================================================
local function build_onelink_walk()
  local W, H = 64, 96
  local ax, ay = 32, 78
  local t = G.newTriple(W, H)

  -- 1. Sleek chamfered 218m OneLink International Center tower (h=62)
  solidBox(t, ax - 4, ay - 2, -8, -7, 8, 7, 10, 60, {
    chamfer = 2,
    sw = C.glass_tint, se = C.window_glass, top = C.stone_crown,
    chamferFace = function(px, zr) return (zr % 4 == 0) and C.steel_light or C.crystal_mid end,
    bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, ax - 4, ay - 2, "sw", {
    u0 = -6, u1 = 6, v = 7, z0 = 11, z1 = 59,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 3, floorStep = 4, emitChance = 28,
    emitColors = { C.emit_gold, C.emit_core }, seed = 601,
  })
  curtainWallClean(t, ax - 4, ay - 2, "se", {
    v0 = -5, v1 = 5, u = 8, z0 = 11, z1 = 59,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 4, emitChance = 22,
    emitColors = { C.emit_gold }, seed = 613,
  })
  roofParapet(t, ax - 4, ay - 2, -8, -7, 8, 7, 60, 2, {
    chamfer = 2, lit = C.paper_cream, shade = C.steel_light, topSW = C.paper_ivory, topSE = C.steel_light,
    emitTop = C.festive_gold,
  })
  solidBox(t, ax - 4, ay - 2, -4, -3, 3, 2, 60, 62, {
    sw = C.stone_sun, se = C.steel_mid, top = C.paper_ivory,
  })

  -- 2. Sweeping Curved Cantilevered Pale-Stone Ribbon Mall Podium (OneLink Walk!)
  --    4 stepped curved horizontal pale-stone overhanging eaves sweeping forward-right!
  local pox, poy = ax + 6, ay + 4
  for tier = 0, 3 do
    local z0 = tier * 3
    local z1 = z0 + 2
    local inset = tier
    local rx = 18 - inset
    local ry = 9 - math.floor(inset * 0.5)
    for z = z0, z1 do
      local isEave = (z == z1)
      G.ellipticalSlice(t, pox, poy, z, rx + (isEave and 1 or 0), ry, {
        shader = function(dx, dy, ang, r)
          if isEave then
            if r >= 0.84 then
              local lit = (dx < 2)
              local em = (dy > 0) and ((tier % 2 == 0) and C.emit_gold or C.emit_orange) or G.TRANSPARENT
              return lit and C.paper_ivory or C.stone_sun, em, dx / math.max(rx, 1) * 0.4, 0.78, 0.55
            end
            return C.stone_crown, G.TRANSPARENT, 0, 0.78, 0.62
          else
            -- Recessed dark glass gallery between flowing white eaves
            local lit = (dx < 0)
            local isSign = (tier == 1 and dx >= -4 and dx <= 4 and dy > 0)
            if isSign then return C.awning_red, C.festive_crimson end
            return lit and C.glass_tint or C.window_glass, (dy > 0 and z == z0 + 1) and C.emit_gold or G.TRANSPARENT
          end
        end,
      })
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "onelink_walk", ax, ay, { footprint = { 2, 2 }, grid = { 27, 15 } })
end

-- ============================================================================
-- F07. THE PINNACLE (广晟国际大厦) — 56x136, anchor (28, 118), h=102
--      Real-photo verified (pinnacle_day.jpg): Warm granite-clad Neo-Gothic
--      supertall (NOT glass!) with crisp vertical stone pilasters, horizontal
--      belt courses, 4 dramatic stepped setback crown tiers & slender needle spire!
-- ============================================================================
local function build_the_pinnacle()
  local W, H = 56, 136
  local ax, ay = 28, 118
  local t = G.newTriple(W, H)

  -- 1. Heavy granite classical podium base (z=0..10)
  solidBox(t, ax, ay, -11, -11, 11, 11, 0, 10, {
    chamfer = 1,
    sw = function(a, zr, u, v, z)
      if z == 10 then return C.stone_crown end
      if z >= 2 and z <= 8 and (a % 3 ~= 0) then return C.tunic_navy, (z >= 3 and z <= 7) and C.emit_gold or G.TRANSPARENT end
      return C.stone_light
    end,
    se = function(a, zr, u, v, z)
      if z == 10 then return C.stone_light end
      if z >= 2 and z <= 8 and (a % 3 ~= 0) then return C.coal_mid, (z == 5) and C.emit_orange or G.TRANSPARENT end
      return C.stone_shade
    end,
    top = C.stone_crown, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- Helper for Neo-Gothic granite shaft tiers with strong vertical stone pilasters & deep window slots!
  local function drawGraniteTier(hu, hv, z0, z1, seed, isCrown)
    solidBox(t, ax, ay, -hu, -hv, hu, hv, z0, z1, {
      sw = function(a, zr, u, v, z)
        -- Thick stone corner piers + dense vertical granite pilasters every 3px!
        local isCorner = (u == -hu or u == -hu + 1 or u == hu or u == hu - 1)
        local isBelt   = (zr == 0 or z == z1 or (zr > 4 and zr % 20 <= 1))
        local isPilaster = (a % 3 == 0)
        if isCorner then
          local em = (z % 4 == 0 and z > 18) and C.emit_gold or G.TRANSPARENT
          return C.stone_sun, em
        elseif isBelt then
          return C.stone_light, (z == z1 and isCrown) and C.festive_gold or G.TRANSPARENT
        elseif isPilaster then
          return C.stone_mid, G.TRANSPARENT
        else
          -- Deep recessed dark blue-slate window slots between stone pilasters
          if zr % 4 == 0 then return C.stone_mortar end
          local h = G.hash(math.floor(a / 3) * 19, math.floor(zr / 4) * 23, seed) % 100
          local em = (h < 22) and ((h < 8) and C.emit_core or C.emit_gold) or G.TRANSPARENT
          return C.tunic_navy, em
        end
      end,
      se = function(a, zr, u, v, z)
        local isCorner = (v == -hv or v == -hv + 1 or v == hv or v == hv - 1)
        local isBelt   = (zr == 0 or z == z1 or (zr > 4 and zr % 20 <= 1))
        local isPilaster = (a % 3 == 0)
        if isCorner then
          return C.stone_mid, (z % 4 == 0 and z > 18) and C.emit_orange or G.TRANSPARENT
        elseif isBelt then
          return C.stone_shade, (z == z1 and isCrown) and C.emit_gold or G.TRANSPARENT
        elseif isPilaster then
          return C.stone_shade, G.TRANSPARENT
        else
          if zr % 4 == 0 then return C.stone_mortar end
          local h = G.hash(math.floor(a / 3) * 13, math.floor(zr / 4) * 17, seed + 41) % 100
          return C.coal_mid, (h < 16) and C.emit_gold or G.TRANSPARENT
        end
      end,
      top = C.stone_crown, cornerCol = C.paper_cream,
      bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
      emitBevel = isCrown and C.festive_gold or G.TRANSPARENT,
    })
  end

  -- 2. Main Granite Shaft (z=10..70)
  drawGraniteTier(9, 9, 10, 70, 701, false)
  -- 3. 4 Dramatic Neo-Gothic Stepped Setback Crown Tiers (z=70..94) matching pinnacle_day.jpg!
  drawGraniteTier(7, 7, 70, 79, 719, true)
  drawGraniteTier(5, 5, 79, 86, 733, true)
  drawGraniteTier(3, 3, 86, 91, 743, true)
  drawGraniteTier(2, 2, 91, 95, 757, true)

  -- 4. Slender Central Neo-Gothic Needle Spire (z=95..104 -> total ~102px!)
  for z = 95, 104 do
    local sx, sy = ax, ay - z
    local isTip = (z == 104)
    if z <= 97 then
      plot(t, sx - 1, sy, C.stone_sun, G.NORM_WALL_SW, C.emit_gold)
      plot(t, sx,     sy, C.paper_ivory, G.NORM_CAMERA, C.emit_core)
      plot(t, sx + 1, sy, C.stone_mid, G.NORM_WALL_SE, G.TRANSPARENT)
    else
      plot(t, sx, sy, isTip and C.festive_crimson or C.steel_light, G.NORM_CAMERA,
           isTip and C.festive_crimson or ((z % 2 == 0) and C.emit_core or G.TRANSPARENT))
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "the_pinnacle", ax, ay, { footprint = { 2, 2 }, grid = { 19, 20 } })
end

-- ============================================================================
-- F08. PEARL RIVER TOWER (珠江城大厦) — 64x120, anchor (32, 104), h=88
--      Replaces cbd_west_cluster! Real-photo verified (pearl_river_tower_windholes.jpg):
--      Sculptural double-curved billowing aerodynamic sail glass silhouette with
--      rounded pointed blade crest, central spine, and 2 unmistakable horizontal
--      dark wind-turbine slot openings with bright silver-cyan glowing inner rims!
-- ============================================================================
local function build_pearl_river_tower()
  local W, H = 64, 120
  local ax, ay = 32, 104
  local t = G.newTriple(W, H)

  -- 1. Crisp glass-and-granite lobby base (z=0..7)
  solidBox(t, ax, ay, -12, -8, 12, 8, 0, 7, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      if z == 7 then return C.paper_cream end
      if z >= 1 and z <= 5 and a % 3 ~= 0 then return C.crystal_mid, C.emit_core end
      return C.steel_light
    end,
    se = function(a, zr, u, v, z)
      if z == 7 then return C.steel_light end
      return C.steel_dark
    end,
    chamferFace = C.crystal_hi, top = C.stone_crown,
    bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })

  -- 2. HERO DOUBLE-CURVED AERODYNAMIC SAIL MONOLITH + 2 WIND-TURBINE SLOTS (z=7..88)
  local cx, cy = ax, ay
  for z = 7, 88 do
    local frac = (z - 7) / 81.0
    -- Billowing aerodynamic sail profile matching pearl_river_tower_windholes.jpg:
    -- Wide lower/mid body smoothly curving inward at upper third to a rounded pointed crest!
    local rx
    if frac < 0.72 then
      rx = 13.0 + math.sin(frac / 0.72 * math.pi) * 1.4 - frac * 1.8
    else
      local uTop = (frac - 0.72) / 0.28
      rx = 11.7 * math.sqrt(math.max(0.02, 1.0 - uTop * uTop * 0.94))
    end
    local ry = math.max(2.0, rx * 0.44)

    -- Two unmistakable horizontal wind-turbine slot openings (24-25F at z=29..32, 50-51F at z=59..62)!
    local inSlot1 = (z >= 29 and z <= 32)
    local inSlot2 = (z >= 59 and z <= 62)
    local isSlotLip = (z == 28 or z == 33 or z == 58 or z == 63)

    -- Gently pinch inward right at the funnel-shaped wind-turbine openings!
    if inSlot1 or inSlot2 then rx = rx - 1.2 end

    G.ellipticalSlice(t, cx, cy, z, rx, ry, {
      shader = function(dx, dy, ang, r)
        local lit = (dx < 1)
        local isSpine = (math.abs(dx - 1) <= 0.6 and dy >= 0)
        local isOuterRim = (math.abs(dx) >= rx - 1.2)
        if inSlot1 or inSlot2 then
          -- Deep dark wind-turbine intake tunnel (kept dark inside, subtle cyan turbine dot deep inside!)
          if isOuterRim then
            return lit and C.steel_light or C.steel_mid, G.TRANSPARENT
          end
          local isTurbineGlint = (z == 30 or z == 60) and (math.abs(dx + 4) <= 1 or math.abs(dx - 5) <= 1) and dy > 0
          return C.coal_deep, isTurbineGlint and C.neon_cyan or G.TRANSPARENT
        elseif isSlotLip then
          -- Iconic bright silver-cyan glowing inner lip framing the twin wind holes!
          local col = lit and C.crystal_hi or C.steel_light
          local em  = (dy > 0) and (lit and C.crystal_hi or C.neon_cyan) or G.TRANSPARENT
          return col, em
        elseif z >= 86 then
          -- Sleek rounded pointed blade crest
          return lit and C.paper_ivory or C.crystal_hi, (z == 88) and C.festive_gold or C.crystal_hi
        elseif isSpine then
          return C.steel_light, (z % 4 == 0) and C.emit_core or G.TRANSPARENT
        elseif isOuterRim then
          return lit and C.paper_ivory or C.steel_mid, (z % 3 == 0 and dy >= 0) and C.crystal_hi or G.TRANSPARENT
        else
          -- Billowing silver-ice-blue curved glass with subtle horizontal louver ribs
          local isLouv = (z % 3 == 0)
          local sheen = ((dx + z * 2) % 19 < 4)
          local col
          if lit then
            col = isLouv and C.glass_tint or (sheen and C.crystal_hi or C.crystal_mid)
          else
            col = isLouv and C.tunic_navy or C.window_glass
          end
          local flr = math.floor(z / 3)
          local bay = math.floor((dx + 16) / 3)
          local h = G.hash(bay * 17, flr * 23, 801) % 100
          local em = (dy >= 0 and not isLouv and h < 22) and ((h < 8) and C.emit_core or C.emit_gold) or G.TRANSPARENT
          return col, em
        end
      end,
    })
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "pearl_river_tower", ax, ay, { footprint = { 2, 2 }, grid = { 16, 22 } })
end

-- ============================================================================
-- F09. YUEXIU FINANCIAL TOWER (越秀金融大厦) — 56x120, anchor (28, 102), h=86
--      Real-photo verified (yuexiu_financial_sail_facade.jpg): Deep steel-blue
--      double-curved origami sail glass monolith rising to a crisp slanted
--      diagonal blade crown (ZERO hollow arch!).
-- ============================================================================
local function build_yuexiu_financial()
  local W, H = 56, 120
  local ax, ay = 28, 102
  local t = G.newTriple(W, H)

  -- 1. Crisp glass-colonnade lobby plinth (z=0..7)
  solidBox(t, ax, ay, -10, -8, 10, 8, 0, 7, {
    chamfer = 1,
    sw = function(a, zr, u, v, z)
      if z == 7 then return C.steel_light end
      return (a % 3 == 0) and C.steel_mid or C.window_glass, (z >= 2 and z <= 5 and a % 3 ~= 0) and C.emit_gold or G.TRANSPARENT
    end,
    se = C.steel_dark, top = C.steel_mid,
  })

  -- 2. Deep Steel-Blue Double-Curved Origami Sail Shaft + Slanted Diagonal Blade Crown (z=7..86)
  local cx, cy = ax, ay
  for z = 7, 86 do
    local frac = (z - 7) / 79.0
    -- Smooth origami taper & sweeping right-arc curve matching yuexiu_financial_sail_facade.jpg
    local leftX  = -12 + math.floor(frac * 4.0 + 0.5)
    local rightX =  12 - math.floor((frac ^ 1.35) * 3.0 + 0.5)
    -- Slanted diagonal blade roofline across the top 10px (left-low z=76 -> right-high z=86!)
    for dx = leftX, rightX do
      local tX = (dx - leftX) / math.max(1, rightX - leftX)
      local maxZ = 76 + math.floor(tX * 10.5 + 0.5)
      if z <= maxZ then
        local sy = cy + math.floor((1.0 - math.abs(tX - 0.5) * 1.35) * 3.2 + 0.5) - z
        local sx = cx + dx
        local isBladeEdge = (z == maxZ)
        local isLeftArc   = (dx == leftX)
        local isRightArc  = (dx == rightX)
        local isRidge     = (dx == math.floor(G.lerp(leftX, rightX, 0.58) + 0.5))
        local lit         = (dx <= math.floor(G.lerp(leftX, rightX, 0.58) + 0.5))
        local isLouver    = (z % 2 == 0)

        local col, em, norm
        em = G.TRANSPARENT
        norm = lit and G.NORM_WALL_SW or G.NORM_WALL_SE

        if isBladeEdge then
          col  = lit and C.paper_ivory or C.steel_light
          em   = C.festive_gold
          norm = G.NORM_TOP
        elseif isLeftArc then
          col = C.steel_light
          em  = (z % 2 == 0) and C.crystal_hi or C.emit_gold
        elseif isRightArc then
          col = C.steel_mid
        elseif isRidge then
          col = C.steel_light
          norm = G.NORM_CAMERA
        else
          -- Deep slate-blue/navy breathing glass with crisp fine horizontal shading louvers
          if lit then
            col = isLouver and C.steel_dark or (((dx + z) % 15 < 3) and C.crystal_deep or C.window_glass)
          else
            col = isLouver and C.coal_mid or C.tunic_navy
          end
          local flr = math.floor(z / 4)
          local bay = math.floor((dx + 14) / 3)
          local h = G.hash(bay * 19, flr * 23, 901) % 100
          if not isLouver and h < 18 then
            em = (h < 7) and C.emit_core or C.emit_gold
          end
        end
        plot(t, sx, sy, col, norm, em)
      end
    end
  end

  -- Clean thin 2px back-deck cap behind the slanted diagonal blade crest so crown reads 3D
  do
    local leftTop, rightTop = -8, 9
    for dx = leftTop + 1, rightTop - 1 do
      local tX = (dx - leftTop) / math.max(1, rightTop - leftTop)
      local maxZ = 76 + math.floor(tX * 10.5 + 0.5)
      local baseY = cy + math.floor((1.0 - math.abs(tX - 0.5) * 1.35) * 3.2 + 0.5) - maxZ
      for back = 1, 2 do
        if not G.isOpaque(G.getPx(t.day, cx + dx, baseY - back)) then
          plot(t, cx + dx, baseY - back, (back == 1) and C.steel_light or C.steel_mid, G.NORM_TOP, G.TRANSPARENT)
        end
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "yuexiu_financial", ax, ay, { footprint = { 2, 2 }, grid = { 25, 21 } })
end

-- ============================================================================
-- F10. R&F CENTER (富力中心) — 56x104, anchor (28, 82), h=66
--      Real-photo verified (rf_center_facade.jpg): Cobalt-blue glass tower with
--      crisp horizontal bands, playful staggered dark recessed square cutout
--      windows jumping across the facade, and slanted chamfered crown!
-- ============================================================================
local function build_rf_center()
  local W, H = 56, 104
  local ax, ay = 28, 82
  local t = G.newTriple(W, H)

  -- Staggered playful recessed square cutout coordinates (matches rf_center_facade.jpg!)
  local swCutouts = {
    { -6, 18 }, { 2, 23 }, { -3, 30 }, { 5, 35 }, { -6, 42 }, { 1, 48 }, { 5, 54 }, { -4, 57 }
  }
  local seCutouts = {
    { -4, 21 }, { 3, 28 }, { -2, 37 }, { 4, 44 }, { -5, 51 }, { 2, 56 }
  }
  local function isInCutout(list, p, z)
    for idx, c in ipairs(list) do
      if p >= c[1] and p <= c[1] + 2 and z >= c[2] and z <= c[2] + 2 then
        return true, idx
      end
    end
    return false, 0
  end

  -- 1. Crisp 6px dark glass lobby plinth
  solidBox(t, ax, ay, -9, -8, 9, 8, 0, 6, {
    chamfer = 1, sw = C.steel_dark, se = C.coal_mid, top = C.steel_mid,
  })

  -- 2. Main Cobalt-Blue Glass Shaft with Horizontal Bands & Staggered Square Cutouts (z=6..60)
  solidBox(t, ax, ay, -8, -7, 8, 7, 6, 60, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      local cut, idx = isInCutout(swCutouts, u, z)
      if cut then
        local warmDot = (idx % 3 == 0 and z == swCutouts[idx][2] + 1)
        return C.opera_charcoal, warmDot and C.emit_orange or G.TRANSPARENT
      end
      if zr % 3 == 0 then return C.steel_light end
      local h = G.hash(math.floor(a / 3), math.floor(zr / 3), 1001) % 100
      local col = ((a + zr) % 14 < 3) and C.glass_tint or C.crystal_deep
      return col, (h < 22) and ((h < 8) and C.emit_core or C.emit_gold) or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      local cut, idx = isInCutout(seCutouts, v, z)
      if cut then
        return C.coal_deep, (idx % 3 == 1 and z == seCutouts[idx][2] + 1) and C.emit_orange or G.TRANSPARENT
      end
      if zr % 3 == 0 then return C.steel_mid end
      local h = G.hash(math.floor(a / 3), math.floor(zr / 3), 1019) % 100
      return C.tunic_navy, (h < 16) and C.emit_gold or G.TRANSPARENT
    end,
    chamferFace = function(px, zr)
      if zr % 3 == 0 then return C.steel_light end
      return C.tunic_cobalt
    end,
    top = C.steel_light,
  })

  -- 3. Slanted Chamfered Crown (z=60..66) — fill solid slice at every z step for zero notches!
  for z = 60, 66 do
    local f = (z - 60) / 6.0
    local u0 = -8 + math.floor(f * 5 + 0.5)
    local u1 = 8
    for u = u0, u1 do
      for v = -7, 7 do
        local sx, sy = G.proj(ax, ay, u, v, z)
        local col = (z == 66 and v == 7) and C.paper_ivory or ((u == u0) and C.steel_light or C.steel_mid)
        plot(t, sx, sy, col, G.NORM_TOP, G.TRANSPARENT)
      end
    end
    for u = u0, u1 do
      local sx, sy = G.proj(ax, ay, u, 7, z)
      local isEdge = (z == 66 or u == u0 or u == u1)
      plot(t, sx, sy, isEdge and C.paper_ivory or C.glass_tint, G.NORM_WALL_SW,
           isEdge and C.festive_gold or G.TRANSPARENT)
    end
    for v = -7, 7 do
      local sx, sy = G.proj(ax, ay, u1, v, z)
      local isEdge = (z == 66 or v == -7 or v == 7)
      plot(t, sx, sy, isEdge and C.steel_light or C.tunic_navy, G.NORM_WALL_SE,
           isEdge and C.emit_gold or G.TRANSPARENT)
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "rf_center", ax, ay, { footprint = { 2, 2 }, grid = { 16, 26 } })
end

-- ============================================================================
-- F11. KINGOLD CENTURY (侨鑫国际金融中心) — 56x96, anchor (28, 78), h=62+24
--      SOM "Spring Bamboo": subtle 2-deg inward taper, graduated overhanging
--      white aluminum eaves (tighter below, wider above), luminous golden
--      openwork crown trellis + front-right 18F serviced apartment companion!
-- ============================================================================
local function build_kingold_century()
  local W, H = 56, 96
  local ax, ay = 28, 78
  local t = G.newTriple(W, H)

  -- 1. Main Office Tower (z=0..54 shaft + z=55..62 luminous openwork golden crown trellis!)
  for z = 0, 54 do
    local frac = z / 54.0
    -- Subtle spring-bamboo profile: slightly full lower-mid, gently tapering 2 deg upward!
    local bulge = math.sin(frac * math.pi * 0.7) * 0.8
    local rx = (11.0 + bulge) * (1.0 - 0.16 * frac)
    local ry = rx * 0.52
    -- Graduated horizontal white overhanging aluminum eaves (tighter below every 3px, wider above every 4px!)
    local isEave = (z > 4) and ((z < 28 and (z % 3 == 0)) or (z >= 28 and (z % 4 == 0)))
    local rDrawX = rx + (isEave and 1.4 or 0.0)
    local rDrawY = ry + (isEave and 0.6 or 0.0)

    G.ellipticalSlice(t, ax, ay, z, rDrawX, rDrawY, {
      shader = function(dx, dy, ang, r)
        local lit = (dx < 1)
        if isEave then
          local col = lit and C.paper_ivory or C.stone_crown
          -- Restrained architectural eave glow: light crisp alternating rings + top eave rim
          local glowEave = (z == 52 or z % 8 == 0 or (z < 28 and z % 6 == 0))
          local em = (glowEave and dy > 1 and r > 0.87) and (lit and C.emit_core or C.emit_gold) or G.TRANSPARENT
          return col, em
        end
        local col = lit and C.glass_tint or C.window_glass
        local h = G.hash(math.floor((dx + 14) / 3), math.floor(z / 4), 1101) % 100
        local em = (dy > 0 and h < 13) and C.emit_gold or G.TRANSPARENT
        return col, em
      end,
    })
  end

  -- 2. Iconic Openwork Luminous Golden Crown Trellis ("皇冠花架", z=55..62)!
  --    Recessed dark-glass sky-drum core behind glowing golden vertical trellis columns
  --    so addOutline never injects heavy dark interior stripes between columns!
  for z = 55, 62 do
    local f = (z - 55) / 7.0
    local rx = 9.0 + f * 1.3 -- flares subtly outward like a royal crown!
    local ry = rx * 0.5
    local isTopRing = (z == 62)
    -- Recessed dark sky-drum core
    if z <= 61 then
      G.ellipticalSlice(t, ax, ay, z, rx - 1.2, ry - 0.5, {
        shader = function(dx, dy, ang, r)
          if z == 61 then return C.steel_dark, G.TRANSPARENT, 0, 0.78, 0.62 end
          return (dx < 1) and C.tunic_navy or C.coal_mid, G.TRANSPARENT
        end,
      })
    end
    -- Glowing outer golden trellis bars + solid golden crown ring
    G.ellipticalSlice(t, ax, ay, z, rx, ry, {
      hollow = 0.78,
      shader = function(dx, dy, ang, r)
        local isBar = isTopRing or (math.abs(math.sin(ang * 6)) > 0.74)
        if not isBar then return nil end
        local lit = (dx < 1)
        local col = isTopRing and C.paper_ivory or (lit and C.stone_crown or C.steel_light)
        local em  = isTopRing and C.festive_gold or ((dy > 0) and C.emit_gold or G.TRANSPARENT)
        return col, em
      end,
    })
  end

  -- 3. 18F Serviced Apartment Companion (rel +10, +10, h=24, drawn in front-right!)
  local aox, aoy = ax + 10, ay + 10
  solidBox(t, aox, aoy, -5, -4, 5, 4, 0, 24, {
    chamfer = 1,
    sw = function(a, zr, u, v, z)
      if zr % 3 == 0 then return C.paper_cream end
      local h = G.hash(a, math.floor(zr / 3), 1129) % 10
      return C.glass_tint, (h < 3) and C.emit_gold or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      if zr % 3 == 0 then return C.stone_sun end
      return C.window_glass, (zr % 6 == 2) and C.emit_gold or G.TRANSPARENT
    end,
    chamferFace = C.paper_cream, top = C.paper_ivory,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "kingold_century", ax, ay, { footprint = { 2, 2 }, grid = { 17, 23 } })
end

-- ============================================================================
-- F12. POLY CENTER (保利中心) — 64x80, anchor (32, 64), h=48
--      Wide elongated East-West thin glass-slab office block overlooking the
--      Pearl River & Ersha Island!
-- ============================================================================
local function build_poly_center()
  local W, H = 64, 80
  local ax, ay = 32, 64
  local t = G.newTriple(W, H)

  -- Open colonnade base + subtle green garden strip (z=0..5)
  solidBox(t, ax, ay, -15, -5, 15, 5, 0, 5, {
    sw = function(a, zr, u, v, z)
      if z == 5 then return C.stone_sun end
      if a % 5 == 0 then return C.stone_crown end
      if z == 1 then return C.grass_mid end
      return C.steel_dark, (z >= 2 and z <= 4) and C.emit_gold or G.TRANSPARENT
    end,
    se = C.stone_mid, top = C.stone_crown,
  })

  -- Elongated East-West thin glass slab (u in -15..15 = wide 30px broadside, v in -5..5 = slim 10px depth!)
  solidBox(t, ax, ay, -15, -5, 15, 5, 5, 46, {
    sw = C.glass_tint, se = C.window_glass, top = C.stone_crown,
    cornerCol = C.paper_ivory, bevelSW = C.paper_ivory, bevelSE = C.steel_mid,
  })
  curtainWallClean(t, ax, ay, "sw", {
    u0 = -14, u1 = 14, v = 5, z0 = 6, z1 = 45,
    glassCol = C.glass_tint, glassHi = C.crystal_mid,
    mullionCol = C.steel_light, spandrelCol = C.steel_mid,
    mullionStep = 5, floorStep = 3, emitChance = 32,
    emitColors = { C.emit_gold, C.emit_core }, seed = 1201,
  })
  curtainWallClean(t, ax, ay, "se", {
    v0 = -4, v1 = 4, u = 15, z0 = 6, z1 = 45,
    glassCol = C.window_glass, glassHi = C.glass_tint,
    mullionCol = C.steel_mid, spandrelCol = C.steel_dark,
    mullionStep = 3, floorStep = 3, emitChance = 20,
    emitColors = { C.emit_gold }, seed = 1217,
  })
  -- Clean recessed rooftop parapet & slim mechanical penthouse (z=46..48)
  roofParapet(t, ax, ay, -15, -5, 15, 5, 46, 1, {
    lit = C.stone_light, shade = C.stone_mid, topSW = C.paper_ivory, topSE = C.stone_light,
    emitTop = C.emit_core,
  })
  solidBox(t, ax, ay, -5, -2, 5, 2, 46, 48, {
    sw = C.stone_sun, se = C.stone_mid, top = C.paper_ivory,
  })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "poly_center", ax, ay, { footprint = { 2, 1 }, grid = { 12, 27 } })
end

-- ============================================================================
-- F13. BANGHUA GLOBAL PLAZA (邦华环球广场) — 56x88, anchor (28, 66), h=50
--      Transparent glass lobby + staggered bamboo-rib vertical mullions +
--      faceted 3D crystal prism glass crown!
-- ============================================================================
local function build_banghua_global()
  local W, H = 56, 88
  local ax, ay = 28, 66
  local t = G.newTriple(W, H)

  -- 1. Bright 23m transparent glass lobby (z=0..7)
  solidBox(t, ax, ay, -9, -8, 9, 8, 0, 7, {
    sw = function(a, zr, u, v, z)
      if z == 7 then return C.steel_dark end
      return (a % 3 == 0) and C.crystal_hi or C.crystal_mid, (z >= 1 and z <= 5) and C.emit_core or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      if z == 7 then return C.coal_mid end
      return (a % 3 == 0) and C.steel_light or C.glass_tint, (z >= 2 and z <= 5) and C.emit_gold or G.TRANSPARENT
    end,
    top = C.steel_light,
  })

  -- 2. Staggered Bamboo-Joint Vertical Mullion Shaft (z=7..40)
  solidBox(t, ax, ay, -8, -7, 8, 7, 7, 40, {
    sw = function(a, zr, u, v, z)
      -- Bamboo-joint offset: vertical ribs shift by +1px every 11px of height!
      local joint = math.floor(zr / 11)
      local isJointLine = (zr % 11 == 0)
      if isJointLine then return C.steel_light end
      local shifted = (a + (joint % 2)) % 3 == 0
      if shifted then
        return C.paper_ivory, (joint % 2 == 0 and zr % 2 == 0) and C.emit_core or G.TRANSPARENT
      end
      local h = G.hash(a, math.floor(zr / 4), 1301) % 100
      return C.glass_tint, (h < 18) and C.emit_gold or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      local joint = math.floor(zr / 11)
      if zr % 11 == 0 then return C.steel_mid end
      if (a + (joint % 2)) % 3 == 0 then return C.steel_light end
      local h = G.hash(a, math.floor(zr / 4), 1319) % 100
      return C.window_glass, (h < 14) and C.emit_gold or G.TRANSPARENT
    end,
    top = C.crystal_mid, cornerCol = C.crystal_hi,
  })

  -- 3. Faceted 3D Crystal Prism Crown (z=40..51) — fill full slice every z step for zero notches!
  for z = 40, 51 do
    local f = (z - 40) / 11.0
    local u0 = -8 + math.floor(f * 6 + 0.5)
    local u1 =  8 - math.floor(f * 2 + 0.5)
    local v0 = -7 + math.floor(f * 3 + 0.5)
    local v1 =  7 - math.floor(f * 5 + 0.5)
    for u = u0, u1 do
      for v = v0, v1 do
        local sx, sy = G.proj(ax, ay, u, v, z)
        local isTop = (z == 51)
        local col = isTop and C.paper_ivory or ((u == u0 or v == v0) and C.crystal_hi or C.crystal_mid)
        plot(t, sx, sy, col, G.NORM_TOP, isTop and C.emit_core or G.TRANSPARENT)
      end
    end
    for u = u0, u1 do
      local sx, sy = G.proj(ax, ay, u, v1, z)
      local isRidge = (u == u0 or u == u1 or z == 51 or math.abs(u - math.floor(G.lerp(u0, u1, 0.4))) <= 0)
      plot(t, sx, sy, isRidge and C.crystal_hi or ((u < 0) and C.crystal_hi or C.crystal_mid),
           G.NORM_ROOF_SW, isRidge and C.festive_gold or ((z % 3 == 0) and C.neon_cyan or G.TRANSPARENT))
    end
    for v = v0, v1 do
      local sx, sy = G.proj(ax, ay, u1, v, z)
      local isRidge = (v == v0 or v == v1 or z == 51)
      plot(t, sx, sy, isRidge and C.steel_light or C.tunic_cobalt,
           G.NORM_ROOF_SE, isRidge and C.festive_gold or G.TRANSPARENT)
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "banghua_global", ax, ay, { footprint = { 2, 2 }, grid = { 13, 21 } })
end

-- ============================================================================
-- F14. AGILE CENTER (雅居乐中心) — 56x88, anchor (28, 68), h=52
--      SOM Elliptical tapered glass body accented by irregularly staggered
--      protruding horizontal sun-shading fins ("飞翅") + warm crown glow!
-- ============================================================================
local function build_agile_center()
  local W, H = 56, 88
  local ax, ay = 28, 68
  local t = G.newTriple(W, H)

  -- Irregularly staggered front-arc sun-shading fins (z, angleStart, angleEnd in visible front arc [0.25..2.85])
  local fins = {
    { 12, 0.35, 1.35 }, { 16, 1.65, 2.75 }, { 19, 0.70, 1.90 }, { 23, 1.85, 2.85 },
    { 26, 0.30, 1.40 }, { 30, 1.05, 2.25 }, { 34, 1.80, 2.80 }, { 37, 0.40, 1.55 },
    { 41, 1.35, 2.55 }, { 44, 0.55, 1.65 }, { 47, 1.60, 2.75 },
  }

  -- Elliptical curved glass cylinder (z=0..52)
  for z = 0, 52 do
    local frac = z / 52.0
    local rx = 10.5 * (1.0 - 0.10 * frac)
    local ry = rx * 0.54
    local isCrownGlow = (z >= 49 and z <= 51)
    local isTop = (z == 52)

    -- 1. Main smooth elliptical glass cylinder
    G.ellipticalSlice(t, ax, ay, z, rx, ry, {
      shader = function(dx, dy, ang, r)
        if isTop then
          return (r > 0.82) and C.paper_ivory or C.stone_crown,
                 (r > 0.82) and C.festive_gold or G.TRANSPARENT, 0, 0.78, 0.62
        end
        if z <= 4 then
          return (dx < 0) and C.crystal_mid or C.window_glass, (dy > 0 and z >= 1 and z <= 3) and C.emit_gold or G.TRANSPARENT
        end
        if isCrownGlow then
          return (dx < 1) and C.crystal_hi or C.glass_tint, (dy > 0) and C.emit_core or C.emit_gold
        end
        -- Curved glass specular band along the sunlit left curve
        local isSpec = (dx >= -6 and dx <= -4)
        local lit = (dx < 1)
        local col = isSpec and C.crystal_hi or (lit and C.crystal_mid or ((dx < 5) and C.glass_tint or C.window_glass))
        if z % 4 == 0 then col = lit and C.glass_tint or C.steel_dark end
        local h = G.hash(math.floor((dx + 12) / 3), math.floor(z / 4), 1401) % 100
        local em = (dy > 0 and z % 4 ~= 0 and h < 14) and C.emit_gold or G.TRANSPARENT
        return col, em
      end,
    })

    -- 2. Sleek protruding horizontal sun-shading eyebrow fins (飞翅) hugging the front arc (+1px overhang)
    for _, fn in ipairs(fins) do
      if z == fn[1] then
        G.ellipticalSlice(t, ax, ay, z, rx + 1.0, ry + 0.5, {
          hollow = 0.80,
          shader = function(dx, dy, ang, r)
            if dy <= 0 or ang < fn[2] or ang > fn[3] then return nil end
            local col = (dx < 1) and C.paper_ivory or C.stone_light
            local em  = C.emit_gold
            return col, em
          end,
        })
      end
    end
  end

  G.addOutline(t, C.ink)
  G.saveTriple(t, "agile_center", ax, ay, { footprint = { 2, 2 }, grid = { 17, 22 } })
end

-- ============================================================================
-- F15. R&F YINGLONG PLAZA (富力盈隆广场) — 56x88, anchor (28, 66), h=50
--      Art-Deco stepped limestone-and-glass tower with warm stone vertical
--      corner pilasters, curved sailing-glass corner & stepped crown piers!
-- ============================================================================
local function build_rf_yinglong()
  local W, H = 56, 88
  local ax, ay = 28, 66
  local t = G.newTriple(W, H)

  -- 1. 5F warm stone Art-Deco commercial podium (z=0..8)
  solidBox(t, ax, ay, -10, -8, 10, 8, 0, 8, {
    chamfer = 2,
    sw = function(a, zr, u, v, z)
      if z == 8 then return C.paper_cream end
      if z >= 1 and z <= 6 and (a == 7 or a == 8 or a == 11 or a == 12) then
        return C.steel_dark, (z >= 2 and z <= 5) and C.emit_gold or G.TRANSPARENT
      end
      return C.stone_sun
    end,
    se = C.stone_mid, chamferFace = C.stone_light, top = C.stone_crown,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- 2. Main Art-Deco Stone-Pilaster + Sailing-Glass Shaft (z=8..44)
  solidBox(t, ax, ay, -8, -7, 8, 7, 8, 44, {
    chamfer = 3,
    sw = function(a, zr, u, v, z)
      -- Thick warm limestone Art-Deco framing pilasters on outer edges
      if u <= -4 or u >= 4 then
        local em = (u == -5 and z % 3 == 0) and C.emit_gold or G.TRANSPARENT
        return (zr % 6 == 0) and C.stone_crown or C.stone_light, em
      end
      if zr % 3 == 0 then return C.stone_mid end
      local h = G.hash(a, math.floor(zr / 3), 1501) % 100
      return C.glass_tint, (h < 24) and ((h < 9) and C.emit_core or C.emit_gold) or G.TRANSPARENT
    end,
    se = function(a, zr, u, v, z)
      if v <= -3 or v >= 3 then
        return (zr % 6 == 0) and C.stone_light or C.stone_shade, G.TRANSPARENT
      end
      if zr % 3 == 0 then return C.steel_dark end
      local h = G.hash(a, math.floor(zr / 3), 1519) % 100
      return C.window_glass, (h < 18) and C.emit_gold or G.TRANSPARENT
    end,
    -- Curved sailing-glass front chamfer catching sky highlights!
    chamferFace = function(px, zr, u, v, z)
      if px == 0 or px == 6 then return C.paper_cream, (z % 3 == 0) and C.emit_gold or G.TRANSPARENT end
      if zr % 3 == 0 then return C.steel_light end
      return (px <= 3) and C.crystal_mid or C.glass_tint, (zr % 6 == 1) and C.emit_core or G.TRANSPARENT
    end,
    top = C.stone_crown, bevelSW = C.paper_ivory, bevelSE = C.stone_mid,
  })

  -- 3. Stepped Art-Deco Crown + Centered Lantern Penthouse (z=44..51)
  solidBox(t, ax, ay, -6, -5, 6, 5, 44, 48, {
    chamfer = 2,
    sw = C.stone_sun, se = C.stone_mid, chamferFace = C.crystal_hi, top = C.paper_cream,
    bevelSW = C.paper_ivory, bevelSE = C.stone_mid, emitBevel = C.festive_gold,
  })
  solidBox(t, ax, ay, -4, -3, 4, 3, 48, 51, {
    chamfer = 1,
    sw = C.paper_cream, se = C.stone_light, chamferFace = C.crystal_hi, top = C.paper_ivory,
    bevelSW = C.paper_ivory, bevelSE = C.stone_sun, emitBevel = C.emit_core,
  })

  G.addOutline(t, C.ink)
  G.saveTriple(t, "rf_yinglong", ax, ay, { footprint = { 2, 2 }, grid = { 26, 20 } })
end

-- ============================================================================
-- Build All 15 Northern & West-CBD Flank Landmarks (F01-F15)
-- ============================================================================
build_sinopec_tower()
build_metro_mayors_plaza()
build_fortune_plaza()
build_victory_plaza()
build_taikoo_hui()
build_onelink_walk()
build_the_pinnacle()
build_pearl_river_tower()
build_yuexiu_financial()
build_rf_center()
build_kingold_century()
build_poly_center()
build_banghua_global()
build_agile_center()
build_rf_yinglong()

print("[build_gz_flanks_north] All 15 K3.2 flank landmarks (F01-F15) built successfully.")
