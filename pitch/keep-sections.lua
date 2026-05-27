-- keep-sections.lua
-- Keep only sections whose header identifier is listed in metadata "keep"
-- Example: pandoc input.md --lua-filter=keep-sections.lua -M keep=sec-16-1,sec-16-2 -o out.html

local function split_csv(s)
  local t = {}
  if not s or s == "" then return t end
  for item in string.gmatch(s, "([^,]+)") do
    item = item:gsub("^%s+", ""):gsub("%s+$", "")
    t[item] = true
  end
  return t
end

local keep_ids = {}
local keeping = false
local keep_level = nil

function Meta(meta)
  keep_ids = split_csv(pandoc.utils.stringify(meta.keep))
  return meta
end

function Pandoc(doc)
  local out = {}
  keeping = false
  keep_level = nil

  for _, b in ipairs(doc.blocks) do
    if b.t == "Header" then
      local id = b.identifier
      local lvl = b.level

      if keep_ids[id] then
        keeping = true
        keep_level = lvl
        table.insert(out, b)
      else
        if keeping and keep_level and lvl <= keep_level then
          keeping = false
          keep_level = nil
        end
        if keeping then
          table.insert(out, b)
        end
      end
    else
      if keeping then
        table.insert(out, b)
      end
    end
  end

  return pandoc.Pandoc(out, doc.meta)
end
