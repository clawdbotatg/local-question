-- ───────────────────────────────────────────────────────────────────────────
-- qtalk: push-to-talk voice → whisper.cpp → q
--
-- Hold  Ctrl + /  → "⏳ opening mic…"  → (mic powers on, ~1-2s) →
--   the instant audio is ACTUALLY flowing:  🔴 TALK NOW + beep  → speak → release.
--
-- Readiness is detected from ffmpeg's -progress output (which ffmpeg flushes in
-- real time, unlike its -stats text or its buffered output file). A 5s safety
-- timeout guarantees it never gets stuck on "opening mic".
-- Everything is local + free.
-- ───────────────────────────────────────────────────────────────────────────

local HOME    = os.getenv("HOME")
local REC     = "/tmp/qtalk.wav"
local TXT     = "/tmp/qtalk.txt"
local PROG    = "/tmp/qtalk.progress"
local FFMPEG  = "/opt/homebrew/bin/ffmpeg"
local WHISPER = "/opt/homebrew/bin/whisper-cli"
local MODEL   = HOME .. "/whisper-models/ggml-small.en.bin"
local MIC     = "MacBook Pro Microphone"   -- change to "Yeti Stereo Microphone" etc.

local recTask, recUUID, busyUUID, pollTimer, watchdog
local micIdx = "0"
local goSound = hs.sound.getByName("Tink")

local HUD_WAIT = {
  textSize = 26, radius = 16, strokeWidth = 3, padding = 22,
  fillColor = { red = 0.15, green = 0.15, blue = 0.15, alpha = 0.95 },
}
local HUD_GO = {
  textSize = 40, radius = 18, strokeWidth = 0, padding = 28,
  fillColor = { red = 0.80, green = 0.11, blue = 0.11, alpha = 0.97 },
  textColor = { white = 1 },
}
local HUD_BUSY = {
  textSize = 26, radius = 16, strokeWidth = 3, padding = 22,
  fillColor = { red = 0.15, green = 0.15, blue = 0.15, alpha = 0.95 },
}

local function clearTimers()
  if pollTimer then pollTimer:stop(); pollTimer = nil end
  if watchdog then watchdog:stop(); watchdog = nil end
end

local function resolveMic()
  local cmd = FFMPEG .. " -hide_banner -f avfoundation -list_devices true -i '' 2>&1"
    .. " | awk '/AVFoundation audio devices/{a=1;next} a'"
    .. " | grep -F '" .. MIC .. "'"
    .. " | grep -oE '\\[[0-9]+\\]' | tail -1 | tr -d '[]'"
  local out = hs.execute(cmd)
  out = (out or ""):gsub("%s+", "")
  if out ~= "" then micIdx = out end
end

-- Has ffmpeg started actually capturing? Read the flushed -progress file and
-- look for an out_time_us value greater than zero.
local function micIsLive()
  local f = io.open(PROG, "r")
  if not f then return false end
  local data = f:read("*a") or ""
  f:close()
  for v in data:gmatch("out_time_us=(%-?%d+)") do
    if tonumber(v) and tonumber(v) > 0 then return true end
  end
  return false
end

local function goLive()
  clearTimers()
  if recUUID then hs.alert.closeSpecific(recUUID) end
  recUUID = hs.alert.show("🔴  TALK NOW", HUD_GO, hs.screen.mainScreen(), 120)
  if goSound then goSound:play() end
end

local function launchTerminal()
  hs.osascript.applescript([[
    tell application "iTerm"
      activate
      set w to (create window with default profile)
      tell current session of w
        write text "qheard"
      end tell
    end tell
  ]])
end

local function transcribe()
  local t = hs.task.new(WHISPER, function(_code, out, _err)
    if busyUUID then hs.alert.closeSpecific(busyUUID); busyUUID = nil end
    local text = (out or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local f = io.open(TXT, "w")
    if f then f:write(text); f:close() end
    if text == "" then
      hs.alert.show("🎙  didn't catch anything", HUD_BUSY, hs.screen.mainScreen(), 1.5)
      return
    end
    launchTerminal()
  end, { "-m", MODEL, "-f", REC, "-nt", "-np" })
  t:start()
end

local function startRec()
  if recTask then return end
  os.remove(PROG); os.remove(REC)
  recUUID = hs.alert.show("⏳  opening mic…", HUD_WAIT, hs.screen.mainScreen(), 120)

  recTask = hs.task.new(FFMPEG, nil, {
    "-hide_banner", "-loglevel", "error",
    "-analyzeduration", "0",
    "-f", "avfoundation", "-i", ":" .. micIdx,
    "-ar", "16000", "-ac", "1",
    "-progress", PROG, "-stats_period", "0.1",
    "-y", REC,
  })
  recTask:start()

  -- Poll the flushed progress file; flip to TALK NOW the instant audio flows.
  pollTimer = hs.timer.doEvery(0.05, function()
    if micIsLive() then goLive() end
  end)
  -- Safety net: never sit on "opening mic" forever.
  watchdog = hs.timer.doAfter(5, function()
    clearTimers()
    if recTask and not micIsLive() then
      if recUUID then hs.alert.closeSpecific(recUUID); recUUID = nil end
      hs.alert.show("⚠️  mic didn't start — release & try again",
                    HUD_BUSY, hs.screen.mainScreen(), 2)
    end
  end)
end

local function stopRec()
  clearTimers()
  if recUUID then hs.alert.closeSpecific(recUUID); recUUID = nil end
  if recTask then
    local pid = recTask:pid()
    if pid then hs.execute("/bin/kill -INT " .. pid) end
    recTask = nil
  end
  busyUUID = hs.alert.show("📝  transcribing…", HUD_BUSY, hs.screen.mainScreen(), 30)
  hs.timer.doAfter(0.3, transcribe)
end

resolveMic()
hs.hotkey.bind({ "ctrl" }, "/", startRec, stopRec)
hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "r", function() hs.reload() end)

hs.alert.show("🎙  qtalk ready — hold Ctrl+/, talk on 🔴 TALK NOW",
              HUD_WAIT, hs.screen.mainScreen(), 2.5)
