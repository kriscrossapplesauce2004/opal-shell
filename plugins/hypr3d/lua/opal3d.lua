-- Opal 3D: loads a world's manifest into the Hypr3D plugin.
local M = { world = nil, name = nil }

local home = os.getenv("HOME")
M.worlds_dir = os.getenv("OPAL_3D_WORLDS") or (home .. "/.local/share/opal/hypr3d/worlds/")

local function vec(t)
    return { t[1], t[2], t[3] }
end

-- Builds the plugin's scene table: one entry per module, per prop copy and per added object.
local function scene_table(world, dir)
    local scene = {}
    for _, module in ipairs(world.modules or {}) do
        scene["m_" .. module.name] = {
            collision = true,
            static = true,
            mesh = { path = dir .. module.glb, center = "origin", lightmap = dir .. module.lightmap },
        }
    end
    for name, prop in pairs(world.props or {}) do
        for i, spot in ipairs(prop.spots or {}) do
            scene["p_" .. name .. "_" .. i] = {
                collision = true,
                static = false,
                physics = true,
                mesh = { path = dir .. prop.glb, center = "logical", transform = { position = vec(spot) } },
            }
        end
    end
    -- The capsule moves, so it carries no collision and no saved light.
    for name, car in pairs(world.vehicles or {}) do
        scene["v_" .. name] = {
            collision = false,
            static = true,
            mesh = { path = dir .. car.glb, center = "origin", transform = { position = vec(car.position) } },
        }
    end
    return scene
end

local function shell_path()
    return os.getenv("OPAL_SHELL_PATH") or (home .. "/.config/quickshell/opal")
end

local function shell_call(what)
    hl.exec_cmd("quickshell ipc -p " .. shell_path() .. " call opal " .. what)
end

-- A desktop entry's name and icon.
local function app_info(id)
    for _, dir in ipairs({ home .. "/.local/share/applications/", "/usr/share/applications/" }) do
        local f = io.open(dir .. id .. ".desktop")
        if f then
            local name, icon
            for line in f:lines() do
                name = name or line:match("^Name=(.+)")
                icon = icon or line:match("^Icon=(.+)")
                if name and icon then
                    break
                end
            end
            f:close()
            return name, icon
        end
    end
    return nil, nil
end

local function exists(path)
    local f = io.open(path)
    if f then
        f:close()
        return true
    end
    return false
end

local icon_cache = (os.getenv("XDG_CACHE_HOME") or (home .. "/.cache")) .. "/opal/hypr3d-icons/"

-- A PNG of an app's icon. An icon that exists only as SVG is converted once in the background and shows on the next opening.
local function icon_png(icon)
    if not icon then
        return nil
    end
    if icon:sub(1, 1) == "/" and icon:match("%.png$") then
        return exists(icon) and icon or nil
    end
    for _, size in ipairs({ "256x256", "128x128", "96x96", "64x64", "48x48" }) do
        local path = "/usr/share/icons/hicolor/" .. size .. "/apps/" .. icon .. ".png"
        if exists(path) then
            return path
        end
    end
    if exists("/usr/share/pixmaps/" .. icon .. ".png") then
        return "/usr/share/pixmaps/" .. icon .. ".png"
    end
    local cached = icon_cache .. icon .. ".png"
    if exists(cached) then
        return cached
    end
    for _, svg in ipairs({ "/usr/share/icons/breeze-dark/apps/48/" .. icon .. ".svg", "/usr/share/icons/breeze/apps/48/" .. icon .. ".svg",
                           "/usr/share/icons/hicolor/scalable/apps/" .. icon .. ".svg", "/usr/share/pixmaps/" .. icon .. ".svg" }) do
        if exists(svg) then
            hl.exec_cmd("mkdir -p '" .. icon_cache .. "' && rsvg-convert -w 128 -h 128 '" .. svg .. "' -o '" .. cached .. "'")
            return cached -- the panel draws the first letter until the file is there
        end
    end
    return nil
end

local function read_all(path)
    local f = io.open(path)
    if not f then
        return nil
    end
    local text = f:read("a")
    f:close()
    return text
end

-- Pinned apps from Opal's own preferences. Only apps that still exist get a panel.
local state_dir = os.getenv("OPAL_STATE_DIR") or (home .. "/.local/state/opal")
local function pinned_apps()
    local text = read_all(state_dir .. "/preferences.json")
    if not text then
        return {}
    end
    local list, apps = text:match('"favorites"%s*:%s*%[(.-)%]'), {}
    for id in (list or ""):gmatch('"([^"]+)"') do
        local name, icon = app_info(id)
        if name and #apps < 7 then
            apps[#apps + 1] = { id = "app:" .. id, title = name, icon_file = icon_png(icon) or "/nonexistent.png" }
        end
    end
    return apps
end

-- Opal's dark Material roles, the same ones the shell draws with.
local function apply_theme(h3d)
    local text = read_all(state_dir .. "/preferences.json")
    local palette = text and text:match('"dynamicPalette"%s*:%s*(%b{})')
    local dark = palette and palette:match('"dark"%s*:%s*(%b{})')
    if not dark then
        return
    end
    local roles = {}
    for role, hex in dark:gmatch('"([%w_]+)"%s*:%s*"(#%x%x%x%x%x%x)"') do
        roles[role] = hex
    end
    h3d.theme(roles)
end

-- Where the status reader writes. The reader runs as its own program, because this script runs inside the compositor.
-- One file per compositor, so a test room and the real one never read each other's.
local run_dir = (os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/hypr3d-" .. (os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or "x")
local status_file = run_dir .. ".status"
local open_flag = run_dir .. ".open"
local loader_dir = debug.getinfo(1, "S").source:match("^@(.*/)") or "./"

local function read_status(h3d)
    local status = {}
    local text = read_all(status_file) or ""
    for key, value in text:gmatch("([%w_]+)=([^\n]*)") do
        status[key] = value
    end
    local out = {
        volume = tonumber(status.volume),
        muted = status.muted == "1",
        playing = status.playing == "1",
        title = status.title,
        artist = status.artist,
        unread = tonumber(status.unread) or 0,
    }
    local weather = read_all(state_dir .. "/weather.json")
    if weather then
        local temp = weather:match('"temp"%s*:%s*(-?%d+)')
        out.weather = temp and (temp .. "°") or nil
        out.weather_text = weather:match('"text"%s*:%s*"([^"]*)"')
    end
    h3d.status(out)
end

local function lights_here(h3d)
    local p = h3d.player()
    for _, place in ipairs(M.world.places or {}) do
        if p.x >= place.min[1] and p.x <= place.max[1] and p.z >= place.min[3] and p.z <= place.max[3] and p.y >= place.min[2] - 0.5 and p.y <= place.max[2] + 2 then
            local names = {}
            for name, light in pairs(M.world.lights or {}) do
                local at = light.position
                if at[1] >= place.min[1] and at[1] <= place.max[1] and at[3] >= place.min[3] and at[3] <= place.max[3] and at[2] >= place.min[2] - 0.5 and at[2] <= place.max[2] + 2 then
                    names[#names + 1] = name
                end
            end
            if #names > 0 then
                local on = not h3d.light(names[1])
                for _, name in ipairs(names) do
                    h3d.light(name, on)
                end
            end
            return
        end
    end
end

-- Playing together. The helper runs outside the compositor. Every path here is fixed: nothing from the network or
-- the clipboard is ever part of a command.
local runtime = os.getenv("XDG_RUNTIME_DIR") or "/tmp"
local net_sock = runtime .. "/o3d-" .. (os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or "x"):sub(-24) .. ".sock"
local sound_sock = runtime .. "/o3d-snd-" .. (os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or "x"):sub(-24) .. ".sock"
local net_link = run_dir .. ".link"
local net_clip = run_dir .. ".clip"
local name_file = state_dir .. "/hypr3d-name"
local net_identity = os.getenv("OPAL3D_IDENTITY_FILE") or (state_dir .. "/hypr3d-invite")
local net_relay = os.getenv("OPAL3D_RELAY_FILE") or ((os.getenv("XDG_CONFIG_HOME") or (home .. "/.config")) .. "/opal/hypr3d-relay")

local function net_binary()
    local beside = loader_dir .. "opal3d-net"
    if exists(beside) then
        return beside
    end
    return loader_dir .. "../net/target/release/opal3d-net" -- running from the source tree
end

local function game_script(action)
    hl.exec_cmd("sh '" .. loader_dir .. "opal3d-game.sh' " .. action .. " '" .. net_sock .. "' '" .. net_link .. "' '" .. net_identity .. "' '" .. net_relay .. "' '" .. name_file .. "' '" .. net_binary() .. "' '" .. net_clip .. "'")
end

local function player_name()
    local saved = read_all(name_file)
    if saved and saved:match("%S") then
        return (saved:gsub("[%c]", ""))
    end
    local user = os.getenv("USER") or "Player"
    return user:sub(1, 1):upper() .. user:sub(2)
end

local function net_action(what, h3d)
    if what == "host" then
        if not exists(name_file) then
            local f = io.open(name_file, "w")
            if f then
                f:write(player_name())
                f:close()
            end
        end
        game_script("host")
        h3d.net(net_sock)
    elseif what == "join" then
        game_script("join")
        h3d.net(net_sock)
    elseif what == "newlink" then
        h3d.net()
        game_script("newlink")
        h3d.net(net_sock)
    elseif what == "copy" then
        game_script("copy")
    elseif what == "peek" then
        game_script("peek")
        h3d.net_clip((read_all(net_clip) or ""):sub(1, 1) == "1")
    elseif what:sub(1, 5) == "name:" then
        local f = io.open(name_file, "w")
        if f then
            f:write((what:sub(6):gsub("[%c]", "")))
            f:close()
        end
    end
end

local function arc_action(id, h3d)
    if id:sub(1, 4) == "net:" then
        net_action(id:sub(5), h3d)
    elseif id == "refresh" then
        read_status(h3d)
    elseif id == "launcher" then
        shell_call("launcher")
    elseif id == "notifications" or id == "clock" then
        shell_call(id)
    elseif id:sub(1, 6) == "shell:" then
        shell_call(id:sub(7))
    elseif id == "lights" then
        lights_here(h3d)
    elseif id == "leave" then
        h3d.close()
    elseif id:sub(1, 7) == "volume:" then
        hl.exec_cmd("wpctl set-volume -l 1.5 @DEFAULT_AUDIO_SINK@ " .. id:sub(8) .. "%")
    elseif id == "media:toggle" then
        hl.exec_cmd("playerctl play-pause")
    elseif id == "media:next" then
        hl.exec_cmd("playerctl next")
    elseif id:sub(1, 4) == "app:" then
        hl.exec_cmd("gtk-launch " .. id:sub(5))
    end
end

-- Runs what a used thing does. The plugin reports only the thing's name.
local function on_use(name)
    local h3d = hl.plugin.hypr3d
    if name:sub(1, 4) == "arc:" then
        arc_action(name:sub(5), h3d)
        return
    end
    -- A docked window fullscreens for its client only: the app fills its screen and the room stays visible.
    -- "fs:screen:<address>" asks for it, "fs:off:<address>" ends it. Hyprland keeps the window where it is.
    local fs_mode, fs_addr = name:match("^fs:(%a+):(0x%x+)$")
    if fs_mode then
        local client = fs_mode == "screen" and 2 or 0
        hl.dispatch(hl.dsp.window.fullscreen_state({ internal = 0, client = client, window = "address:" .. fs_addr }))
        return
    end
    -- The flat bar stays out of the world. It comes back the moment the view closes.
    if name == "view:open" then
        -- Room sound runs as its own program, and stops by itself when the room goes quiet.
        if h3d.sound then
            hl.exec_cmd("'" .. net_binary() .. "' sound --socket '" .. sound_sock .. "'")
            h3d.sound(sound_sock)
            local spots = {}
            for _, place in ipairs(M.world and M.world.places or {}) do
                if place.name:find("Reactor") then
                    spots[#spots + 1] = { sound = 4, at = place.eye, gain = 1.6 }
                elseif place.name:find("Engineering") then
                    spots[#spots + 1] = { sound = 3, at = place.eye, gain = 0.35 }
                end
            end
            h3d.sound_spots(spots)
        end
        -- The keeper holds the bar away and keeps the status current for as long as this file exists, and it goes on its own.
        local f = io.open(open_flag, "w")
        if f then
            f:close()
        end
        shell_call("immersive true")
        hl.exec_cmd("sh '" .. loader_dir .. "opal3d-status.sh' '" .. status_file .. "' '" .. shell_path() .. "' '" .. open_flag .. "'")
        return
    end
    if name == "view:closed" then
        os.remove(open_flag)
        shell_call("immersive false")
        return
    end
    if name:sub(1, 7) == "screen:" then
        local shell = os.getenv("OPAL_SHELL_PATH") or (home .. "/.config/quickshell/opal")
        hl.exec_cmd("quickshell ipc -p " .. shell .. " call opal launcher")
        return
    end
    local spot = M.world and M.world.hotspots and M.world.hotspots[name]
    local action = spot and spot.action
    if not action then
        return
    end
    if action.gravity_cycle then
        h3d.gravity(action.gravity_cycle)
    elseif action.exec then
        hl.exec_cmd(action.exec)
    elseif action.app == "terminal" then
        hl.exec_cmd(os.getenv("TERMINAL") or "kitty")
    elseif action.light then
        h3d.light(action.light, not h3d.light(action.light))
    elseif action.lights then
        local first = not h3d.light(action.lights[1])
        for _, light in ipairs(action.lights) do
            h3d.light(light, first)
        end
    end
end

-- Only things that work get a prompt.
local function usable_hotspots(world)
    local out = {}
    for name, spot in pairs(world.hotspots or {}) do
        local a = spot.action or {}
        if a.exec or a.app or a.light or a.lights or a.gravity_cycle then
            out[name] = spot
        end
    end
    return out
end

function M.load(name)
    local h3d = hl.plugin and hl.plugin.hypr3d
    if not h3d then
        return false
    end
    -- A new world waits beside the old one until a plugin that understands it is running.
    if h3d.net_state and exists(M.worlds_dir .. name .. ".next/world.lua") then
        name = name .. ".next"
    end
    local dir = M.worlds_dir .. name .. "/"
    local ok, world = pcall(dofile, dir .. "world.lua")
    if not ok or type(world) ~= "table" then
        return false
    end
    M.world, M.name = world, name
    local env = {}
    for k, v in pairs(world.environment or {}) do
        env[k] = v
    end
    env.sky = dir .. env.sky
    if h3d.probe_cache then
        h3d.probe_cache(dir .. "probes.cache", dir .. "world.lua")
    end
    h3d.config({
        world = { grid = false },
        environment = env,
        lights = world.lights or {},
        probes = world.probes or {},
        hotspots = usable_hotspots(world),
        screens = world.screens or {},
        seats = world.seats or {},
        scene = scene_table(world, dir),
        player = {
            flying = false,
            collision = true,
            walk_bob = true,
            move_speed = 3.2,
            spawn = vec(world.spawn.position),
        },
        windows = { window_scale = 0.19, depth = 0.0, spawn_distance = 2.5 },
    })
    h3d.on_use(on_use)
    if h3d.net_name then
        h3d.net_name(player_name())
    end
    -- An older plugin still loaded until the next login lacks these, and the world must still load.
    h3d.arc(pinned_apps())
    if h3d.theme then
        apply_theme(h3d)
    end
    if h3d.status then
        read_status(h3d)
    end
    if h3d.pods then
        h3d.pods(world.pods or {})
    end
    if h3d.doors then
        h3d.doors(world.doors or {})
    end
    if h3d.places then
        h3d.places(world.places or {})
    end
    if h3d.gravity_zones then
        h3d.gravity_zones(world.gravity_zones or {})
    end
    return true
end

return M
