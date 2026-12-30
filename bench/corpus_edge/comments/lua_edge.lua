-- Lua single-line comment
--[[
  Lua multi-line comment
]]
--[=[
  Lua level-1 comment containing [[ brackets ]]
]=]
local long_s = [[
  -- not a comment inside long string
]]
local s = "escaped \" -- not comment"
local function score(n)
    if n > 10 and n < 20 then
        return n + #long_s + #s
    elseif n == 0 or n < 0 then
        return 0
    end
    return 1
end
