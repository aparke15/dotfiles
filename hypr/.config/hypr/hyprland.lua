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
-- tell apps we're on wayland and pick themes/toolkits behavior
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE", "wayland")
hl.env("MOZ_ENABLE_WAYLAND", "1")                  -- firefox wayland
hl.env("QT_QPA_PLATFORM", "wayland")               -- qt wayland backend
hl.env("QT_QPA_PLATFORMTHEME", "qt6ct")            -- qt theming via qt6ct
hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
hl.env("GTK_THEME", "Gruvbox-Yellow-Dark-Compact-Medium") -- you can switch later via nwg-look
hl.env("GTK_ICON_THEME", "Gruvbox-Plus-Dark")
hl.env("XCURSOR_THEME", "phinger-cursors-gruvbox-material")
hl.env("XCURSOR_SIZE", "24")
-- greetd starts Hyprland without the shell's PATH, so add ~/.local/bin for binds and
-- everything Hyprland launches (guarded: hyprctl reload re-runs this file)
local user_bin = os.getenv("HOME") .. "/.local/bin"
if not string.find(":" .. os.getenv("PATH") .. ":", ":" .. user_bin .. ":", 1, true) then
    hl.env("PATH", user_bin .. ":" .. os.getenv("PATH"))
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
            enabled = true,
            size    = 6,
            passes  = 2,
            noise   = 0.02,
            popups  = false,
            special = true, -- smtng for waybar
        },
    },

    animations = {
        enabled = true,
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
hl.plugin.load("/home/aaron/.local/lib/hyprland/Hyprspace.so")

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
hl.window_rule({ name = "size-filemgr",   match = { class = "^(org.gnome.Nautilus|thunar)$" }, size = "1200 800" })
hl.window_rule({ name = "kitty-opacity",  match = { class = "kitty" }, opacity = "0.97 0.97" })
hl.window_rule({
    name    = "brave-opaque",
    match   = { class = "^(brave-browser)$" },
    no_blur = true,
    opacity = "1.0 override 1.0 override",
})

------------------------------
-- autostart services
------------------------------
hl.on("hyprland.start", function()
    -- portals are required for screenshots/screen-share/file pickers
    hl.exec_cmd("dbus-update-activation-environment --systemd --all")
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
    hl.exec_cmd("/usr/lib/xdg-desktop-portal -r")
    hl.exec_cmd("/usr/lib/xdg-desktop-portal-hyprland")
    hl.exec_cmd("hyprpaper")
    hl.exec_cmd("hypridle --verbose")

    -- essentials: bar, notifications, widgets, displays
    hl.exec_cmd("waybar")
    hl.exec_cmd("swaync")
    hl.exec_cmd("eww daemon")
    hl.exec_cmd("kanshi")
    -- hl.exec_cmd("sh -lc 'sleep 1; /home/aaron/.local/bin/wallpaper-apply'")

    -- clipboard history (read by cliphist list)
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- after a sys-update reboot: health-check the session and report via notification
    hl.exec_cmd("/home/aaron/.local/bin/sys-update check --auto")
end)

------------------------------
-- convenience variables
------------------------------
local terminal = "kitty"
local exec     = hl.dsp.exec_cmd

--                             !!KEYBINDS!!                             --
--------------------------------------------------------------------------

-- reload hyprland
hl.bind("SUPER + SHIFT + C", exec("hyprctl reload"))
-- reapply wallpaper
hl.bind("SUPER + SHIFT + B", exec("/home/aaron/.local/bin/wallpaper-apply"))

------------------------------
-- screenshots (hyprshot)
------------------------------
hl.bind("SUPER + S",         exec("hyprshot -m region -o ~/Pictures")) -- region to file
hl.bind("SUPER + SHIFT + S", exec("hyprshot -m window -o ~/Pictures")) -- window to file
hl.bind("SUPER + C",         exec("hyprshot -m region -c"))            -- region to clipboard

------------------------------
-- clipboard history (cliphist + wofi)
------------------------------
hl.bind("SUPER + V", exec("cliphist list | wofi --dmenu | cliphist decode | wl-copy"))

------------------------------
-- volume / mic / brightness / media keys
------------------------------
-- pipewire via wpctl; brightnessctl for backlight; playerctl for media
hl.bind("XF86AudioRaiseVolume",  exec("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+")) -- cap at 100%, like waybar
hl.bind("XF86AudioLowerVolume",  exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"))
hl.bind("XF86AudioMute",         exec("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"))
hl.bind("XF86AudioMicMute",      exec("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"))
hl.bind("XF86MonBrightnessUp",   exec("brightnessctl -q set 5%+"))
hl.bind("XF86MonBrightnessDown", exec("brightnessctl -q -n1 set 5%-")) -- -n1: never fully black
hl.bind("XF86AudioNext",         exec("playerctl next"))
hl.bind("XF86AudioPrev",         exec("playerctl previous"))
hl.bind("XF86AudioPlay",         exec("playerctl play-pause"))

------------------------------
-- swaync (notification center) quick keys
------------------------------
hl.bind("SUPER + N",         exec("swaync-client -t -sw")) -- toggle panel
hl.bind("SUPER + SHIFT + N", exec("swaync-client -d"))     -- toggle do-not-disturb

------------------------------
-- app launchers
------------------------------
hl.bind("SUPER + Return", exec(terminal))
hl.bind("SUPER + D",      exec("~/.local/bin/wofi-toggle"))
hl.bind("SUPER + E",      exec("nautilus"))
hl.bind("SUPER + Tab", function() hl.plugin.overview.toggle() end) -- workspace overview
hl.bind("SUPER + A",   exec("~/.local/bin/bar-popup toggle quick"))   -- quick settings panel
hl.bind("SUPER + Escape", exec("loginctl lock-session")) -- via hypridle's lock_cmd (no double locks)
hl.bind("SUPER + SHIFT + P", exec("~/.local/bin/power-menu toggle")) -- eww menu (wofi if eww is missing)

-- keys while the power menu is open (power-menu enters/leaves this submap)
hl.define_submap("power", function()
    local pm = "~/.local/bin/power-menu "
    hl.bind("L",                 exec(pm .. "lock"))
    hl.bind("S",                 exec(pm .. "suspend"))
    hl.bind("E",                 exec(pm .. "logout"))   -- E/R/P: press twice to confirm
    hl.bind("R",                 exec(pm .. "reboot"))
    hl.bind("P",                 exec(pm .. "poweroff"))
    hl.bind("Escape",            exec(pm .. "close"))
    hl.bind("SUPER + SHIFT + P", exec(pm .. "close"))
end)

-- while a bar popup (eww menu under a waybar module) is open: Esc closes it.
-- every other key still reaches the focused app.
hl.define_submap("popup", function()
    hl.bind("Escape",    exec("~/.local/bin/bar-popup close"))
    hl.bind("SUPER + A", exec("~/.local/bin/bar-popup close"))   -- same key toggles the panel shut
end)

------------------------------
-- window management
------------------------------
-- kill, float toggle, fullscreen / maximize, split toggle
hl.bind("SUPER + Q",         hl.dsp.window.close())
hl.bind("SUPER + F",         hl.dsp.window.float({ action = "toggle" }))
hl.bind("SUPER + SHIFT + F", hl.dsp.window.fullscreen())                        -- true fullscreen
hl.bind("SUPER + M",         hl.dsp.window.fullscreen({ mode = "maximized" }))  -- fill screen, keep bar
hl.bind("SUPER + Space",     hl.dsp.layout("togglesplit"))

-- scratchpad: a hidden workspace that drops over the current one
hl.bind("SUPER + grave",         hl.dsp.workspace.toggle_special("scratch"))
hl.bind("SUPER + SHIFT + grave", hl.dsp.window.move({ workspace = "special:scratch", follow = false }))

-- focus movement / move windows (vim-like h/j/k/l)
local dirs = { H = "left", J = "down", K = "up", L = "right" }
for key, dir in pairs(dirs) do
    hl.bind("SUPER + " .. key,         hl.dsp.focus({ direction = dir }))
    hl.bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ direction = dir }))
end

-- mouse-drag move/resize with super
hl.bind("SUPER + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind("SUPER + mouse:273", hl.dsp.window.resize(), { mouse = true })

------------------------------
-- workspaces 1–9
------------------------------
for i = 1, 9 do
    hl.bind("SUPER + " .. i,         hl.dsp.focus({ workspace = i }))
    hl.bind("SUPER + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end
