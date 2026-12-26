-- hyprland config — t480 14" 2560x1440@60, single monitor, gruvbox
-- goal: sensible defaults, clear comments, minimal bling, wayland-native tooling
-- (converted from hyprland.conf for the hyprland lua config format)
-- wiki: https://wiki.hypr.land/configuring/

------------------------------
-- monitors and scaling
------------------------------
-- scale 1.25 on 14" 1440p is a nice balance; try 1.5 if ui is too tiny.
-- monitors are otherwise handled by kanshi (see autostart).
-- hl.monitor({ output = "eDP-1", mode = "2560x1440@60", position = "0x0",    scale = 1.25 })
-- hl.monitor({ output = "DP-5",  mode = "2560x1440@60", position = "2048x0", scale = 1 })

------------------------------
-- environment variables
------------------------------
-- under uwsm, systemd starts Hyprland (MANAGERPID is set, the same test Hyprland uses) with the
-- variables from environment.d, the one place for them. a plain login doesn't read that, so set
-- them here: keep the two in step.
local under_uwsm = os.getenv("MANAGERPID") ~= nil
if not under_uwsm then
    -- tell apps we're on wayland and pick themes/toolkits behavior
    hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
    hl.env("XDG_SESSION_TYPE", "wayland")
    hl.env("MOZ_ENABLE_WAYLAND", "1")                  -- firefox wayland
    hl.env("ELECTRON_OZONE_PLATFORM_HINT", "wayland")
    hl.env("QT_QPA_PLATFORM", "wayland;xcb")           -- prefer Wayland, fall back to XWayland
    hl.env("QT_QPA_PLATFORMTHEME", "qt6ct")            -- qt theming via qt6ct
    hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
    hl.env("GTK_THEME", "Gruvbox-Yellow-Dark-Compact-Medium") -- you can switch later via nwg-look
    hl.env("GTK_ICON_THEME", "Gruvbox-Plus-Dark")
    hl.env("XCURSOR_THEME", "phinger-cursors-gruvbox-material")
    hl.env("XCURSOR_SIZE", "24")
end
-- a plain login starts Hyprland without the shell's PATH, so add ~/.local/bin, the mise shims (node, pnpm)
-- and pnpm's global binaries for binds and everything Hyprland launches. keep in step with
-- ~/.zshenv and environment.d (only what's missing: hyprctl reload re-runs this file)
local home = os.getenv("HOME")
local pnpm_home = home .. "/.local/share/pnpm"
local path = os.getenv("PATH")
local function on_path(dir) return string.find(":" .. path .. ":", ":" .. dir .. ":", 1, true) end
for _, dir in ipairs({ home .. "/.local/share/mise/shims", home .. "/.local/bin" }) do
    if not on_path(dir) then path = dir .. ":" .. path end
end
for _, dir in ipairs({ pnpm_home .. "/bin", pnpm_home }) do
    if not on_path(dir) then path = path .. ":" .. dir end
end
hl.env("PATH", path)
hl.env("PNPM_HOME", pnpm_home)
-- ssh-agent: point at the systemd user ssh-agent.socket (guarded: XDG_RUNTIME_DIR may be unset)
local runtime_dir = os.getenv("XDG_RUNTIME_DIR")
if runtime_dir and runtime_dir ~= "" then
    hl.env("SSH_AUTH_SOCK", runtime_dir .. "/ssh-agent.socket")
end

------------------------------
-- input devices
------------------------------
-- kb/touchpad feel. libinput defaults are sane; tweak to taste.
hl.config({
    input = {
        kb_layout    = "us",
        follow_mouse = 1,     -- focus follows cursor for tiling moves
        sensitivity  = 0,     -- 0 means use libinput default
        repeat_delay = 300,   -- key repeat delay (ms)
        repeat_rate  = 40,    -- key repeat rate (hz)
        numlock_by_default = true, -- start with numlock on

        touchpad = {
            natural_scroll          = false, -- traditional: scrollbar follows fingers
            tap_to_click            = true,
            middle_button_emulation = true,
            scroll_factor           = 0.9,  -- slower scroll on high-dpi
            disable_while_typing    = true,
        },
    },
})

------------------------------
-- general look & layout
------------------------------
-- gruvbox dark palette:
-- bg: #1d2021 bg2: #282828 fg: #ebdbb2 gray: #a89984
-- yellow: #fabd2f orange: #fe8019 red: #fb4934 blue: #83a598 green: #b8bb26
hl.config({
    general = {
        gaps_in     = 6,   -- gaps between windows
        gaps_out    = 12,  -- gaps between windows and screen edge
        border_size = 2,
        col = {
            -- active border: yellow → orange gradient; inactive: gray
            active_border   = { colors = { "rgb(fabd2f)", "rgb(fe8019)" }, angle = 45 },
            inactive_border = "rgba(a89984aa)",
        },
        layout = "dwindle", -- main tiling layout (binary tree)
    },

    ------------------------------
    -- window decorations & effects
    ------------------------------
    -- keep effects moderate for battery/igpu sanity
    decoration = {
        rounding         = 8,
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        -- shadow = { enabled = true, range = 18, render_power = 2, color = "rgba(00000059)" },
        blur = {
            enabled = true,   -- off on battery: power_effects below
            size    = 6,
            passes  = 2,
            noise   = 0.02,
            popups  = false,
            special = true, -- smtng for waybar
        },
    },

    animations = {
        enabled = true,   -- off on battery: power_effects below
    },

    ------------------------------
    -- tiling behavior
    ------------------------------
    dwindle = {
        preserve_split = true, -- keep split orientation on close
        smart_split    = true, -- prefer balanced splits
        smart_resizing = true,
    },

    -- disable hyprland default splash
    misc = {
        disable_hyprland_logo    = true,
        disable_splash_rendering = true,
    },
})

------------------------------
-- animations
------------------------------
-- gentle animations; disable entirely if you want max snappiness
hl.curve("ease", { type = "bezier", points = { { 0.05, 0.9 }, { 0.1, 1.0 } } })
hl.animation({ leaf = "windows",    enabled = true, speed = 4, bezier = "ease", style = "slide" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 4, bezier = "ease", style = "slide" })
hl.animation({ leaf = "border",     enabled = true, speed = 5, bezier = "ease" })
hl.animation({ leaf = "fade",       enabled = true, speed = 5, bezier = "ease" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 6, bezier = "ease", style = "slide" })

------------------------------
-- power modes: no blur or animations on battery
------------------------------
-- power-mode watch (autostart) calls this through hyprctl eval when the mode or its settings change,
-- and notes the answer in a file for the next load. a global, so eval can see it
function power_effects(off)
    hl.config({
        decoration = { blur = { enabled = not off } },
        animations = { enabled = not off },
    })
end

local function first_line(path)
    local f = io and io.open(path)
    if not f then return nil end
    local line = f:read("*l")
    f:close()
    return line
end

local function effects_off()
    local noted = first_line((os.getenv("XDG_RUNTIME_DIR") or "") .. "/power-mode-effects")
    if noted then return noted == "off" end
    -- first login since boot: go by AC, and watch corrects it if you've changed the settings
    return first_line("/sys/class/power_supply/AC/online") == "0"
end
power_effects(effects_off())

------------------------------
-- touchpad gestures
------------------------------
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
-- 3-finger swipe up/down opens/closes the Hyprspace overview (see plugins below)
hl.gesture({ fingers = 3, direction = "up",   action = function() hl.plugin.overview.open() end })
hl.gesture({ fingers = 3, direction = "down", action = function() hl.plugin.overview.close() end })

------------------------------
-- plugins
------------------------------
-- Hyprspace: macOS/GNOME-style workspace overview (github.com/KZDKM/Hyprspace)
-- built by hand against the installed headers; rebuild (make all) after hyprland updates,
-- otherwise hyprland refuses to load it and the overview just won't open.
hl.plugin.load(home .. "/.local/lib/hyprland/Hyprspace.so")

hl.config({
    plugin = {
        overview = {
            panelColor                  = "rgba(29, 32, 33, 0.85)",
            panelBorderColor            = "rgba(250, 189, 47, 0.28)",
            workspaceActiveBackground   = "rgba(60, 56, 54, 0.8)",
            workspaceInactiveBackground = "rgba(40, 40, 40, 0.6)",
            workspaceActiveBorder       = "rgb(250, 189, 47)",
            workspaceInactiveBorder     = "rgba(80, 73, 69, 0.8)",
            autoDrag                    = true,  -- click-drag windows between workspaces
            exitOnClick                 = true,
            disableGestures             = true,  -- its built-in swipe doesn't fire here; hl.gesture handles it below
        },
    },
})

------------------------------
-- window rules
------------------------------
-- float common control panels and dialogs; tweak as you discover apps
hl.window_rule({ name = "float-pip",      match = { title = "^(Picture-in-Picture)$" }, float = true })
hl.window_rule({ name = "float-panels",   match = { class = "^(pavucontrol|blueman-manager|nm-connection-editor)$" }, float = true })
hl.window_rule({ name = "taskbar-options", match = { class = "^(dev.dotfiles.TaskbarOptions)$" }, float = true, size = "520 800" })
hl.window_rule({ name = "size-filemgr",   match = { class = "^(org.gnome.Nautilus|thunar)$" }, size = "1200 800" })
hl.window_rule({ name = "kitty-opacity",  match = { class = "kitty" }, opacity = "0.97 0.97" })
hl.window_rule({
    name    = "brave-opaque",
    match   = { class = "^(brave-browser)$" },
    no_blur = true,
    opacity = "1.0 override 1.0 override",
})
-- the persistent tmux terminal (scratch-term). sizes are expressions: "85%" passes
-- --verify-config but is ignored when the window opens
hl.window_rule({
    name   = "scratch-term",
    match  = { class = "^(dev-scratch)$" },
    float  = true,
    size   = "monitor_w*0.85 monitor_h*0.8",
    center = true,
})

------------------------------
-- autostart services
------------------------------
hl.on("hyprland.start", function()
    -- Import the session environment before starting swaync and refreshing the portals.
    -- Restart the Hyprland backend before the main portal discovers its backends.
    -- Under uwsm, Hyprland leaves WAYLAND_DISPLAY to us: without it in systemd's environment, uwsm
    -- ends the session after 30 seconds. Never --all there, it would leak the unit's own variables.
    local import = "dbus-update-activation-environment --systemd --all"
    if under_uwsm then
        import = "{ uwsm finalize HYPRLAND_INSTANCE_SIGNATURE || dbus-update-activation-environment"
            .. " --systemd WAYLAND_DISPLAY DISPLAY HYPRLAND_INSTANCE_SIGNATURE; }"
    end
    hl.exec_cmd("sh -c '" .. import .. [[ && {
        systemctl --user start swaync.service
        systemctl --user restart xdg-desktop-portal-hyprland.service
        systemctl --user restart xdg-desktop-portal.service
    }']])
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
    hl.exec_cmd("hyprpaper")
    hl.exec_cmd("power-mode idle")   -- hypridle, with the idle times from the Power modes popup

    -- essentials: bar, notifications, widgets, displays
    hl.exec_cmd("bar-menu start")   -- waybar, with the config built from layouts.json
    hl.exec_cmd("eww daemon")
    hl.exec_cmd("kanshi")
    hl.exec_cmd("power-mode watch")   -- docked / plugged in / battery: effects, brightness, idle times
    -- hl.exec_cmd("sh -lc 'sleep 1; wallpaper-apply'")

    -- clipboard history (read by cliphist list), without what password managers mark as secret
    hl.exec_cmd("wl-paste --type text --watch ~/.local/bin/cliphist-store")
    hl.exec_cmd("wl-paste --type image --watch ~/.local/bin/cliphist-store")

    -- after a sys-update reboot: health-check the session and report via notification
    hl.exec_cmd("sys-update check --auto")

    -- window session: reopen windows if the restart asked for it (power menu / sys-update),
    -- and save every 5 minutes
    hl.exec_cmd("session login")
    hl.exec_cmd("session autosave")
end)

------------------------------
-- convenience variables
------------------------------
local terminal = "kitty"
local exec     = hl.dsp.exec_cmd

--                             !!KEYBINDS!!                             --
--------------------------------------------------------------------------
-- every bind gets a "Group|what it does" description: SUPER + / shows them all
-- (~/.local/bin/keybinds-menu reads them live from hyprctl). binds sharing a description
-- are shown as one row, e.g. SUPER + 1-9.
local function bind(keys, action, desc, opts)
    opts = opts or {}
    opts.description = desc
    hl.bind(keys, action, opts)
end

------------------------------
-- apps
------------------------------
bind("SUPER + Return", exec(terminal),                     "Apps|Terminal")
bind("SUPER + SHIFT + Return", exec("~/.local/bin/scratch-term"), "Apps|Persistent terminal (tmux)")
bind("SUPER + D",      exec("~/.local/bin/wofi-toggle"),   "Apps|App launcher")
bind("SUPER + E",      exec("nautilus"),                   "Apps|Files")
bind("SUPER + V",      exec("~/.local/bin/cliphist-menu pick"), "Apps|Clipboard history")

------------------------------
-- windows
------------------------------
bind("SUPER + Q",         hl.dsp.window.close(),                            "Windows|Close window")
bind("SUPER + F",         hl.dsp.window.float({ action = "toggle" }),       "Windows|Float / tile")
bind("SUPER + SHIFT + F", hl.dsp.window.fullscreen(),                       "Windows|Fullscreen")
bind("SUPER + M",         hl.dsp.window.fullscreen({ mode = "maximized" }), "Windows|Maximize (keep the bar)")
bind("SUPER + Space",     hl.dsp.layout("togglesplit"),                     "Windows|Flip split direction")

-- focus / move windows, vim-style h/j/k/l (ipairs keeps the order for the overlay)
for _, d in ipairs({ { "H", "left" }, { "J", "down" }, { "K", "up" }, { "L", "right" } }) do
    bind("SUPER + " .. d[1],         hl.dsp.focus({ direction = d[2] }),       "Windows|Focus left / down / up / right")
    bind("SUPER + SHIFT + " .. d[1], hl.dsp.window.move({ direction = d[2] }), "Windows|Move window left / down / up / right")
end

-- mouse-drag move/resize with super
bind("SUPER + mouse:272", hl.dsp.window.drag(),   "Windows|Move window with the mouse",   { mouse = true })
bind("SUPER + mouse:273", hl.dsp.window.resize(), "Windows|Resize window with the mouse", { mouse = true })

------------------------------
-- workspaces
------------------------------
for i = 1, 9 do
    bind("SUPER + " .. i,         hl.dsp.focus({ workspace = i }),       "Workspaces|Go to workspace")
    bind("SUPER + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }), "Workspaces|Move window to workspace")
end
bind("SUPER + Tab", function() hl.plugin.overview.toggle() end, "Workspaces|Overview of all workspaces")

-- scratchpad: a hidden workspace that drops over the current one
bind("SUPER + grave",         hl.dsp.workspace.toggle_special("scratch"),                             "Workspaces|Show / hide scratchpad")
bind("SUPER + SHIFT + grave", hl.dsp.window.move({ workspace = "special:scratch", follow = false }), "Workspaces|Send window to scratchpad")

------------------------------
-- system
------------------------------
bind("SUPER + A",         exec("~/.local/bin/bar-popup toggle quick"), "System|Quick settings")
bind("SUPER + P",         exec("~/.local/bin/bar-popup toggle display"), "System|Displays / monitor layout")
bind("SUPER + N",         exec("swaync-client -t -sw"),                "System|Notifications")
bind("SUPER + SHIFT + N", exec("swaync-client -d"),                    "System|Do not disturb")
bind("SUPER + Escape",    exec("loginctl lock-session"),               "System|Lock") -- via hypridle's lock_cmd
bind("SUPER + SHIFT + P", exec("~/.local/bin/power-menu toggle"),      "System|Power menu") -- wofi if eww is missing
bind("SUPER + slash",     exec("~/.local/bin/keybinds-menu toggle"),   "System|Show these keybinds")
bind("SUPER + SHIFT + B", exec("~/.local/bin/wallpaper-apply"),      "System|Re-apply wallpaper")
bind("SUPER + SHIFT + C", exec("hyprctl reload"),                      "System|Reload Hyprland config")
bind("SUPER + SHIFT + Escape", exec("~/.local/bin/eww-ok --reset"),    "System|Reset widgets (stuck overlay)", { submap_universal = true }) -- works inside submaps too

------------------------------
-- screenshots (hyprshot)
------------------------------
bind("SUPER + S",         exec("hyprshot -m region -o ~/Pictures"), "Screenshots|Region to ~/Pictures")
bind("SUPER + SHIFT + S", exec("hyprshot -m window -o ~/Pictures"), "Screenshots|Window to ~/Pictures")
bind("SUPER + C",         exec("hyprshot -m region -c"),            "Screenshots|Region to clipboard")

------------------------------
-- volume / mic / brightness / media keys
------------------------------
-- volume-ctl: pipewire via wpctl, plus a notification; brightnessctl for backlight; playerctl for media
bind("XF86AudioRaiseVolume",  exec("~/.local/bin/volume-ctl up"),                      "Media keys|Volume up / down") -- also unmutes
bind("XF86AudioLowerVolume",  exec("~/.local/bin/volume-ctl down"),                    "Media keys|Volume up / down")
bind("XF86AudioMute",         exec("~/.local/bin/volume-ctl mute"),                    "Media keys|Mute")
bind("XF86AudioMicMute",      exec("~/.local/bin/volume-ctl mic-mute"),                "Media keys|Mute microphone")
bind("XF86MonBrightnessUp",   exec("brightnessctl -q set 5%+"),                       "Media keys|Brightness up / down")
bind("XF86MonBrightnessDown", exec("brightnessctl -q -n1 set 5%-"),                   "Media keys|Brightness up / down") -- -n1: never fully black
bind("XF86AudioPlay",         exec("playerctl play-pause"),                           "Media keys|Play / pause")
bind("XF86AudioPrev",         exec("playerctl previous"),                             "Media keys|Previous / next track")
bind("XF86AudioNext",         exec("playerctl next"),                                 "Media keys|Previous / next track")

------------------------------
-- submaps (temporary key sets while a menu is open; not shown in the overlay)
------------------------------
-- keys while the power menu is open (power-menu enters/leaves this submap)
hl.define_submap("power", function()
    local pm = "~/.local/bin/power-menu "
    hl.bind("L",                 exec(pm .. "lock"))
    hl.bind("S",                 exec(pm .. "suspend"))
    hl.bind("E",                 exec(pm .. "logout"))   -- E/R/P: press twice to confirm
    hl.bind("R",                 exec(pm .. "reboot"))
    hl.bind("P",                 exec(pm .. "poweroff"))
    hl.bind("W",                 exec(pm .. "reopen"))   -- toggle "Reopen windows at next login"
    hl.bind("Escape",            exec(pm .. "close"))
    hl.bind("SUPER + SHIFT + P", exec(pm .. "close"))
end)

-- while a bar popup (eww menu under a waybar module) is open: Esc closes it.
-- every other key still reaches the focused app.
hl.define_submap("popup", function()
    hl.bind("Escape",    exec("~/.local/bin/bar-popup close"))
    hl.bind("SUPER + A", exec("~/.local/bin/bar-popup close"))   -- same keys toggle their popups shut
    hl.bind("SUPER + P", exec("~/.local/bin/bar-popup close"))
end)

-- while the keybind overlay is open: Esc or SUPER + / closes it
hl.define_submap("keybinds", function()
    hl.bind("Escape",        exec("~/.local/bin/keybinds-menu close"))
    hl.bind("SUPER + slash", exec("~/.local/bin/keybinds-menu close"))
end)

-- keep this last: sys-update check reads it to tell whether this file loaded to the end, and whether
-- it has changed since. a global, so hyprctl repl can see it
config_loaded_at = os.time()
