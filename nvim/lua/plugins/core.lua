return {
  {
    "sainnhe/everforest",
    lazy = false,
    priority = 1000,
    config = function()
      vim.g.everforest_background = "hard"
      vim.g.everforest_better_performance = 1
      vim.g.everforest_enable_italic = 1
      --vim.cmd.colorscheme("everforest")
    end,
  },
  {
    "rose-pine/neovim",
    name = "rose-pine",
    config = function()
      require("rose-pine").setup({
        dark_variant = "moon",
        disable_background = false,
        -- Italics (drawn in Monaspace Radon by WezTerm) only for comments,
        -- parameters and builtins like self/this; everything else upright
        styles = { italic = false },
        highlight_groups = {
          Comment = { italic = true },
          ["@string.documentation"] = { italic = true }, -- docstrings
          ["@variable.builtin"] = { italic = true },
          ["@variable.parameter"] = { italic = true },
          ["@variable.parameter.builtin"] = { italic = true },
          ["@parameter"] = { italic = true },
        },
      })
      vim.cmd.colorscheme("rose-pine")
    end,
  },
  -- sync terminal background color with colorscheme
  {
    "typicode/bg.nvim",
  },
  -- change trouble config
  {
    "folke/trouble.nvim",
    opts = { use_diagnostic_signs = true },
  },
  -- add more treesitter parsers
  {
    "nvim-treesitter/nvim-treesitter",
    opts = function(_, opts)
      vim.list_extend(opts.ensure_installed, {
        "bash",
        "html",
        "javascript",
        "json",
        "lua",
        "markdown",
        "markdown_inline",
        "python",
        "typescript",
        "css",
        "yaml",
      })
    end,
  },
}
