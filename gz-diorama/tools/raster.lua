-- Portable Aseprite-compatible Lua 5.4 rasterizer for gz-diorama builders.
-- Executes any list of build_*.lua scripts passed via `arg`, captures all saved
-- .aseprite masters and .png sheets in memory, and writes `.planes` interchange
-- files for `tools/build_all.py` to encode into crisp PNGs & layered Aseprite files.

local files = {}

local function join(...)
  local parts = {}
  for i = 1, select("#", ...) do
    local p = select(i, ...)
    if p and p ~= "" then
      table.insert(parts, tostring(p))
    end
  end
  return table.concat(parts, "/")
end

local function normalizePath(s)
  s = tostring(s):gsub("//+", "/")
  while s:find("/[^/]+/%.%.") do
    s = s:gsub("/[^/]+/%.%.", "", 1)
  end
  s = s:gsub("/%./", "/")
  return s
end

local function ensureDir(dir)
  if not dir or dir == "" then return end
  -- Shell-safe mkdir -p only when directory creation is needed for sidecar JSON/planes
  local safe = dir:gsub("'", "'\\''")
  os.execute("mkdir -p '" .. safe .. "'")
end

local fs = {
  joinPath = join,
  normalizePath = normalizePath,
  filePath = function(s)
    return tostring(s):match("^(.*)/[^/]+$") or "."
  end,
  makeAllDirectories = function(dir)
    ensureDir(dir)
  end,
  listFiles = function()
    return {}
  end,
}

app = {
  fs = fs,
  params = { write_all = true },
  open = function(path)
    return assert(files[normalizePath(path)], "Virtual file not found: " .. tostring(path))
  end,
}

app.pixelColor = {
  rgba = function(r, g, b, a)
    return (r & 255) | ((g & 255) << 8) | ((b & 255) << 16) | (((a or 255) & 255) << 24)
  end,
  rgbaR = function(c) return c & 255 end,
  rgbaG = function(c) return (c >> 8) & 255 end,
  rgbaB = function(c) return (c >> 16) & 255 end,
  rgbaA = function(c) return (c >> 24) & 255 end,
}

ColorMode = { RGB = 1 }

function Point(x, y)
  return { x = x, y = y }
end

local bitmap = {}

function Image(w, h)
  if type(w) == "table" then
    return assert(files[normalizePath(w.fromFile)], "Virtual image not found: " .. tostring(w.fromFile))
  end
  return setmetatable({ width = w, height = h, data = {} }, { __index = bitmap })
end

function bitmap:clear(c)
  assert(c == 0 or not c, "clear only supports transparent (0)")
  self.data = {}
end

function bitmap:getPixel(x, y)
  x, y = math.modf(x), math.modf(y)
  if x < 0 or y < 0 or x >= self.width or y >= self.height then
    return 0
  end
  return self.data[y * self.width + x] or 0
end

function bitmap:drawPixel(x, y, c)
  x, y = math.modf(x), math.modf(y)
  if x >= 0 and x < self.width and y >= 0 and y < self.height then
    if c == 0 then
      self.data[y * self.width + x] = nil
    else
      self.data[y * self.width + x] = c
    end
  end
end

function bitmap:drawImage(src, origin)
  local ox = origin and origin.x or 0
  local oy = origin and origin.y or 0
  local sw = src.width
  for pos, c in pairs(src.data) do
    local a = c >> 24
    if a ~= 0 then
      assert(a == 255, "Unsupported partial alpha in pixel art rasterizer")
      self:drawPixel(ox + (pos % sw), oy + (pos // sw), c)
    end
  end
end

function bitmap:pixels()
  local i = -1
  local w = self.width
  local total = w * self.height
  local data = self.data
  local p = setmetatable({}, {
    __call = function()
      return data[i] or 0
    end,
  })
  return function()
    i = i + 1
    if i >= total then return nil end
    p.x = i % w
    p.y = i // w
    return p
  end
end

function bitmap:saveAs(path)
  files[normalizePath(path)] = self
end

local sprite = {}

function Sprite(w, h)
  local s = setmetatable({
    width = w,
    height = h,
    colorMode = 1,
    layers = {},
    frames = { 1 },
  }, { __index = sprite })
  s:newLayer()
  return s
end

function sprite:newLayer()
  local layer = {
    isVisible = true,
    name = "Layer",
    cel = function(l, i) return l[i] end,
  }
  table.insert(self.layers, layer)
  return layer
end

function sprite:newCel(layer, i, img)
  layer[i] = {
    image = img or Image(self.width, self.height),
    position = Point(0, 0),
    layer = layer,
  }
  return layer[i]
end

function sprite:deleteCel(c)
  c.layer[1] = nil
end

function sprite:loadPalette() end
function sprite:close() end

function sprite:saveAs(path)
  local norm = normalizePath(path)
  if norm:match("%.aseprite$") then
    files[norm] = self
    return
  end
  local result = Image(self.width, self.height)
  for _, l in ipairs(self.layers) do
    if l.isVisible and l[1] then
      result:drawImage(l[1].image, l[1].position)
    end
  end
  files[norm] = result
end

sprite.saveCopyAs = sprite.saveAs

-- Execute every builder script passed as CLI arguments
for i = 1, #arg do
  local target = arg[i]
  if not target:match("%.lua$") then
    target = "aseprite/scripts_iso/" .. target .. ".lua"
  end
  dofile(target)
end

-- Serialize all emitted sprites and PNGs to binary `.planes` for build_all.py
local function write_plane(file, img)
  local w, h = img.width, img.height
  local data = img.data
  local pack = string.pack
  local concat = table.concat
  for y = 0, h - 1 do
    local base = y * w
    local row = {}
    for x = 0, w - 1 do
      row[x + 1] = pack("<I4", data[base + x] or 0)
    end
    file:write(concat(row))
  end
end

local keys = {}
for path in pairs(files) do
  table.insert(keys, path)
end
table.sort(keys)

for _, path in ipairs(keys) do
  local obj = files[path]
  ensureDir(fs.filePath(path))
  local out = assert(io.open(path .. ".planes", "wb"))
  out:write(string.pack("<I2I2I2", obj.width, obj.height, obj.layers and #obj.layers or 0))
  if obj.layers then
    for _, layer in ipairs(obj.layers) do
      local img = (layer[1] and layer[1].image) or Image(obj.width, obj.height)
      out:write(string.pack("<I1s2", layer.isVisible and 1 or 0, layer.name))
      write_plane(out, img)
    end
  else
    write_plane(out, obj)
  end
  out:close()
end
