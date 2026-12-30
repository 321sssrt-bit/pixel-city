-- build_gz_terrain.lua — Organic Miniature Terrain Plates for Guangzhou New Central Axis
--
-- Generates the 5 registered 1152x768 paper-diorama plates for `central_axis.json`:
--   * assets/iso/tiles/diorama_ground_day.png    (daylight albedo, 112-color gz_paper.gpl)
--   * assets/iso/tiles/diorama_ground_n.png      (tangent-space normal map, 1:1 alpha parity)
--   * assets/iso/tiles/diorama_river_bed.png     (Pearl River jade-teal bathymetry)
--   * assets/iso/tiles/diorama_river_mask.png    (binary open-water mask for WebGL2 ripples/reflections)
--   * assets/iso/tiles/diorama_island_clip.png   (binary organic top-surface silhouette mask)
--   * aseprite/iso/diorama_canvas.aseprite       (layered master)
--
-- Geometry (single source of truth from gz_lib.lua & central_axis.json):
--   Grid 48x50, Center (23.5, 24.5), Orientation A (+gx = SE/East, +gy = SW/South)
--   Canvas 1152x768, Origin (-608, -368), Anchor (608, 368), CliffH = 22, RiverDrop = 4.

local scriptDir = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
local G = dofile(app.fs.joinPath(scriptDir, "gz_lib.lua"))
local root, C = G.init()

local floor, ceil, abs, sqrt = math.floor, math.ceil, math.abs, math.sqrt
local min, max, sin, cos, exp = math.min, math.max, math.sin, math.cos, math.exp

local W          = G.CANVAS_W   -- 1152
local H          = G.CANVAS_H   -- 768
local CLIFF_H    = G.CLIFF_H    -- 22
local RIVER_DROP = G.RIVER_DROP -- 4
local TRANSP     = G.TRANSPARENT
local MASK_W     = G.MASK_WHITE

local pxDraw    = G.px
local getPx     = G.getPx
local isOpaque  = G.isOpaque
local hash      = G.hash
local vNoise    = G.valueNoise2D
local fbm2D     = G.fbm2D
local packNorm  = G.packNormal
local clamp     = G.clamp
local lerp      = G.lerp

-- Fast inline transforms matching G.canvasToGrid / G.gridToCanvas exactly
local ANCHOR_XM = G.ANCHOR_X - 0.5
local ANCHOR_YM = G.ANCHOR_Y - 0.5
local CX, CY    = G.CENTER_X, G.CENTER_Y

local function pxToGrid(px, py)
  local u = (px - ANCHOR_XM) * 0.0625 -- / 16
  local v = (py - ANCHOR_YM) * 0.125  -- / 8
  return 0.5 * (v + u) + CX, 0.5 * (v - u) + CY
end

local function gridToPx(gx, gy)
  local dx = gx - CX
  local dy = gy - CY
  return ANCHOR_XM + (dx - dy) * 16.0, ANCHOR_YM + (dx + dy) * 8.0
end

-- ============================================================================
-- Smooth SDF Primitives
-- ============================================================================
local function smin(a, b, k)
  local h = max(k - abs(a - b), 0.0) / k
  return min(a, b) - h * h * k * 0.25
end

local function boxSDF(x, y, x0, y0, x1, y1, r)
  r = r or 0.0
  local cx = 0.5 * (x0 + x1)
  local cy = 0.5 * (y0 + y1)
  local hx = max(0.0, 0.5 * (x1 - x0) - r)
  local hy = max(0.0, 0.5 * (y1 - y0) - r)
  local qx = abs(x - cx) - hx
  local qy = abs(y - cy) - hy
  local ox = max(qx, 0.0)
  local oy = max(qy, 0.0)
  return sqrt(ox * ox + oy * oy) + min(max(qx, qy), 0.0) - r
end

local function chamferBoxSDF(x, y, x0, y0, x1, y1, ch)
  local cx = 0.5 * (x0 + x1)
  local cy = 0.5 * (y0 + y1)
  local hx = 0.5 * (x1 - x0)
  local hy = 0.5 * (y1 - y0)
  local ax = abs(x - cx)
  local ay = abs(y - cy)
  local dBox = max(ax - hx, ay - hy)
  local dDiag = (ax + ay - (hx + hy - ch)) * 0.70710678
  return max(dBox, dDiag)
end

local function ellipseSDF(x, y, cx, cy, rx, ry)
  local dx = (x - cx) / rx
  local dy = (y - cy) / ry
  local r = sqrt(dx * dx + dy * dy)
  return (r - 1.0) * min(rx, ry)
end

local function smoothstep(e0, e1, x)
  local t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
  return t * t * (3.0 - 2.0 * t)
end

-- ============================================================================
-- Pearl River S-Bend Shoreline & Islands (Continuous Grid Space)
-- ============================================================================
-- North Bank (Linjiang Ave seawall) & South Bank (Yuejiang W Rd seawall):
--   West reach (gx 1..14): gentle WNW inflow around Ersha Island & GZ Bridge
--   Central reach (gx 14..28): frames Flower City Square, Haixinsha, & Canton Tower
--   East reach (gx 28..46): sweeps gracefully ENE (-gy) past Liede Bridge & Party Pier

local function riverBanks(gx)
  local tWest = smoothstep(14.0, 2.0, gx)
  local tEast = smoothstep(27.0, 45.5, gx)
  local sWave = sin((gx - 18.0) * 0.14) * 0.14

  -- North bank: ~31.55 west -> 31.12 CBD -> 30.48 Liede -> 29.45 East Outflow
  local yN = 31.12 + tWest * 0.42 - tEast * 1.66 + sWave * 0.55

  -- South bank: ~37.25 west -> 37.78 Canton Tower cradle -> 37.22 Liede -> 36.88 East Outflow
  local cradle = exp(-((gx - 21.5) * (gx - 21.5)) / 42.0) * 0.24
  local yS = 37.54 - tWest * 0.28 - tEast * 0.68 + cradle + sWave * 0.45

  return yN, yS
end

-- Ersha Island Eastern Tip (verdant teardrop park jutting east toward Haixin Bridge)
-- Starts at gx=5.7 (right under Guangzhou Bridge) so West cutaway (gx=1.8..5.2) is open water!
local function ershaSDF(gx, gy)
  if gx < 4.8 or gx > 16.2 or gy < 31.2 or gy > 35.4 then return 10.0 end
  local cy = 33.16 + smoothstep(6.0, 15.0, gx) * 0.10
  local t = clamp((gx - 5.65) / (15.05 - 5.65), 0.0, 1.0)
  local halfH = 1.05 * (1.0 - t * t * 0.72) + 0.05 * sin(t * 3.14159)
  local dxW = 5.65 - gx
  local dxE = gx - 15.05
  local dy  = abs(gy - cy) - halfH
  local dRect = max(max(dxW, dxE), dy)
  local dCapW = sqrt((max(5.65 + 0.90 - gx, 0.0))^2 + ((gy - cy) * 0.95)^2) - 0.95
  local dCapE = sqrt((max(gx - 14.0, 0.0) * 0.92)^2 + ((gy - cy) * 1.45)^2) - 0.95
  local d = max(dRect, max(dCapW, dCapE))
  local wob = (vNoise(gx * 0.85 + 2.1, gy * 0.85 + 5.7, 709) - 0.5) * 0.08
  return d + wob
end

-- Haixinsha Island (sleek ship-shaped hull pointed east, nestled inside Pearl River)
-- Center (22, 33.16), length ~8.8 tiles (gx 17.6..26.4), width ~2.2 tiles (gy 32.05..34.25)
local function haixinshaSDF(gx, gy)
  if gx < 16.5 or gx > 27.5 or gy < 31.2 or gy > 35.4 then return 10.0 end
  local cy = 33.16
  local u = gx - 21.8 -- -4.2 stern .. +4.6 pointed bow
  local halfW
  if u >= 0.0 then
    local s = clamp(u / 4.65, 0.0, 1.0)
    halfW = 1.08 * (1.0 - s * s * 0.92)
  else
    local s = clamp(-u / 4.25, 0.0, 1.0)
    halfW = 1.08 * (1.0 - s * s * s * 0.56)
  end
  local dx = max(-u - 4.20, u - 4.60)
  local dy = abs(gy - cy) - halfW
  local ox, oy = max(dx, 0.0), max(dy, 0.0)
  return sqrt(ox * ox + oy * oy) + min(max(dx, dy), 0.0)
end

-- River Channel SDF: negative inside OPEN water (excluding Ersha & Haixinsha islands!)
local function riverQuery(gx, gy)
  local yN, yS = riverBanks(gx)
  -- Suppress bank wobble cleanly right at West & East cutaway water slices so lips stay razor-clean!
  local wobGate = smoothstep(5.2, 7.2, gx) * (1.0 - smoothstep(43.2, 44.8, gx))
  local wobN = (vNoise(gx * 0.55 + 1.4, 3.1, 719) - 0.5) * 0.12 * wobGate
  local wobS = (vNoise(gx * 0.55 + 7.2, 8.9, 727) - 0.5) * 0.12 * wobGate
  yN = yN + wobN
  yS = yS + wobS

  local dN = yN - gy -- negative below north bank
  local dS = gy - yS -- negative above south bank
  local dChannel = max(dN, dS)

  if dChannel >= 0.6 then
    return dChannel, 0.0, (abs(dN) < abs(dS)) and -1 or 1
  end

  local dErsha = -ershaSDF(gx, gy)
  local dHxs   = -haixinshaSDF(gx, gy)
  local sdf = max(dChannel, max(dErsha, dHxs))

  local channelHalfW = max(1.0, 0.5 * (yS - yN))
  local distToAnyBank = max(0.0, -sdf)
  local depthNorm = clamp(distToAnyBank / (channelHalfW * 0.54), 0.0, 1.0)
  if gy < 32.3 and gx > 16.5 and gx < 27.0 then
    depthNorm = depthNorm * 0.62
  end

  local bankSide = (abs(dN) < abs(dS)) and -1 or 1
  return sdf, depthNorm, bankSide
end

-- ============================================================================
-- Organic Cutout Silhouette: "The Blooming Axis & River S-Bend" (48x50)
-- ============================================================================
-- Clean, architectural, gallery-grade organic silhouette (NOT a rigid square!):
--   * Chamfered Tianhe North Crown (East Station Waterfall & CITIC Plaza)
--   * Rounded Tianhe Sports Center emerald park bulge
--   * Stepped Tianhe Retail & Zhujiang New Town CBD terraces (zero awkward pinches)
--   * Sweeping 44-tile Pearl River S-bend wings with full West SW & East SE water cutaways
--   * Graceful tapered Canton Tower & Art Museum Kapok south promontory
local function islandSDF(gx, gy)
  -- 1. North Crown (East Station Waterfall & CITIC Plaza)
  local dNorth = chamferBoxSDF(gx, gy, 17.5, 0.85, 26.5, 7.6, 1.6)

  -- 2. Tianhe Sports Center Emerald Bulge (rounded park lobe seamlessly joining North & Retail)
  local dSports = ellipseSDF(gx, gy, 22.0, 10.1, 6.25, 3.95)

  -- 3. Tianhe Retail Terrace (Teemall W — Parc Central — Grandview Mall E)
  local dRetail = chamferBoxSDF(gx, gy, 12.6, 12.8, 31.8, 17.6, 1.1)
  local dRetailNeck = boxSDF(gx, gy, 13.6, 16.2, 30.6, 19.6, 0.85)

  -- 4. Zhujiang New Town CBD Core (clean stepped architectural terraces)
  local dCbdMain  = chamferBoxSDF(gx, gy, 11.4, 18.7, 32.8, 25.8, 0.95)
  local dCbdTerrW = boxSDF(gx, gy, 10.7, 20.6, 13.0, 24.6, 0.45)
  local dCbdTerrE = boxSDF(gx, gy, 31.2, 20.8, 33.5, 24.9, 0.45)
  local dCultural = chamferBoxSDF(gx, gy, 12.5, 24.8, 31.8, 31.5, 0.90)

  -- 5. Sweeping Pearl River S-Bend Wing (West inflow gx=1.8 -> East outflow gx=45.2)
  local yN, yS = riverBanks(gx)

  -- North bank margin:
  --   West of gx=4.9: pure open river edge (zero stray land slivers!)
  --   gx 4.9..12.8: clean Guangzhou Bridge north landing + Linjiang West riverside terrace
  --   gx 31.2..45.2: Liede Bridge north landing + lush Linjiang East riverside parkway (~1.25 tiles)
  local northMargin
  if gx < 4.9 then
    northMargin = -0.10
  elseif gx < 6.0 then
    northMargin = lerp(-0.10, 1.10, smoothstep(4.9, 5.85, gx))
  elseif gx < 12.8 then
    northMargin = 1.10
  elseif gx > 31.2 then
    local liedePad = 1.65 * (1.0 - smoothstep(35.8, 38.5, gx))
    northMargin = max(1.18, liedePad)
  else
    northMargin = 0.85
  end

  -- South bank margin:
  --   West water mouth (gx 1.8..5.15): ends slightly INSIDE yS (-0.12) so the entire ~52px SW front cliff
  --   is guaranteed 100% sunlit translucent Pearl River water cross-section!
  --   gx 5.15..30.0: Yuejiang West Rd embankment (yS + 1.85)
  --   gx 30.0..45.2: Haizhu Tramway greenway + Party Pier brick/timber waterfront (yS + 2.35..2.65)
  local southMargin
  if gx < 5.15 then
    southMargin = -0.12
  elseif gx < 6.05 then
    southMargin = lerp(-0.12, 1.85, smoothstep(5.15, 5.95, gx))
  elseif gx < 30.0 then
    southMargin = 1.85
  else
    local pierPad = 0.65 * smoothstep(34.8, 37.8, gx) * (1.0 - smoothstep(43.4, 45.1, gx))
    southMargin = 2.08 + pierPad
  end

  local dRiverBandY = max((yN - northMargin) - gy, gy - (yS + southMargin))
  local dRiverBandX = max(1.85 - gx, gx - 45.15)
  local dRiverWing
  if dRiverBandX > 0.0 and dRiverBandY > 0.0 then
    dRiverWing = sqrt(dRiverBandX * dRiverBandX + dRiverBandY * dRiverBandY)
  else
    dRiverWing = max(dRiverBandX, dRiverBandY)
  end

  -- Compose upper axis with smooth, generous architectural fillets (zero skinny pinches!)
  local dNorthBody = smin(dNorth, dSports, 1.65)
  dNorthBody = smin(dNorthBody, dRetail, 1.45)
  dNorthBody = smin(dNorthBody, dRetailNeck, 1.10)

  local dCbd = smin(dCbdMain, min(dCbdTerrW, dCbdTerrE), 0.35)
  dCbd = smin(dCbd, dCultural, 1.15)

  local dUpper = smin(dNorthBody, dCbd, 1.10)
  local dWithRiver = smin(dUpper, dRiverWing, 1.25)

  -- 6. South Pendant (Canton Tower & Guangzhou Museum of Art Promontory)
  local dCanton   = boxSDF(gx, gy, 15.8, 38.0, 28.4, 43.3, 1.95)
  local dArtTerr  = boxSDF(gx, gy, 18.8, 42.4, 27.0, 47.2, 2.40)
  local dSouthTip = ellipseSDF(gx, gy, 22.9, 46.8, 3.35, 1.80)

  local dSouth = smin(dCanton, dArtTerr, 1.45)
  dSouth = smin(dSouth, dSouthTip, 1.15)

  local d = smin(dWithRiver, dSouth, 1.45)

  -- Crisp architectural cutaway planes at West inflow (gx=1.85) & East outflow (gx=45.15)
  d = max(d, 1.85 - gx)
  d = max(d, gx - 45.15)
  -- Guarantee crisp pure-water edges at West water mouth (gx < 5.15)
  if gx < 5.15 then
    d = max(d, (yN + 0.06) - gy)
    d = max(d, gy - (yS - 0.08))
  end

  return d
end

-- Analytic smooth outward normal of islandSDF projected into screen X (-1 = SW sunlit, +1 = SE shaded)
local function islandScreenNormalX(gx, gy)
  local eps = 0.14
  local dIdx = islandSDF(gx + eps, gy) - islandSDF(gx - eps, gy)
  local dIdy = islandSDF(gx, gy + eps) - islandSDF(gx, gy - eps)
  -- Orientation A: +gx goes (+16, +8), +gy goes (-16, +8)
  -- So screen-space outward vector ~ (dIdx - dIdy, 0.5 * (dIdx + dIdy))
  local sx = dIdx - dIdy
  local sy = (dIdx + dIdy) * 0.5
  local len = sqrt(sx * sx + sy * sy)
  if len < 1e-5 then return 0.0 end
  return sx / len
end

-- ============================================================================
-- Landmark Footprints (subtle ground-contact AO & keeping baked trees clear)
-- ============================================================================
-- { gx, gy, halfW, halfH, treePad }
local LANDMARKS = {
  { 22.0,  2.0, 2.0, 0.6, 0.30 }, -- east_station_waterfall
  { 22.0,  5.0, 2.5, 1.1, 0.35 }, -- citic_plaza
  { 22.0, 10.0, 3.0, 2.5, 0.25 }, -- tianhe_sports_center
  { 22.0, 15.0, 2.0, 1.5, 0.25 }, -- parc_central
  { 15.0, 15.0, 1.6, 1.6, 0.30 }, -- teemall
  { 29.0, 15.0, 2.1, 1.6, 0.30 }, -- grandview_mall
  { 19.0, 23.0, 1.6, 1.6, 0.30 }, -- gz_ifc_west
  { 25.0, 23.0, 1.6, 1.6, 0.30 }, -- ctf_east_tower
  { 14.0, 23.0, 1.6, 2.1, 0.30 }, -- cbd_west_cluster
  { 30.0, 23.0, 1.6, 2.1, 0.30 }, -- cbd_east_cluster
  { 17.0, 27.0, 1.6, 1.1, 0.30 }, -- childrens_palace
  { 26.0, 27.0, 1.6, 1.1, 0.30 }, -- gz_library
  { 18.0, 29.0, 2.0, 1.5, 0.30 }, -- gz_opera_house
  { 26.0, 29.0, 2.0, 1.5, 0.30 }, -- gd_museum
  { 22.0, 33.0, 4.0, 1.5, 0.30 }, -- haixinsha
  {  6.0, 35.0, 1.2, 3.2, 0.35 }, -- gz_bridge
  { 17.0, 36.0, 2.5, 2.5, 0.35 }, -- haixin_bridge
  { 34.0, 34.0, 1.7, 3.7, 0.35 }, -- liede_bridge
  { 22.0, 41.0, 1.7, 1.7, 0.45 }, -- canton_tower
  { 23.0, 45.0, 2.1, 1.6, 0.40 }, -- gz_art_museum
  { 40.0, 38.0, 2.6, 1.1, 0.35 }, -- party_pier
}

local function landmarkContactAO(gx, gy)
  local best = 0.0
  for i = 1, #LANDMARKS do
    local b = LANDMARKS[i]
    local dx = abs(gx - (b[1] + 0.10)) - b[3]
    local dy = abs(gy - (b[2] + 0.08)) - b[4]
    local d = max(dx, dy)
    if d < 0.42 then
      local w = clamp(1.0 - (d + 0.10) / 0.52, 0.0, 1.0) * 0.42
      if w > best then best = w end
    end
  end
  return best
end

local function isBlockedByLandmark(gx, gy)
  for i = 1, #LANDMARKS do
    local b = LANDMARKS[i]
    if abs(gx - b[1]) <= b[3] + b[5] and abs(gy - b[2]) <= b[4] + b[5] then
      return true
    end
  end
  return false
end

-- ============================================================================
-- Road Grid, Tramway, Plazas, Reflecting Pools & Green Spine Classification
-- ============================================================================
-- Returns: 0=none, 1=asphalt, 2=centerline_dash, 3=sidewalk, 4=crosswalk, 5=tram_grass, 6=tram_rail
local function roadQuery(gx, gy)
  local yN, yS = riverBanks(gx)

  -- Linjiang Ave shifted slightly north of the riverside green parkway & promenade
  local linjiangY = yN - 0.68
  local yuejiangY = yS + 1.08
  local tramY     = yS + 0.52 -- Haizhu Tram (THZ1) grass track (gy ~ 38.0..38.2)

  -- Haizhu Tramway emerald grass track + twin steel rails (gx 24.4..44.6)
  if gx >= 24.4 and gx <= 44.6 then
    local dTram = abs(gy - tramY)
    if dTram < 0.30 then
      if abs(dTram - 0.12) < 0.042 then
        return 6
      end
      return 5
    end
  end

  local ewHit, ewDash, ewWalk = 0, false, false

  -- 1. Linhe Middle Rd
  if gx >= 17.6 and gx <= 26.4 then
    local d = abs(gy - 3.15)
    if d < 0.26 then ewHit = 1; ewDash = (d < 0.042)
    elseif d < 0.42 then ewWalk = true end
  end
  -- 2. Tianhe North Rd
  if gx >= 17.4 and gx <= 26.6 then
    local d = abs(gy - 6.45)
    if d < 0.32 then ewHit = 1; ewDash = (d < 0.044)
    elseif d < 0.50 then ewWalk = true end
  end
  -- 3. Tianhe Road
  if gx >= 12.6 and gx <= 31.8 then
    local d = abs(gy - 13.05)
    if d < 0.42 then ewHit = 1; ewDash = (d < 0.048)
    elseif d < 0.64 then ewWalk = true end
  end
  -- 4. Huangpu Avenue
  if gx >= 11.4 and gx <= 32.8 then
    local d = abs(gy - 19.05)
    if d < 0.48 then ewHit = 1; ewDash = (d < 0.050)
    elseif d < 0.72 then ewWalk = true end
  end
  -- 5. Huacheng Avenue (clean pedestrian bridge/crossing across Flower City Square green spine!)
  if gx >= 11.6 and gx <= 32.6 then
    local d = abs(gy - 25.45)
    if d < 0.36 then ewHit = 1; ewDash = (d < 0.044)
    elseif d < 0.54 then ewWalk = true end
  end
  -- 6. Linjiang Avenue (sweeping along North Pearl River bank!)
  if gx >= 6.2 and gx <= 45.0 then
    local d = abs(gy - linjiangY)
    if d < 0.32 then ewHit = 1; ewDash = (d < 0.044)
    elseif d < 0.52 then ewWalk = true end
  end
  -- 7. Yuejiang West Road (south embankment avenue from GZ Bridge past Canton Tower to Party Pier)
  if gx >= 5.6 and gx <= 44.8 then
    local d = abs(gy - yuejiangY)
    if d < 0.32 then ewHit = 1; ewDash = (d < 0.044)
    elseif d < 0.52 then ewWalk = true end
  end

  local nsHit, nsDash, nsWalk = 0, false, false

  -- Zhujiang West Road (gx ~ 16.65)
  if gy >= 13.0 and gy <= yN - 0.62 then
    local d = abs(gx - 16.65)
    if d < 0.30 then nsHit = 1; nsDash = (d < 0.042)
    elseif d < 0.48 then nsWalk = true end
  end
  -- Zhujiang East Road (gx ~ 27.65)
  if gy >= 13.0 and gy <= yN - 0.62 then
    local d = abs(gx - 27.65)
    if d < 0.30 then nsHit = 1; nsDash = (d < 0.042)
    elseif d < 0.48 then nsWalk = true end
  end
  -- Flower City Square outer flanking avenues (gx ~ 20.30 & 23.70, giving wide 3.4-tile green spine!)
  if gy >= 19.0 and gy <= yN - 0.62 then
    local d = min(abs(gx - 20.30), abs(gx - 23.70))
    if d < 0.22 then nsHit = 1; nsDash = (d < 0.036)
    elseif d < 0.38 then nsWalk = true end
  end
  -- Guangzhou Ave approach (gx ~ 6.0)
  if (gy >= 30.2 and gy <= 31.6) or (gy >= 37.3 and gy <= 39.2) then
    local d = abs(gx - 6.0)
    if d < 0.36 then nsHit = 1; nsDash = (d < 0.044)
    elseif d < 0.52 then nsWalk = true end
  end
  -- Liede Ave approach (gx ~ 34.0)
  if (gy >= 28.8 and gy <= yN + 0.1) or (gy >= yS - 0.1 and gy <= 39.6) then
    local d = abs(gx - 34.0)
    if d < 0.40 then nsHit = 1; nsDash = (d < 0.048)
    elseif d < 0.56 then nsWalk = true end
  end
  -- Canton Tower flanking boulevards (gx ~ 19.1 & 25.1)
  if gy >= yS + 1.0 and gy <= 43.2 then
    local d = min(abs(gx - 19.1), abs(gx - 25.1))
    if d < 0.22 then nsHit = 1
    elseif d < 0.36 then nsWalk = true end
  end

  if ewHit == 1 and nsHit == 1 then
    return 1
  end
  if ewHit == 1 then
    if nsWalk and (floor(gy * 10.0) % 2 == 0) then return 4 end
    if ewDash and (floor(gx * 2.2) % 2 == 0) then return 2 end
    return 1
  end
  if nsHit == 1 then
    if ewWalk and (floor(gx * 10.0) % 2 == 0) then return 4 end
    if nsDash and (floor(gy * 2.2) % 2 == 0) then return 2 end
    return 1
  end
  if ewWalk or nsWalk then
    return 3
  end
  return 0
end

-- Reflecting pools: East Station Waterfall basin, Flower City Square stepped pools, Art Museum Kapok Pool
-- Returns: 0=none, 1=pool_water, 2=pool_rim
local function reflectingPoolQuery(gx, gy)
  -- 1. East Station Waterfall cascade basin
  local dW = boxSDF(gx, gy, 20.1, 1.45, 23.9, 2.55, 0.25)
  if dW < 0.0 then return 1 elseif dW < 0.16 then return 2 end

  -- 2. Flower City Square 3 rhythmic axial reflecting pools (slim & elegant down gx=22.0)
  local dF1 = boxSDF(gx, gy, 21.52, 20.30, 22.48, 21.75, 0.20)
  local dF2 = boxSDF(gx, gy, 21.52, 23.15, 22.48, 24.55, 0.20)
  local dF3 = boxSDF(gx, gy, 21.45, 26.85, 22.55, 28.65, 0.24)
  local dF = min(dF1, min(dF2, dF3))
  if dF < 0.0 then return 1 elseif dF < 0.14 then return 2 end

  -- 3. Guangzhou Museum of Art New Hall ("Kapok Flower in Water") scalloped reflecting basin
  local dArt = ellipseSDF(gx, gy, 23.0, 45.05, 2.85, 1.85)
  if dArt < 0.0 then return 1 elseif dArt < 0.20 then return 2 end

  return 0
end

-- Civic zone classification for solid land:
--   "park"      -> lush subtropical emerald grass & botanical meadows
--   "plaza"     -> pale granite architectural square
--   "pier"      -> warm red-brick & timber riverfront deck (Party Pier)
--   "promenade" -> pale dressed limestone Pearl River promenade
--   "haixinsha" -> sculpted ship-deck concrete & blue-tinted amphitheater terrace
--   "urban"     -> warm Lingnan city-block paving
local function landZone(gx, gy)
  local yN, yS = riverBanks(gx)

  -- Ersha Island: lush verdant subtropical park with crisp stone seawall rim
  local dErsha = ershaSDF(gx, gy)
  if dErsha < 0.0 then
    if dErsha > -0.20 then return "promenade" end
    return "park"
  end

  -- Haixinsha Island: sculpted ship-hull promenade + turquoise-slate stage hint + green bow tip
  local dHxs = haixinshaSDF(gx, gy)
  if dHxs < 0.0 then
    if dHxs > -0.24 then return "promenade" end
    if gx > 24.6 then return "park" end -- verdant bow garden tip
    return "haixinsha"
  end

  -- Party Pier waterfront timber & brick terrace (East south bank)
  if gx >= 37.0 and gx <= 43.5 and gy >= yS and gy <= yS + 2.45 then
    if gy <= yS + 0.30 then return "promenade" end
    return "pier"
  end

  -- Riverfront granite promenades (both North & South banks!)
  if (gy >= yN - 0.28 and gy <= yN + 0.15) or (gy >= yS - 0.15 and gy <= yS + 0.30) then
    return "promenade"
  end

  -- Continuous lush riverside linear parkways (Linjiang Park north & Yuejiang green strip south!)
  if (gx >= 6.2 and gx <= 45.0 and gy >= yN - 0.48 and gy < yN - 0.28) then
    return "park"
  end
  if (gx >= 6.2 and gx <= 24.5 and gy > yS + 0.30 and gy <= yS + 0.72) then
    return "park"
  end
  -- North bank lush green ribbon east of Liede Bridge (gx 35.5..45.0)
  if gx >= 35.5 and gx <= 45.0 and gy < yN - 0.92 then
    return "park"
  end

  -- North Crown green park flank around East Station Waterfall
  if gy < 3.0 then
    if abs(gx - 22.0) < 2.4 then return "plaza" end
    return "park"
  end

  -- Tianhe Sports Center emerald park (gy 6.8..12.6)
  if gy >= 6.8 and gy <= 12.6 then
    local dOval = ellipseSDF(gx, gy, 22.0, 10.0, 3.35, 2.55)
    if dOval < 0.0 and dOval > -0.42 then return "plaza" end
    return "park"
  end

  -- Parc Central sunken green garden (gy 13.4..16.9, gx 19.6..24.4)
  if gy >= 13.4 and gy <= 16.9 and gx >= 19.6 and gx <= 24.4 then
    if abs(gx - 22.0) < 0.38 or abs(gy - 15.1) < 0.30 then return "plaza" end
    return "park"
  end

  -- Tianhe South central green link (gy 16.9..18.6, gx 20.5..23.5)
  if gy >= 16.9 and gy <= 18.6 and gx >= 20.5 and gx <= 23.5 then
    return "park"
  end

  -- Flower City Square iconic continuous green-and-granite spine (gy 19.5..30.2, gx 20.5..23.5)
  -- Lush emerald banyan/kapok garden strips on BOTH flanks, crisp terraced stone walkways down the core!
  if gy >= 19.5 and gy <= 30.2 and gx >= 20.55 and gx <= 23.45 then
    local inCoreWalk = (abs(gx - 22.0) < 0.56)
      or (abs(gx - 22.0) < 0.92 and (gy >= 21.85 and gy <= 23.05))
      or (abs(gx - 22.0) < 0.92 and (gy >= 24.75 and gy <= 26.65))
      or (abs(gx - 22.0) < 1.05 and (gy >= 28.85 and gy <= 30.10))
    return inCoreWalk and "plaza" or "park"
  end

  -- Canton Tower forecourt & South Art Promontory
  if gy >= yS + 1.35 then
    local dTowerPlaza = ellipseSDF(gx, gy, 22.0, 41.0, 2.65, 2.15)
    if dTowerPlaza < 0.0 then return "plaza" end
    local dArtPlaza = ellipseSDF(gx, gy, 23.0, 45.05, 3.45, 2.35)
    if dArtPlaza < 0.0 then return "plaza" end
    if gy >= 42.3 or abs(gx - 22.0) > 4.0 or gy <= yS + 2.05 then
      return "park"
    end
    return "urban"
  end

  -- Cultural cluster stone plazas framing Children's Palace, Library, Opera House & GD Museum
  if gy >= 25.9 and gy <= 30.1 and ((gx >= 16.9 and gx <= 20.0) or (gx >= 24.0 and gx <= 27.3)) then
    return "plaza"
  end

  return "urban"
end

-- ============================================================================
-- Surface Material Shaders (Color + Tangent-Space Micro-Normals)
-- ============================================================================
local function parkMeadowMat(gx, gy, aoVal, riverDist)
  local qx = floor((gx - gy) * 6.0) * 0.1667
  local qy = floor((gx + gy) * 3.0) * 0.3333
  local nMacro = fbm2D(qx * 0.22 + 1.7, qy * 0.22 + 5.3, 311)
  local nMid   = fbm2D(gx * 0.85 + 8.1, gy * 0.85 + 2.9, 419)
  local micro  = (hash(floor(gx * 8.0), floor(gy * 8.0), 523) % 100) * 0.01

  local damp = (riverDist < 0.85) and (0.14 * (1.0 - riverDist / 0.85)) or 0.0
  local tone = nMacro * 0.56 + nMid * 0.32 + micro * 0.12 - damp - aoVal * 0.44
  local bx = floor(gx * 16.0) % 2
  local by = floor(gy * 16.0) % 2
  local bayer = ((bx * 2 + by) - 1.5) * 0.018
  local v = tone + bayer

  local col
  if v > 0.63 then
    col = C.grass_tip
  elseif v > 0.45 then
    col = C.grass_sun
  elseif v > 0.27 then
    col = C.grass_mid
  elseif v > 0.13 then
    col = C.grass_shade
  else
    col = C.grass_ao
  end

  local nx = (nMid - 0.5) * 0.16
  local ny = 0.78 + (nMacro - 0.5) * 0.08
  return col, packNorm(nx, ny, 0.62)
end

local function granitePlazaMat(gx, gy, aoVal, isPromenade)
  local tileS = isPromenade and 3.6 or 4.8
  local u = gx * 16.0
  local v = gy * 16.0
  local row = floor(u / tileS)
  local rF  = (u / tileS) - row
  local shift = (row % 2) * (tileS * 0.5)
  local colIdx = floor((v + shift) / tileS)
  local cF  = ((v + shift) / tileS) - colIdx
  local h = hash(row * 17 + colIdx * 31, colIdx * 13 + row * 7, isPromenade and 907 or 919) % 100

  local mortar = isPromenade and 0.14 or 0.11
  if rF < mortar or cF < mortar then
    local col = (aoVal > 0.22) and C.stone_mortar or C.stone_shade
    return col, packNorm(0.0, 0.68, 0.73)
  end

  local nx = (cF - 0.5) * 0.22
  local ny = 0.78 - (rF - 0.5) * 0.16
  local col
  if aoVal > 0.28 then
    col = (h < 45) and C.stone_shade or C.stone_mid
  elseif rF < mortar + 0.18 and cF < 0.78 then
    col = (h < 55) and C.stone_crown or C.stone_sun
    nx = nx - 0.10
  elseif h < 34 then
    col = C.stone_sun
  elseif h < 80 then
    col = C.stone_light
  else
    col = C.stone_mid
  end
  return col, packNorm(nx, ny, 0.62)
end

local function haixinshaDeckMat(gx, gy, aoVal)
  -- Iconic concrete ship deck + subtle sunken turquoise-water stage at center-east!
  local dStage = ellipseSDF(gx, gy, 22.8, 33.2, 1.35, 0.55)
  if dStage < 0.0 then
    local n = vNoise(gx * 2.4, gy * 2.4, 937)
    return (n > 0.55) and C.water_sun or C.pearl_jade_mid, G.NORM_TOP
  end
  -- Subtle stepped amphitheater arc lines on west deck
  local dx, dy = gx - 20.6, (gy - 33.16) * 1.4
  local r = sqrt(dx * dx + dy * dy)
  if gx < 21.6 and r > 0.55 and r < 1.85 and (floor(r * 5.0) % 2 == 0) then
    return C.glass_tint, packNorm(-0.10, 0.80, 0.59)
  end
  return granitePlazaMat(gx, gy, aoVal, false)
end

local function urbanBlockMat(gx, gy, aoVal)
  local bx = floor(gx * 0.75)
  local by = floor(gy * 0.75)
  local blockH = hash(bx * 23, by * 41, 953) % 100
  local nSub = fbm2D(gx * 1.3 + 4.1, gy * 1.3 + 9.2, 967)
  local u = (gx * 16.0) % 5.0
  local v = (gy * 16.0) % 5.0

  if u < 0.52 or v < 0.52 then
    return (aoVal > 0.2) and C.stone_mortar or C.stone_shade, packNorm(0.0, 0.70, 0.71)
  end

  local fx = (gx * 0.75) - bx
  local fy = (gy * 0.75) - by
  if aoVal < 0.05 and blockH < 18 and fx > 0.28 and fx < 0.72 and fy > 0.28 and fy < 0.72 then
    return (nSub > 0.52) and C.grass_mid or C.grass_shade, G.NORM_TOP
  end

  local col
  if aoVal > 0.24 then
    col = (nSub > 0.50) and C.stone_mid or C.stone_shade
  elseif blockH < 42 then
    col = (nSub > 0.55) and C.plaster_mid or C.stone_light
  elseif blockH < 78 then
    col = (nSub > 0.52) and C.stone_light or C.stone_mid
  else
    col = (nSub > 0.56) and C.stone_sun or C.plaster_mid
  end
  return col, packNorm((nSub - 0.5) * 0.14, 0.78, 0.62)
end

local function partyPierMat(gx, gy, aoVal)
  local plank = floor(gy * 12.0) % 3
  local h = hash(floor(gx * 8.0), floor(gy * 12.0), 991) % 100
  local col
  if gy < 37.9 then
    if plank == 0 then col = C.timber_mid
    elseif h < 35 then col = C.ochre_mid
    else col = C.timber_warm end
  else
    if (floor(gx * 10.0) + floor(gy * 10.0)) % 4 == 0 then
      col = C.terra_shade
    else
      col = (h < 45) and C.brick_warm or C.canyon_mid
    end
  end
  if aoVal > 0.25 then col = C.timber_dark end
  return col, packNorm(0.0, 0.76, 0.65)
end

local function roadMat(roadKind, gx, gy, aoVal)
  if roadKind == 5 then
    local n = fbm2D(gx * 2.2, gy * 2.2, 1013)
    local col = (n > 0.55) and C.crop_bright or ((n > 0.28) and C.grass_mid or C.crop_deep)
    return col, G.NORM_TOP
  elseif roadKind == 6 then
    return C.opera_silver, packNorm(-0.12, 0.84, 0.53)
  elseif roadKind == 3 then
    local tile = floor((gx + gy) * 6.0) % 2
    local col = (aoVal > 0.25) and C.stone_mid or ((tile == 0) and C.stone_sun or C.stone_light)
    return col, packNorm(-0.06, 0.80, 0.60)
  elseif roadKind == 2 or roadKind == 4 then
    return C.stone_crown, G.NORM_TOP
  else
    -- Refined paper-diorama warm charcoal-slate avenue asphalt (softer than harsh black!)
    local g = hash(floor(gx * 14.0), floor(gy * 14.0), 1031) % 100
    local col
    if aoVal > 0.26 then
      col = C.opera_charcoal
    elseif g < 16 then
      col = C.opera_charcoal
    elseif g < 80 then
      col = C.steel_dark
    else
      col = C.steel_mid
    end
    return col, packNorm(0.0, 0.78, 0.62)
  end
end

local function poolMat(poolKind, gx, gy)
  if poolKind == 2 then
    return C.stone_crown, packNorm(-0.12, 0.82, 0.56)
  end
  -- Serene glassy shallow turquoise pool with soft organic shimmer (no polka-dot artifacts!)
  local n1 = fbm2D(gx * 0.9 + 1.3, gy * 0.9 + 4.7, 1061)
  local n2 = vNoise(gx * 2.2 + 5.1, gy * 1.4 + 2.3, 1069)
  local v = n1 * 0.68 + n2 * 0.32
  local col
  if v > 0.74 then col = C.water_foam
  elseif v > 0.50 then col = C.water_bright
  elseif v > 0.28 then col = C.water_sun
  else col = C.pearl_jade_mid end
  return col, G.NORM_TOP
end

local function riverBedMat(px, py, gx, gy, depthNorm)
  -- Smooth, painterly Pearl River jade-teal bathymetry (no diagonal hatch noise!)
  local bedN = fbm2D(gx * 0.65 + 2.4, gy * 0.65 + 6.1, 607)
  local fine = vNoise(gx * 1.8 + 8.3, gy * 1.8 + 1.9, 619)
  local flow = sin((gy - 34.5) * 1.3 + bedN * 2.0) * 0.05
  local dVal = depthNorm + (bedN - 0.5) * 0.20 + (fine - 0.5) * 0.08 + flow

  if dVal < 0.14 then
    return (bedN > 0.52) and C.delta_sand or C.delta_shade
  elseif dVal < 0.27 then
    return (fine > 0.56) and C.water_bright or C.pearl_jade_mid
  elseif dVal < 0.52 then
    return (bedN > 0.50) and C.water_sun or C.pearl_jade_mid
  elseif dVal < 0.76 then
    return (fine > 0.52) and C.water_mid or C.pearl_jade_deep
  else
    return (bedN > 0.46) and C.pearl_jade_deep or C.water_deep
  end
end

-- ============================================================================
-- Allocate 5-Layer Registered Terrain Sprite (1152 x 768)
-- ============================================================================
local spr = Sprite(W, H, ColorMode.RGB)
if G.GPL_PATH then spr:loadPalette(G.GPL_PATH) end

local function makeLayer(idx, name, visible)
  local layer = (idx == 1) and spr.layers[1] or spr:newLayer()
  layer.name = name
  layer.isVisible = visible
  local cel = layer:cel(1) or spr:newCel(layer, 1)
  cel.image:clear(TRANSP)
  return cel.image
end

local bedImg  = makeLayer(1, "river_bed",     true)
local gndImg  = makeLayer(2, "ground_day",    true)
local rMask   = makeLayer(3, "river_mask",    false)
local iClip   = makeLayer(4, "island_clip",   false)
local normImg = makeLayer(5, "ground_normal", false)

-- Fast pixel classification buffers for Pass 2 & Pass 3 (1 = land, 2 = back_bank, 3 = open_water)
local cellType = {}
local topPark  = {}

local SCAN_X0, SCAN_X1 = 30, 1060
local SCAN_Y0, SCAN_Y1 = 120, 710

-- ============================================================================
-- PASS 1: Organic Top Surface, Pearl River S-Bend, Banks, Plazas & Roads
-- ============================================================================
for py = SCAN_Y0, SCAN_Y1 do
  local rowOff = py * W
  for px = SCAN_X0, SCAN_X1 do
    local gx, gy = pxToGrid(px, py)
    local isl = islandSDF(gx, gy)
    if isl <= 0.0 then
      local idx = rowOff + px
      pxDraw(iClip, px, py, MASK_W)

      local rSdf, depthNorm = riverQuery(gx, gy)
      local gxUp, gyUp = pxToGrid(px, py - RIVER_DROP)
      local rSdfUp, depthUp = riverQuery(gxUp, gyUp)
      local islUp = islandSDF(gxUp, gyUp)

      local isOpenWater = (rSdf < 0.0) and (rSdfUp < 0.0 or islUp > 0.0)
      local isBackBank  = (rSdf < 0.0) and (not isOpenWater)

      -- Paint river_bed across open water + generous margin under embankments
      if rSdf < 0.34 or rSdfUp < 0.34 then
        pxDraw(bedImg, px, py, riverBedMat(px, py, gx, gy, max(depthNorm, depthUp)))
      end

      if isOpenWater then
        cellType[idx] = 3
        pxDraw(rMask, px, py, MASK_W)
        pxDraw(gndImg, px, py, TRANSP)
        pxDraw(normImg, px, py, TRANSP)

      elseif isBackBank then
        -- Crisp 4px dressed Pearl River granite seawall dropping to recessed waterline!
        cellType[idx] = 2
        local bankDy = 0
        for k = 1, RIVER_DROP do
          local gkx, gky = pxToGrid(px, py - k)
          if riverQuery(gkx, gky) < 0.0 then
            bankDy = k
          else
            break
          end
        end
        local bHash = hash(floor(px * 0.5), py, 641) % 100
        local isJoint = ((px + bankDy * 3) % 8 == 0)
        local col, nCol
        if bankDy == 0 then
          col = (bHash < 48) and C.stone_crown or C.stone_sun
          nCol = packNorm(-0.22, 0.65, 0.73)
        elseif bankDy <= 2 then
          col = isJoint and C.stone_mortar or ((bHash < 44) and C.stone_light or C.stone_mid)
          nCol = packNorm(-0.48, 0.14, 0.86)
        elseif bankDy == 3 then
          col = isJoint and C.ink_sepia or C.stone_shade
          nCol = packNorm(-0.50, 0.04, 0.86)
        else
          col = (bHash < 28) and C.jungle_shade or C.stone_mortar
          nCol = packNorm(-0.48, -0.08, 0.87)
        end
        pxDraw(gndImg, px, py, col)
        pxDraw(normImg, px, py, nCol)

      else
        cellType[idx] = 1
        local aoVal = landmarkContactAO(gx, gy)
        local poolKind = reflectingPoolQuery(gx, gy)
        local roadKind = (poolKind == 0) and roadQuery(gx, gy) or 0
        local col, nCol

        if poolKind > 0 then
          col, nCol = poolMat(poolKind, gx, gy)
        elseif roadKind > 0 then
          col, nCol = roadMat(roadKind, gx, gy, aoVal)
          if roadKind == 5 then topPark[idx] = true end
        else
          local zone = landZone(gx, gy)
          if zone == "park" then
            topPark[idx] = true
            col, nCol = parkMeadowMat(gx, gy, aoVal, max(0.0, rSdf))
          elseif zone == "plaza" then
            col, nCol = granitePlazaMat(gx, gy, aoVal, false)
          elseif zone == "promenade" then
            col, nCol = granitePlazaMat(gx, gy, aoVal, true)
          elseif zone == "haixinsha" then
            col, nCol = haixinshaDeckMat(gx, gy, aoVal)
          elseif zone == "pier" then
            col, nCol = partyPierMat(gx, gy, aoVal)
          else
            col, nCol = urbanBlockMat(gx, gy, aoVal)
          end
        end

        -- Crisp limestone coping rim right along foreground waterfront edges
        if rSdf > 0.0 and rSdf < 0.11 then
          col = (hash(floor(px * 0.5), py, 877) % 100 < 55) and C.stone_sun or C.stone_light
          nCol = packNorm(-0.14, 0.72, 0.68)
        end

        pxDraw(gndImg, px, py, col)
        pxDraw(normImg, px, py, nCol)
      end
    end
  end
end

-- ============================================================================
-- PASS 2: Sculptural 22px Organic Cutaway Paper-Diorama Rim + Water Slices
-- ============================================================================
-- Uses smooth analytic outward normal `islandScreenNormalX(gx, gy)` for buttery-smooth
-- Day/Dusk/Night wall shading with zero stair-step banding!

local function cutawayStrata(px, dy, sunlit, smoothNx, isUrbanEdge)
  local wave = floor(sin(px * 0.075) * 1.3 + (vNoise(px * 0.14, 2.7, sunlit and 1409 or 1423) - 0.5) * 2.0)
  local d = dy + wave
  local h = hash(floor(px * 0.5), dy, sunlit and 1433 or 1447) % 100
  local peb = hash(px, dy, sunlit and 1451 or 1459) % 100

  local bumpY = (vNoise(px * 0.22, dy * 0.35, 1471) - 0.5) * 0.18
  local nzBase = sqrt(max(0.25, 1.0 - smoothNx * smoothNx))
  local nCol = packNorm(smoothNx, bumpY, nzBase)

  -- Urban blocks & promenades: crisp 8px dressed limestone/paper-board retaining cap over soil strata
  if isUrbanEdge and dy <= 8 then
    if dy == 1 then
      return sunlit and C.paper_cream or C.stone_light, packNorm(smoothNx * 0.70, 0.42, nzBase)
    elseif dy == 4 or dy == 8 then
      return sunlit and C.stone_mortar or C.ink_sepia, packNorm(smoothNx * 0.90, -0.14, nzBase)
    else
      local course = (dy < 4) and 0 or 1
      local blkW = (course == 0) and 11 or 9
      local bx = (px + course * 5) % blkW
      if bx == 0 then
        return C.stone_mortar, packNorm(smoothNx * 0.75, 0.0, 0.85)
      end
      if sunlit then
        return (dy == 2 or dy == 5) and C.stone_sun or ((h < 45) and C.stone_light or C.stone_mid), nCol
      else
        return (dy == 2 or dy == 5) and C.stone_mid or ((h < 40) and C.stone_shade or C.stone_mortar), nCol
      end
    end
  end

  if dy >= 8 and dy <= 17 and peb < 3 then
    return sunlit and C.stone_mid or C.stone_shade, packNorm(smoothNx * 0.85, 0.22, nzBase)
  end

  if sunlit then
    if dy <= 4 then
      return (h < 30) and C.soil_hi or C.soil_warm, nCol
    elseif d <= 10 then
      return (h < 22) and C.canyon_mid or C.soil_warm, nCol
    elseif d <= 15 then
      return (h < 24) and C.soil_warm or C.soil_mid, nCol
    elseif d <= 19 then
      return (h < 18) and C.soil_mid or C.soil_dark, nCol
    else
      return C.soil_deep, nCol
    end
  else
    if dy <= 5 then
      return (h < 22) and C.soil_warm or C.soil_mid, nCol
    elseif d <= 11 then
      return (h < 18) and C.soil_mid or C.soil_dark, nCol
    elseif d <= 17 then
      return (h < 22) and C.soil_dark or C.soil_deep, nCol
    else
      return C.soil_deep, nCol
    end
  end
end

-- Translucent jade/turquoise Pearl River water cross-section cutaway column!
local function cutawayWaterCol(px, dy, sunlit, smoothNx)
  local nzBase = sqrt(max(0.28, 1.0 - smoothNx * smoothNx))
  local nCol = packNorm(smoothNx, 0.06, nzBase)
  local wdy = dy - RIVER_DROP
  -- Subtle diagonal water caustic shimmer ribbons
  local shimmer = ((px + wdy * 2) % 13 == 2 or (px + wdy * 2) % 13 == 3 or (px - wdy) % 17 == 5)
  local peb = hash(px, dy, 1657) % 100

  if wdy == 0 then
    return sunlit and C.water_foam or C.water_bright, packNorm(smoothNx * 0.55, 0.62, nzBase)
  elseif wdy <= 3 then
    if sunlit then
      return (shimmer and wdy <= 2) and C.water_foam or C.water_bright, packNorm(smoothNx * 0.9, 0.16, nzBase)
    else
      return (shimmer and wdy <= 2) and C.water_bright or C.water_sun, packNorm(smoothNx * 0.9, 0.14, nzBase)
    end
  elseif wdy <= 7 then
    if sunlit then
      return shimmer and C.water_bright or C.water_sun, nCol
    else
      return shimmer and C.water_sun or C.pearl_jade_mid, nCol
    end
  elseif wdy <= 11 then
    if sunlit then
      return shimmer and C.pearl_jade_mid or C.water_mid, nCol
    else
      return shimmer and C.water_mid or C.pearl_jade_deep, nCol
    end
  elseif wdy <= 13 then
    if peb < 14 then
      return sunlit and C.stone_mid or C.stone_shade, nCol
    end
    return sunlit and C.pearl_jade_deep or C.water_deep, nCol
  elseif wdy <= 15 then
    return C.soil_dark, nCol
  else
    return C.soil_deep, nCol
  end
end

-- Check if a water rim pixel is genuinely adjacent to solid LAND (not empty void!)
local function touchesLandNeighbor(px, py)
  for oy = -1, 1 do
    local r = (py + oy) * W
    local tL = cellType[r + px - 1]
    local tR = cellType[r + px + 1]
    if tL == 1 or tL == 2 or tR == 1 or tR == 2 then
      return true
    end
  end
  return false
end

-- Extrude front-facing cutaway cliffs from every bottom rim pixel
for py = SCAN_Y0, SCAN_Y1 do
  local rowOff = py * W
  for px = SCAN_X0, SCAN_X1 do
    local tHere = cellType[rowOff + px]
    if tHere and not cellType[(py + 1) * W + px] then
      local gx, gy = pxToGrid(px, py)
      local outNx = islandScreenNormalX(gx, gy)
      local smoothNx = clamp(outNx * 0.72, -0.68, 0.68)
      local sunlit = (outNx <= 0.06) -- SW sunlit, smooth crossover at south prows
      local isWaterRim = (tHere == 3)
      local isParkRim  = (topPark[rowOff + px] == true)
      local isBankCheek = isWaterRim and touchesLandNeighbor(px, py)

      local turfDip = 2 + (hash(floor(px * 0.5), 37, 1601) % 3)

      for dy = 1, CLIFF_H do
        local wy = py + dy
        local wIdx = wy * W + px
        -- Stop cleanly if a foreground lobe occludes this recessed cutaway wall
        if cellType[wIdx] then break end

        local col, nCol
        if dy == CLIFF_H then
          col  = C.ink
          nCol = packNorm(smoothNx, -0.10, sqrt(max(0.25, 1.0 - smoothNx * smoothNx)))

        elseif isBankCheek then
          -- Crisp granite seawall cross-section strictly at the 2 bank transitions!
          if dy <= 6 then
            col = sunlit and C.stone_light or C.stone_shade
          elseif dy <= 14 then
            col = sunlit and C.stone_mid or C.stone_mortar
          else
            col = C.soil_deep
          end
          nCol = packNorm(smoothNx, 0.05, sqrt(max(0.25, 1.0 - smoothNx * smoothNx)))

        elseif isWaterRim then
          if dy < RIVER_DROP then
            pxDraw(rMask, px, wy, MASK_W)
            pxDraw(iClip, px, wy, MASK_W)
            local gxW, gyW = pxToGrid(px, wy)
            local _, dW = riverQuery(gxW, gyW)
            pxDraw(bedImg, px, wy, riverBedMat(px, wy, gxW, gyW, max(0.25, dW)))
            col  = TRANSP
            nCol = TRANSP
          else
            col, nCol = cutawayWaterCol(px, dy, sunlit, smoothNx)
          end

        elseif isParkRim then
          local nzBase = sqrt(max(0.25, 1.0 - smoothNx * smoothNx))
          if dy == 1 then
            col = sunlit and C.grass_sun or C.grass_mid
            nCol = packNorm(smoothNx * 0.55, 0.55, nzBase)
          elseif dy <= turfDip then
            col = (dy == turfDip) and C.grass_ao or (sunlit and C.grass_shade or C.grass_ao)
            nCol = packNorm(smoothNx * 0.85, 0.08, nzBase)
          elseif dy == turfDip + 1 then
            col = sunlit and C.soil_dark or C.soil_deep
            nCol = packNorm(smoothNx, 0.0, nzBase)
          else
            col, nCol = cutawayStrata(px, dy, sunlit, smoothNx, false)
          end

        else
          col, nCol = cutawayStrata(px, dy, sunlit, smoothNx, true)
        end

        if col ~= nil then
          pxDraw(gndImg, px, wy, col)
          pxDraw(normImg, px, wy, nCol)
        end
      end
    end
  end
end

-- Crisp 1px warm espresso ink outline around the ENTIRE outer silhouette
-- (skipping open water surface pixels so river mouths stay open & transparent!)
do
  local inkPts = {}
  for py = SCAN_Y0 - 2, SCAN_Y1 + CLIFF_H + 2 do
    for px = SCAN_X0 - 2, SCAN_X1 + 2 do
      local here = gndImg:getPixel(px, py)
      local hereMask = rMask:getPixel(px, py)
      if not isOpaque(here) and not isOpaque(hereMask) then
        local touchGnd = isOpaque(getPx(gndImg, px - 1, py))
          or isOpaque(getPx(gndImg, px + 1, py))
          or isOpaque(getPx(gndImg, px, py - 1))
          or isOpaque(getPx(gndImg, px, py + 1))
        if touchGnd then
          local adjN = getPx(normImg, px, py + 1)
          if not isOpaque(adjN) then adjN = getPx(normImg, px, py - 1) end
          if not isOpaque(adjN) then adjN = getPx(normImg, px - 1, py) end
          if not isOpaque(adjN) then adjN = getPx(normImg, px + 1, py) end
          if not isOpaque(adjN) then adjN = G.NORM_TOP end
          table.insert(inkPts, { px, py, adjN })
        end
      end
    end
  end
  for i = 1, #inkPts do
    local p = inkPts[i]
    pxDraw(gndImg, p[1], p[2], C.ink)
    pxDraw(normImg, p[1], p[2], p[3])
  end
end

-- ============================================================================
-- PASS 3: Subtle Botanical Micro-Details & Miniature Subtropical Boulevard Trees
-- ============================================================================
local function canPlaceTreeAt(gx, gy)
  if islandSDF(gx, gy) > -0.45 then return false end
  if riverQuery(gx, gy) < 0.25 then return false end
  if roadQuery(gx, gy) ~= 0 then return false end
  if reflectingPoolQuery(gx, gy) ~= 0 then return false end
  if isBlockedByLandmark(gx, gy) then return false end
  if landZone(gx, gy) ~= "park" then return false end
  return true
end

local function stampMiniTree(gx, gy, kind, seed)
  if not canPlaceTreeAt(gx, gy) then return end
  local pxF, pyF = gridToPx(gx, gy)
  local cx, cy = floor(pxF + 0.5), floor(pyF + 0.5)
  if not isOpaque(getPx(gndImg, cx, cy)) or not isOpaque(getPx(iClip, cx, cy)) then return end

  -- Soft ground contact shadow under canopy
  for dx = -2, 3 do
    for dy = -1, 1 do
      if dx * dx + dy * dy * 3 <= 7 then
        local sx, sy = cx + dx + 1, cy + dy + 1
        if isOpaque(getPx(gndImg, sx, sy)) and isOpaque(getPx(iClip, sx, sy)) then
          pxDraw(gndImg, sx, sy, C.grass_ao)
        end
      end
    end
  end

  -- Miniature trunk (2px)
  pxDraw(gndImg, cx, cy,     C.timber_mid)
  pxDraw(gndImg, cx, cy - 1, C.timber_warm)
  pxDraw(normImg, cx, cy,     G.NORM_WALL_SW)
  pxDraw(normImg, cx, cy - 1, G.NORM_WALL_SW)

  -- Lush 3-lobe miniature subtropical crown
  local ramp = (kind == "kapok")
    and { C.pine_deep, C.jungle_mid, C.grass_mid, C.grass_sun }
    or  { C.jungle_deep, C.jungle_shade, C.jungle_mid, C.jungle_sun }

  local lobes = (kind == "kapok")
    and { { -2.2, -3.0, 2.4, 1.7 }, { 2.2, -3.0, 2.4, 1.7 }, { 0.0, -5.0, 2.9, 2.0 } }
    or  { { -2.6, -2.6, 2.7, 1.8 }, { 2.6, -2.6, 2.7, 1.8 }, { 0.0, -4.4, 3.3, 2.2 } }

  for li = 1, #lobes do
    local l = lobes[li]
    local lx, ly, rx, ry = cx + l[1], cy + l[2], l[3], l[4]
    for y = floor(ly - ry - 1), ceil(ly + ry + 1) do
      for x = floor(lx - rx - 1), ceil(lx + rx + 1) do
        local dx = (x - lx) / rx
        local dy = (y - ly) / ry
        local n = ((hash(x, y, seed + li * 37) % 100) * 0.01 - 0.5) * 0.18
        if dx * dx + dy * dy + n <= 1.0 then
          if isOpaque(getPx(iClip, x, y)) and not isOpaque(getPx(rMask, x, y)) then
            local lit = -(dx * 0.56 + dy * 0.80) + n * 0.4
            local col
            if lit > 0.42 then col = ramp[4]
            elseif lit > 0.02 then col = ramp[3]
            elseif lit > -0.35 then col = ramp[2]
            else col = ramp[1] end
            local r2 = min(0.92, dx * dx + dy * dy)
            local nz = sqrt(max(0.10, 1.0 - r2))
            pxDraw(gndImg, x, y, col)
            pxDraw(normImg, x, y, packNorm(dx * 0.82, -dy * 0.82 + 0.24, nz))
          end
        end
      end
    end
  end

  -- Signature crimson Guangzhou kapok blossoms!
  if kind == "kapok" then
    local spots = { { -1, -4 }, { 1, -5 }, { 2, -3 } }
    for si = 1, #spots do
      local bx, by = cx + spots[si][1], cy + spots[si][2]
      if isOpaque(getPx(gndImg, bx, by)) and isOpaque(getPx(iClip, bx, by)) then
        pxDraw(gndImg, bx, by, (si == 2) and C.kapok_red or C.awning_red)
        pxDraw(normImg, bx, by, G.NORM_TOP)
      end
    end
  end
end

local treeList = {}
local function addTree(gx, gy, kind, seed)
  table.insert(treeList, { gx = gx, gy = gy, kind = kind, seed = seed })
end

-- 1. Flower City Square twin boulevard tree rows (banyan & crimson kapok along BOTH flanks!)
for idx = 0, 12 do
  local gy = 19.9 + idx * 0.82
  local kindL = (idx % 3 == 1) and "kapok" or "banyan"
  local kindR = (idx % 3 == 2) and "kapok" or "banyan"
  addTree(20.92, gy, kindL, 2100 + idx * 17)
  addTree(23.08, gy + 0.28, kindR, 2200 + idx * 19)
end

-- 2. Tianhe Sports Center outer emerald park ring
for angIdx = 0, 21 do
  local ang = (angIdx / 22.0) * math.pi * 2.0
  local gx = 22.0 + cos(ang) * 4.45
  local gy = 10.0 + sin(ang) * 2.95
  local kind = (angIdx % 4 == 0) and "kapok" or "banyan"
  addTree(gx, gy, kind, 2300 + angIdx * 23)
end

-- 3. Ersha Island East Tip verdant subtropical art park grove
local ershaSpots = {
  { 7.5, 32.8, "banyan" }, { 8.6, 33.4, "kapok" },  { 9.5, 32.6, "banyan" },
  { 10.5, 33.4, "banyan" }, { 11.4, 32.7, "kapok" }, { 12.2, 33.5, "banyan" },
  { 13.1, 32.9, "banyan" }, { 13.9, 33.2, "kapok" },
}
for i, sp in ipairs(ershaSpots) do
  addTree(sp[1], sp[2], sp[3], 2400 + i * 29)
end

-- 4. Canton Tower South Promontory, Art Museum park rim, & Eastern Linjiang green ribbon
local southSpots = {
  { 17.5, 40.3, "banyan" }, { 18.2, 41.7, "kapok" },  { 19.6, 43.3, "banyan" },
  { 26.8, 40.4, "banyan" }, { 26.2, 42.0, "kapok" },  { 26.0, 43.5, "banyan" },
  { 20.6, 46.8, "banyan" }, { 22.9, 47.4, "kapok" },  { 25.0, 46.8, "banyan" },
  { 27.6, 39.2, "banyan" }, { 29.8, 39.0, "kapok" },  { 31.8, 38.9, "banyan" },
  { 11.2, 38.2, "banyan" }, { 13.2, 38.2, "kapok" },  { 15.0, 38.3, "banyan" },
  { 37.2, 28.9, "banyan" }, { 39.4, 28.7, "kapok" },  { 41.6, 28.5, "banyan" },
  { 43.6, 28.4, "banyan" },
}
for i, sp in ipairs(southSpots) do
  addTree(sp[1], sp[2], sp[3], 2500 + i * 31)
end

-- 5. North Crown Waterfall & Tianhe South green spine trees
addTree(19.0, 1.9, "kapok",  2601)
addTree(25.0, 1.9, "banyan", 2617)
addTree(18.6, 2.5, "banyan", 2633)
addTree(25.4, 2.5, "kapok",  2649)
addTree(21.1, 17.7, "banyan", 2663)
addTree(22.9, 17.8, "kapok",  2677)

table.sort(treeList, function(a, b) return (a.gx + a.gy) < (b.gx + b.gy) end)
for i = 1, #treeList do
  local t = treeList[i]
  stampMiniTree(t.gx, t.gy, t.kind, t.seed)
end

-- Subtle sunlit grass tufts on open park meadows
for gy = 1, 47 do
  for gx = 6, 44 do
    if canPlaceTreeAt(gx + 0.3, gy + 0.3) then
      local h = hash(gx * 13, gy * 29, 2801) % 100
      if h < 26 then
        local pxF, pyF = gridToPx(gx + 0.3, gy + 0.3)
        local px, py = floor(pxF + 0.5), floor(pyF + 0.5)
        if isOpaque(getPx(gndImg, px, py)) and isOpaque(getPx(iClip, px, py))
           and not isOpaque(getPx(rMask, px, py)) then
          pxDraw(gndImg, px,     py,     C.grass_shade)
          pxDraw(gndImg, px + 1, py,     C.grass_shade)
          pxDraw(gndImg, px,     py - 1, (h < 10) and C.grass_tip or C.grass_sun)
          pxDraw(normImg, px,     py - 1, packNorm(-0.20, 0.84, 0.50))
        end
      end
    end
  end
end

-- ============================================================================
-- PASS 4: Enforce Strict 1:1 Binary Alpha Parity Between ground_day & ground_n
-- ============================================================================
G.finalizeNormalMap(gndImg, normImg)

-- ============================================================================
-- Save All 5 Registered Terrain Plates & Layered .aseprite Master
-- ============================================================================
G.savePlate(spr, {
  groundDay    = { path = "assets/iso/tiles/diorama_ground_day.png",  image = gndImg },
  groundNormal = { path = "assets/iso/tiles/diorama_ground_n.png",    image = normImg },
  riverBed     = { path = "assets/iso/tiles/diorama_river_bed.png",   image = bedImg },
  riverMask    = { path = "assets/iso/tiles/diorama_river_mask.png",  image = rMask },
  islandClip   = { path = "assets/iso/tiles/diorama_island_clip.png", image = iClip },
}, "diorama_canvas", {
  origin = { G.ORIGIN_X, G.ORIGIN_Y },
  anchor = { G.ANCHOR_X, G.ANCHOR_Y },
})
