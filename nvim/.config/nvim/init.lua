-- Minimal, offline-safe Gruvbox Dark Neovim config (zero external plugins).
-- Works cleanly in Kitty (24-bit truecolor) and on bare Linux TTYs (TERM=linux).

vim.g.mapleader = " "
vim.g.maplocalleader = " "

-- Truecolor in modern terminals; 16-color ANSI fallback on bare TTY / dumb terminals.
local term = vim.env.TERM or ""
local colorterm = vim.env.COLORTERM or ""
local has_truecolor = (colorterm == "truecolor" or colorterm == "24bit")
  or (term ~= "" and term ~= "linux" and term ~= "dumb" and not term:match("^vt%d+"))

local opt = vim.opt
opt.termguicolors = has_truecolor
opt.background = "dark"

-- Editor ergonomics
opt.number = true
opt.relativenumber = true
opt.signcolumn = "yes"
opt.cursorline = true
opt.scrolloff = 8
opt.sidescrolloff = 8
opt.wrap = false
opt.mouse = "a"
opt.confirm = true
opt.updatetime = 250
opt.timeoutlen = 400

-- Search
opt.ignorecase = true
opt.smartcase = true
opt.incsearch = true
opt.hlsearch = true

-- Indentation defaults (2 spaces; filetype overrides below)
opt.expandtab = true
opt.shiftwidth = 2
opt.tabstop = 2
opt.softtabstop = 2
opt.smartindent = true

-- Splits, persistent undo, and system clipboard (Wayland wl-clipboard / OSC 52)
opt.splitright = true
opt.splitbelow = true
opt.undofile = true
opt.clipboard = "unnamedplus"

-- Diff readability for `sudo DIFFPROG='nvim -d' pacdiff`
opt.diffopt:append({ "algorithm:patience", "linematch:60" })

-- Whitespace markers (ASCII-safe on bare TTY)
opt.list = true
if has_truecolor then
  opt.listchars = { tab = "» ", trail = "·", nbsp = "␣" }
else
  opt.listchars = { tab = "> ", trail = "-", nbsp = "+" }
end

-- Keymaps
vim.keymap.set("n", "<C-h>", "<C-w>h", { desc = "Move to left split" })
vim.keymap.set("n", "<C-j>", "<C-w>j", { desc = "Move to lower split" })
vim.keymap.set("n", "<C-k>", "<C-w>k", { desc = "Move to upper split" })
vim.keymap.set("n", "<C-l>", "<C-w>l", { desc = "Move to right split" })
vim.keymap.set("n", "<Esc>", "<cmd>nohlsearch<CR>", { desc = "Clear search highlight" })

-- Autocmds
local augroup = vim.api.nvim_create_augroup("dotfiles_nvim", { clear = true })

vim.api.nvim_create_autocmd("TextYankPost", {
  group = augroup,
  callback = function()
    (vim.hl or vim.highlight).on_yank({ higroup = "IncSearch", timeout = 180 })
  end,
})

vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = { "python", "rust", "c", "cpp" },
  callback = function()
    vim.opt_local.shiftwidth = 4
    vim.opt_local.tabstop = 4
    vim.opt_local.softtabstop = 4
  end,
})

vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = { "go", "make" },
  callback = function()
    vim.opt_local.expandtab = false
    vim.opt_local.shiftwidth = 4
    vim.opt_local.tabstop = 4
  end,
})

-- Built-in Gruvbox Dark theme (matches kitty.conf; includes 16-color cterm fallbacks)
local function apply_gruvbox()
  vim.cmd("highlight clear")
  if vim.fn.exists("syntax_on") == 1 then
    vim.cmd("syntax reset")
  end
  vim.g.colors_name = "gruvbox-minimal"

  local c = {
    bg0 = "#1d2021",
    bg1 = "#282828",
    bg2 = "#3c3836",
    bg3 = "#504945",
    bg4 = "#665c54",
    fg0 = "#fbf1c7",
    fg1 = "#ebdbb2",
    fg2 = "#d5c4a1",
    fg4 = "#a89984",
    gray = "#928374",
    red = "#fb4934",
    green = "#b8bb26",
    yellow = "#fabd2f",
    blue = "#83a598",
    purple = "#d3869b",
    aqua = "#8ec07c",
    orange = "#fe8019",
    diff_add = "#2e3b24",
    diff_change = "#273842",
    diff_delete = "#442220",
    diff_text = "#3c5460",
  }

  local hl = function(group, spec)
    vim.api.nvim_set_hl(0, group, spec)
  end

  -- Core UI (NONE bg preserves Kitty transparency and bare TTY background)
  hl("Normal", { fg = c.fg1, bg = "NONE", ctermfg = 7, ctermbg = "NONE" })
  hl("NormalNC", { fg = c.fg2, bg = "NONE", ctermfg = 7, ctermbg = "NONE" })
  hl("NormalFloat", { fg = c.fg1, bg = c.bg1, ctermfg = 7, ctermbg = 0 })
  hl("FloatBorder", { fg = c.yellow, bg = c.bg1, ctermfg = 3, ctermbg = 0 })
  hl("SignColumn", { fg = c.fg4, bg = "NONE", ctermfg = 8, ctermbg = "NONE" })
  hl("LineNr", { fg = c.bg4, bg = "NONE", ctermfg = 8, ctermbg = "NONE" })
  hl("CursorLineNr", { fg = c.yellow, bg = "NONE", bold = true, ctermfg = 11, ctermbg = "NONE" })
  hl("CursorLine", { bg = c.bg1, ctermbg = 0 })
  hl("ColorColumn", { bg = c.bg1, ctermbg = 0 })
  hl("Visual", { bg = c.bg3, reverse = not has_truecolor })
  hl("Search", { fg = c.bg0, bg = c.yellow, ctermfg = 0, ctermbg = 11 })
  hl("IncSearch", { fg = c.bg0, bg = c.orange, bold = true, ctermfg = 0, ctermbg = 3 })
  hl("CurSearch", { link = "IncSearch" })
  hl("MatchParen", { fg = c.orange, bg = c.bg2, bold = true, ctermfg = 11, ctermbg = 8 })
  hl("StatusLine", { fg = c.fg1, bg = c.bg2, bold = true, ctermfg = 15, ctermbg = 8 })
  hl("StatusLineNC", { fg = c.fg4, bg = c.bg1, ctermfg = 7, ctermbg = 0 })
  hl("WinSeparator", { fg = c.bg3, bg = "NONE", ctermfg = 8, ctermbg = "NONE" })
  hl("VertSplit", { link = "WinSeparator" })
  hl("TabLine", { fg = c.fg4, bg = c.bg1, ctermfg = 7, ctermbg = 0 })
  hl("TabLineSel", { fg = c.bg0, bg = c.yellow, bold = true, ctermfg = 0, ctermbg = 11 })
  hl("TabLineFill", { bg = c.bg0, ctermbg = 0 })
  hl("Pmenu", { fg = c.fg1, bg = c.bg2, ctermfg = 7, ctermbg = 0 })
  hl("PmenuSel", { fg = c.bg0, bg = c.blue, bold = true, ctermfg = 0, ctermbg = 12 })
  hl("PmenuSbar", { bg = c.bg2, ctermbg = 0 })
  hl("PmenuThumb", { bg = c.bg4, ctermbg = 8 })
  hl("NonText", { fg = c.bg4, ctermfg = 8 })
  hl("Whitespace", { fg = c.bg3, ctermfg = 8 })
  hl("SpecialKey", { fg = c.bg4, ctermfg = 8 })
  hl("Folded", { fg = c.gray, bg = c.bg1, italic = true, ctermfg = 8, ctermbg = 0 })
  hl("Directory", { fg = c.green, bold = true, ctermfg = 10 })
  hl("Title", { fg = c.green, bold = true, ctermfg = 10 })
  hl("ErrorMsg", { fg = c.bg0, bg = c.red, bold = true, ctermfg = 15, ctermbg = 1 })
  hl("WarningMsg", { fg = c.yellow, bold = true, ctermfg = 11 })
  hl("MoreMsg", { fg = c.yellow, bold = true, ctermfg = 11 })
  hl("ModeMsg", { fg = c.yellow, bold = true, ctermfg = 11 })
  hl("Question", { fg = c.orange, bold = true, ctermfg = 11 })

  -- Diffs (`nvim -d` / `pacdiff`)
  hl("DiffAdd", { bg = c.diff_add, ctermfg = 10, ctermbg = 2 })
  hl("DiffChange", { bg = c.diff_change, ctermfg = 14, ctermbg = 4 })
  hl("DiffDelete", { fg = c.red, bg = c.diff_delete, ctermfg = 9, ctermbg = 1 })
  hl("DiffText", { bg = c.diff_text, bold = true, ctermfg = 15, ctermbg = 6 })
  hl("Added", { fg = c.green, ctermfg = 10 })
  hl("Changed", { fg = c.blue, ctermfg = 12 })
  hl("Removed", { fg = c.red, ctermfg = 9 })

  -- Syntax
  hl("Comment", { fg = c.gray, italic = true, ctermfg = 8 })
  hl("Constant", { fg = c.purple, ctermfg = 13 })
  hl("String", { fg = c.green, ctermfg = 10 })
  hl("Character", { fg = c.purple, ctermfg = 13 })
  hl("Number", { fg = c.purple, ctermfg = 13 })
  hl("Boolean", { fg = c.purple, ctermfg = 13 })
  hl("Float", { fg = c.purple, ctermfg = 13 })
  hl("Identifier", { fg = c.blue, ctermfg = 12 })
  hl("Function", { fg = c.green, bold = true, ctermfg = 10 })
  hl("Statement", { fg = c.red, ctermfg = 9 })
  hl("Conditional", { fg = c.red, ctermfg = 9 })
  hl("Repeat", { fg = c.red, ctermfg = 9 })
  hl("Label", { fg = c.red, ctermfg = 9 })
  hl("Operator", { fg = c.orange, ctermfg = 3 })
  hl("Keyword", { fg = c.red, ctermfg = 9 })
  hl("Exception", { fg = c.red, ctermfg = 9 })
  hl("PreProc", { fg = c.aqua, ctermfg = 14 })
  hl("Include", { fg = c.aqua, ctermfg = 14 })
  hl("Define", { fg = c.aqua, ctermfg = 14 })
  hl("Macro", { fg = c.aqua, ctermfg = 14 })
  hl("Type", { fg = c.yellow, ctermfg = 11 })
  hl("StorageClass", { fg = c.orange, ctermfg = 3 })
  hl("Structure", { fg = c.aqua, ctermfg = 14 })
  hl("Typedef", { fg = c.yellow, ctermfg = 11 })
  hl("Special", { fg = c.orange, ctermfg = 3 })
  hl("Delimiter", { fg = c.fg4, ctermfg = 7 })
  hl("Underlined", { fg = c.blue, underline = true, ctermfg = 12 })
  hl("Todo", { fg = c.bg0, bg = c.yellow, bold = true, ctermfg = 0, ctermbg = 11 })
  hl("Error", { fg = c.red, bold = true, underline = true, ctermfg = 9 })

  -- Diagnostics
  hl("DiagnosticError", { fg = c.red, ctermfg = 9 })
  hl("DiagnosticWarn", { fg = c.yellow, ctermfg = 11 })
  hl("DiagnosticInfo", { fg = c.blue, ctermfg = 12 })
  hl("DiagnosticHint", { fg = c.aqua, ctermfg = 14 })

  -- Built-in Treesitter groups (for Neovim bundled parsers like lua, vim, markdown, c)
  hl("@comment", { link = "Comment" })
  hl("@string", { link = "String" })
  hl("@number", { link = "Number" })
  hl("@boolean", { link = "Boolean" })
  hl("@constant", { link = "Constant" })
  hl("@function", { link = "Function" })
  hl("@function.builtin", { fg = c.orange, ctermfg = 3 })
  hl("@keyword", { link = "Keyword" })
  hl("@operator", { link = "Operator" })
  hl("@type", { link = "Type" })
  hl("@variable", { fg = c.fg1, ctermfg = 7 })
  hl("@variable.builtin", { fg = c.orange, ctermfg = 3 })
  hl("@property", { fg = c.blue, ctermfg = 12 })
  hl("@punctuation", { link = "Delimiter" })
  hl("@markup.heading", { fg = c.green, bold = true, ctermfg = 10 })

  -- Embedded :terminal Gruvbox palette (matches kitty.conf)
  vim.g.terminal_color_0 = c.bg0
  vim.g.terminal_color_1 = c.red
  vim.g.terminal_color_2 = c.green
  vim.g.terminal_color_3 = c.yellow
  vim.g.terminal_color_4 = c.blue
  vim.g.terminal_color_5 = c.purple
  vim.g.terminal_color_6 = c.aqua
  vim.g.terminal_color_7 = c.fg2
  vim.g.terminal_color_8 = c.bg4
  vim.g.terminal_color_9 = c.red
  vim.g.terminal_color_10 = c.green
  vim.g.terminal_color_11 = c.yellow
  vim.g.terminal_color_12 = c.blue
  vim.g.terminal_color_13 = c.purple
  vim.g.terminal_color_14 = c.aqua
  vim.g.terminal_color_15 = c.fg0
end

apply_gruvbox()
